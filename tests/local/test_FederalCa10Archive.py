from datetime import date
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlencode, urlsplit

from lxml.html import fromstring

from juriscraper.opinions.united_states.federal_appellate.ca10_archive import (
    ARCHIVE,
    MAX_DATE,
    MIN_DATE,
    Site,
)


def decision(document, filed="12/02/2026"):
    return f"""
    <tr>
      <td class="views-field-field-opinion-casenumber">26-1001 <em>26-1002</em></td>
      <td class="views-field-field-opinion-case-title">Example v. Example</td>
      <td class="views-field-field-opinion-date"><span>{filed}</span></td>
      <td class="views-field-field-opinion-origin-court">District of Colorado</td>
      <td class="views-field-title"><a
        href="https://www.ca10.uscourts.gov/sites/ca10/files/opinions/{document}.pdf"
      >PDF</a></td>
    </tr>"""


def page(rows, pager=""):
    return fromstring(f"""
    <div class="view view-opinions view-display-id-page_1">
      <div class="view-content"><table><tbody>{rows}</tbody></table></div>{pager}
    </div>""")


class TestCa10DatedArchive(IsolatedAsyncioTestCase):
    def setUp(self):
        self.site = Site()
        self.site.first_date = date(2026, 11, 28)
        self.site.last_date = date(2026, 12, 4)
        self.site.date_filters = {MIN_DATE: "11/28/2026", MAX_DATE: "12/04/2026"}
        self.site.url = f"{ARCHIVE}?{urlencode(self.site.date_filters)}"
        self.first_url = self.site.url

    def pager(self, next_page, *, scope=None, host=""):
        filters = self.site.date_filters if scope is None else scope
        query = urlencode({**filters, "page": next_page}).replace("&", "&amp;")
        return f"""
        <ul class="pager">
          <li class="pager__item--current">1</li>
          <li class="pager__item--next"><a href="{host}/opinion/search?{query}">next</a></li>
        </ul>"""

    async def test_native_parse_follows_all_pages_and_keeps_primary_docket(self):
        first = page(decision("101"), self.pager(1))
        second = page(
            decision("102", "11/28/2026"),
            '<ul class="pager"><li class="pager__item--current">2</li></ul>',
        )

        async def download():
            query = parse_qs(urlsplit(self.site.url).query)
            return second if query.get("page") == ["1"] else first

        downloader = AsyncMock(side_effect=download)
        with patch.object(self.site, "_download", downloader) as fetch:
            await self.site.parse()
        self.assertEqual(fetch.await_count, 2)
        self.assertEqual(self.site.url, self.first_url)
        self.assertEqual(self.site.docket_numbers, ("26-1001", "26-1001"))
        self.assertEqual(
            self.site.case_dates, (date(2026, 12, 2), date(2026, 11, 28))
        )
        self.assertEqual(self.site.precedential_statuses, ("Unknown", "Unknown"))
        self.assertEqual(len(set(self.site.download_urls)), 2)

    async def test_only_recognized_empty_results_are_accepted(self):
        self.site.html = fromstring("""
        <div class="view-opinions view-display-id-page_1">
          <div class="view-empty">No results matched your query.
            <a href="/search-opinions">Search Opinions</a>
          </div>
        </div>""")
        await self.site._process_html()
        self.assertEqual(self.site.cases, [])

        outage = fromstring("<html>Service unavailable</html>")
        for broken_page in (page(""), outage):
            with self.subTest(broken_page=broken_page):
                self.site.html = broken_page
                with self.assertRaises(ValueError):
                    await self.site._process_html()

    async def test_out_of_scope_or_repeated_page_link_fails_before_request(self):
        links = (
            self.pager(1, host="https://example.org"),
            self.pager(1, scope={**self.site.date_filters, MIN_DATE: "01/01/2026"}),
            self.pager(0),
            '<ul class="pager"><li class="pager__item--last"></li></ul>',
        )
        for link in links:
            with self.subTest(link=link):
                self.site.html = page(decision("101"), link)
                with patch.object(self.site, "_download", AsyncMock()) as fetch:
                    with self.assertRaises(ValueError):
                        await self.site._process_html()
                fetch.assert_not_awaited()
                self.assertEqual(self.site.url, self.first_url)
                self.assertEqual(self.site.cases, [])

    async def test_bad_rows_or_duplicate_originals_fail_whole_page(self):
        rows = (
            decision("101", "12/05/2026"),
            decision("https"),
            "<tr><td>unexpected format</td></tr>",
            decision("101") + decision("101"),
        )
        for bad_rows in rows:
            with self.subTest(bad_rows=bad_rows):
                self.site.html = page(decision("100") + bad_rows)
                with self.assertRaises(ValueError):
                    await self.site._process_html()
                self.assertEqual(self.site.cases, [])
