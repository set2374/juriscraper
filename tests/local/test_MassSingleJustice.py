import unittest
from datetime import date
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlsplit

import httpx
from lxml import html

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state.mass_single_justice import Site
from juriscraper.OpinionSiteLinear import OpinionSiteLinear


def result_row(docket, date, url):
    return f"""
    <li data-rowtype="True"><div>
      <div aria-labelledby="case-heading-1">In re a public case</div>
      <div aria-labelledby="docket-heading-1">{docket}</div>
      <div aria-labelledby="release-heading-1">{date}</div>
      <div aria-labelledby="justice-heading-1">Justice A</div>
      <div><a href="{url}">Download PDF</a></div>
    </div></li>
    """


class MassSingleJusticeTest(unittest.TestCase):
    def setUp(self):
        self.site = Site()
        self.url = "/Disposition/DownloadDisposition/13?dispositionId=19"

    def test_normalizes_public_docket_variants_and_retains_labels(self):
        for label, expected in (
            ("SJ-2023-389", "SJ-2023-0389"),
            ("SJ-2019-00114", "SJ-2019-0114"),
            ("SJ-2O16- 0184", "SJ-2016-0184"),
            ("SJ-2020-25 I", "SJ-2020-0251"),
            ("SJ- 2015-0222", "SJ-2015-0222"),
            ("SJ-14-0044", "SJ-2014-0044"),
            ("SJ-2020-0337-incorrect", "SJ-2020-0337"),
        ):
            with self.subTest(label=label):
                row = html.fromstring(result_row(label, "11/04/2025", self.url))
                key, record = self.site._decision(row)
                self.assertEqual(key, "19")
                self.assertEqual(record["docket"], expected)
                self.assertIn(f"Publisher docket label: {label}.", record["summary"])

    def test_docket_conflict_requires_reviewed_original(self):
        row = html.fromstring(result_row("SJ-2026-0044", "01/09/2025", self.url))
        with self.assertRaisesRegex(ValueError, "Inconsistent"):
            self.site._decision(row)

    def test_rejects_external_document_url(self):
        row = html.fromstring(
            result_row("SJ-2020-0001", "01/09/2025", "https://example.org/a.pdf")
        )
        with self.assertRaisesRegex(ValueError, "Invalid identity"):
            self.site._decision(row)

    def test_page_marker_and_count_must_match(self):
        page = """
        <main aria-label="Search Results">
        <h2 class="panel-title">SHOWING RESULTS: 1 of 1</h2>
        <input name="CurrentPageNo" value="1">
        <ol>{row}</ol></main>
        """
        row = result_row("SJ-2024-0001", "01/09/2025", self.url)
        results = html.fromstring(page.format(row=row))
        total, rows = self.site._catalog_page(results, 1)
        self.assertEqual(total, 1)
        self.assertEqual(len(rows), 1)
        with self.assertRaisesRegex(ValueError, "page marker"):
            self.site._catalog_page(results, 2)
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            self.site._catalog_page(html.fromstring(page.format(row="")), 1)

    def test_invalid_document_is_rejected(self):
        with self.assertRaises(InvalidDocumentError):
            self.site.cleanup_content(b"<html>not a PDF</html>")
        pdf = b"%PDF-1.6 example"
        self.assertEqual(self.site.cleanup_content(pdf), pdf)

    def test_backscrape_uses_the_public_date_filter(self):
        dates = {"backscrape_start": "2026-10-28", "backscrape_end": "2026-11-03"}
        site = Site(**dates)
        self.assertEqual(
            site.back_scrape_iterable, [(date(2026, 10, 28), date(2026, 11, 3))]
        )
        site.archive_window = site.back_scrape_iterable[0]
        parameters = parse_qs(urlsplit(site._page_url(2)).query)
        self.assertEqual(parameters["CurrentPageNo"], ["2"])
        self.assertEqual(parameters["ReleaseDateFrom"], ["10/28/2026"])
        self.assertEqual(parameters["ReleaseDateTo"], ["11/03/2026"])
        with self.assertRaisesRegex(ValueError, "both decision dates"):
            Site(backscrape_start=dates["backscrape_start"])


class MassSingleJusticeDownloadTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.site = Site()
        self.url = (
            f"{self.site.archive}/Disposition/DownloadDisposition/13"
            "?dispositionId=19"
        )

    async def test_retries_only_the_closed_attachment(self):
        pdf = b"%PDF-1.6 example"
        fetch = AsyncMock(
            side_effect=[httpx.RemoteProtocolError("stream closed"), pdf]
        )
        with (
            patch.object(OpinionSiteLinear, "download_content", fetch),
            patch("asyncio.sleep", new_callable=AsyncMock) as sleep,
        ):
            self.assertEqual(
                await self.site.download_content(self.url, media_root="/source"),
                pdf,
            )
        self.assertEqual(fetch.await_count, 2)
        fetch.assert_awaited_with(self.url, media_root="/source")
        self.assertEqual(fetch.await_args_list[0], fetch.await_args_list[1])
        self.assertEqual(sleep.await_count, 2)
        sleep.assert_awaited_with(self.site.request_delay)

    async def test_propagates_repeated_protocol_failure(self):
        fetch = AsyncMock(side_effect=httpx.RemoteProtocolError("stream closed"))
        with (
            patch.object(OpinionSiteLinear, "download_content", fetch),
            patch("asyncio.sleep", new_callable=AsyncMock),
        ):
            with self.assertRaises(httpx.RemoteProtocolError):
                await self.site.download_content(self.url)
        self.assertEqual(fetch.await_count, 2)

    async def test_does_not_retry_denied_response(self):
        request = httpx.Request("GET", self.url)
        response = httpx.Response(403, request=request)
        fetch = AsyncMock(
            side_effect=httpx.HTTPStatusError(
                "forbidden", request=request, response=response
            )
        )
        with (
            patch.object(OpinionSiteLinear, "download_content", fetch),
            patch("asyncio.sleep", new_callable=AsyncMock),
        ):
            with self.assertRaises(httpx.HTTPStatusError):
                await self.site.download_content(self.url)
        fetch.assert_awaited_once_with(self.url)

    async def test_reviewed_original_uses_the_cache(self):
        pdf = b"%PDF-1.6 reviewed"
        self.site.reviewed_content[self.url] = pdf
        with patch.object(
            OpinionSiteLinear, "download_content", new_callable=AsyncMock
        ) as fetch:
            self.assertEqual(await self.site.download_content(self.url), pdf)
        fetch.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
