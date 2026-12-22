from datetime import UTC, datetime, timedelta
from html import escape
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, call, patch
from urllib.parse import urlencode

from lxml import html

from juriscraper.lib.exceptions import BotChallengeError
from juriscraper.opinions.united_states.state import minn, minnctapp_u

PUBLICATION_DAY = datetime.now(UTC).date()


def continuation(offset, *, backend="g46palsearch202.iaas.state.mn.us:443"):
    query = urlencode({"v:file": "viv_Test1", "v:state": f"root|root-{offset}-10|0"})
    nested = f"https://{backend}/vivisimo/cgi-bin/query-meta?{query}"
    return "?" + urlencode({"url": nested})


def result_page(start, end, total, *, filed=PUBLICATION_DAY, cursor=None, first_id=None):
    next_link = (
        f'<a href="{escape(cursor)}"><span> view next results</span></a>'
        if cursor else ""
    )
    records = []
    first_id = start if first_id is None else first_id
    for number in range(first_id, first_id + end - start + 1):
        records.append(
            '<div class="searchresult">'
            f'<a href="https://mn.gov/law-library/archive/ctapun/{number}.pdf">'
            f'Court decision {number}. A26-{number:04d}</a>'
            '<div class="searchresult_snippet">Example opinion.</div>'
            f'<div class="searchresult_date">Date: {filed:%B %d, %Y}</div>'
            '</div>'
        )
    return html.fromstring(
        '<div class="search-results">'
        f'<div class="searchresult_number">Results {start} - {end} of {total}</div>'
        f'{"".join(records)}{next_link}</div>'
    )


class MinnesotaArchivePaginationTests(IsolatedAsyncioTestCase):
    def new_site(self, *pages):
        site = minnctapp_u.Site()
        site.html = html.fromstring("<div>Search landing page</div>")
        site._download = AsyncMock(side_effect=pages)
        return site

    async def test_publisher_citation_field_requires_a_complete_case_reporter(self):
        site = self.new_site()
        values = [
            "",
            "5 N.W.3d 680",
            "401 N.W.2d 123",
            "80 Minn. 12, 82 N.W. 345",
            "2026 WL 1234567",
            "2026 Minn. App. LEXIS 31",
            "A health plan company may seek judicial review under Minn. Stat. § 62Q.73.",
            "The publication discusses 5 N.W.3d 680 but is a summary.",
        ]
        site.cases = [
            {"docket": str(i), "citation": value}
            for i, value in enumerate(values)
        ]
        with self.assertLogs(minn.logger, level="WARNING") as messages:
            self.assertEqual(site._get_citations(), values[:6] + ["", ""])
        self.assertEqual(len(messages.output), 2)
        self.assertEqual([case["citation"] for case in site.cases], values)

    async def test_challenge_on_the_landing_page_stops_before_a_search_request(self):
        site = self.new_site()
        site.html = html.fromstring("<title>Bot Manager Captcha</title>")
        with self.assertRaises(BotChallengeError):
            await site._process_html()
        site._download.assert_not_awaited()

    async def test_more_than_ten_same_day_opinions_follow_the_publisher_cursor(self):
        site = self.new_site(
            result_page(1, 10, 24, cursor=continuation(10)),
            result_page(11, 20, 24, cursor=continuation(20)),
            result_page(21, 24, 24),
        )
        with patch.object(minn, "add_delay", new_callable=AsyncMock) as delay:
            await site._process_html()
        self.assertEqual(len(site.cases), 24)
        self.assertEqual(site.cases[-1]["name"], "Court decision 24")
        self.assertEqual(site._download.await_count, 3)
        self.assertFalse(site._download.await_args_list[1].args[0]["follow_redirects"])
        self.assertEqual(delay.await_args_list[-1], call(site.request_delay + 1, deviation=1))

    async def test_absolute_publisher_link_uses_native_pacing_and_stays_on_endpoint(self):
        cursor = continuation(10)
        site = self.new_site(
            result_page(1, 10, 12, cursor=minn.Site.base_url + cursor),
            result_page(11, 12, 12),
        )
        with patch(
            "juriscraper.lib.network_utils.asyncio.sleep", new_callable=AsyncMock
        ) as sleep:
            await site._process_html()
        self.assertEqual(len(site.cases), 12)
        self.assertEqual(sleep.await_count, 2)
        self.assertGreaterEqual(sleep.await_args_list[-1].args[0], site.request_delay)
        continuation_request = site._download.await_args_list[-1].args[0]
        self.assertEqual(set(continuation_request), {"params", "follow_redirects"})
        self.assertFalse(continuation_request["follow_redirects"])
        self.assertEqual(site.url, site.base_url)

    async def test_absolute_cursor_cannot_leave_the_publisher_search_endpoint(self):
        cursor = continuation(10)
        for link in (
            "https://example.com/law-library/search/" + cursor,
            "https://mn.gov/law-library/other/" + cursor,
            minn.Site.base_url + cursor + "#ignored",
        ):
            with self.subTest(link=link):
                site = self.new_site(result_page(1, 10, 12, cursor=link))
                with patch.object(minn, "add_delay", new_callable=AsyncMock):
                    with self.assertRaisesRegex(ValueError, "left the public search endpoint"):
                        await site._process_html()
                self.assertEqual(site._download.await_count, 1)

    async def test_rolling_view_finishes_boundary_day_then_stops_on_older_page(self):
        boundary = PUBLICATION_DAY - timedelta(days=minn.Site.days_interval)
        site = self.new_site(
            result_page(1, 10, 32, filed=boundary, cursor=continuation(10)),
            result_page(11, 20, 32, filed=boundary, cursor=continuation(20)),
            result_page(21, 30, 32, filed=boundary - timedelta(days=1), cursor=continuation(30)),
        )
        with patch.object(minn, "add_delay", new_callable=AsyncMock):
            await site._process_html()
        self.assertEqual(site._download.await_count, 3)
        self.assertEqual(sum(row["date"] == f"{boundary:%B %d, %Y}" for row in site.cases), 20)

    async def test_archive_range_uses_the_requested_start_instead_of_today(self):
        start = PUBLICATION_DAY - timedelta(days=120)
        site = self.new_site(
            result_page(1, 10, 13, filed=start, cursor=continuation(10)),
            result_page(11, 13, 13, filed=start),
        )
        site.params = {**site.params, "start-date": f"{start:%m/%d/%Y}"}
        with patch.object(minn, "add_delay", new_callable=AsyncMock):
            await site._process_html()
        self.assertEqual(len(site.cases), 13)

    async def test_wrong_cursor_or_unrecognized_search_host_halts_before_request(self):
        for cursor in (continuation(20), continuation(10, backend="other.example")):
            with self.subTest(cursor=cursor):
                site = self.new_site(result_page(1, 10, 24, cursor=cursor))
                with patch.object(minn, "add_delay", new_callable=AsyncMock):
                    with self.assertRaisesRegex(ValueError, "publisher cursor"):
                        await site._process_html()
                self.assertEqual(site._download.await_count, 1)

    async def test_changed_range_duplicate_original_and_closed_window_remain_incomplete(self):
        for next_result, expected_error in (
            (result_page(12, 14, 14), "inventory changed"),
            (result_page(11, 14, 14, first_id=9), "repeated an original"),
            (None, "visit window ended"),
        ):
            with self.subTest(error=expected_error):
                site = self.new_site(
                    result_page(1, 10, 14, cursor=continuation(10)),
                    next_result,
                )
                with patch.object(minn, "add_delay", new_callable=AsyncMock):
                    with self.assertRaisesRegex(ValueError, expected_error):
                        await site._process_html()
