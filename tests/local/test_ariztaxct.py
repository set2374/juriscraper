from hashlib import sha256
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, patch

import httpx
from lxml import html

from juriscraper.lib.exceptions import (
    InvalidDocumentError,
    UnexpectedContentTypeError,
)
from juriscraper.opinions.united_states.state.ariztaxct import ClerkOriginal, Site


LEGACY_URL = "https://superiorcourt.maricopa.gov/media/a1/retired.pdf"
CLERK_URL = (
    "https://courtminutes.clerkofcourt.maricopa.gov/docs/Tax/022025/m12345.pdf"
)
CLERK_PDF = b"%PDF-1.7\nclerk ruling"
CLERK_ORIGINAL = ClerkOriginal(
    "TX2024-000001", "2025-02-02", "A v. B", CLERK_URL, sha256(CLERK_PDF).hexdigest()
)


class ArizonaTaxCourtTest(TestCase):
    def parse_archive(self, contents):
        site = Site()
        site.html = html.fromstring(
            f"<main><h1>Tax Decisions</h1>{contents}</main>"
        )
        site._process_html()
        return site

    def test_subject_sections_and_companion_dockets(self):
        site = self.parse_archive(
            '<h2>Income Tax Cases</h2><p><span>'
            '<a href="/media/a1/tax.pdf">TX2024-000001 and TX2024-000002</a>'
            "</span>&nbsp;2/2/2025 First Company v. State</p>"
            '<h2>Property Tax Cases</h2><p>'
            '<a href="https://superiorcourt.maricopa.gov/media/b2/other.pdf">'
            "TX2024-000001</a>"
            " 9/8/2025 First Company v. State</p>"
        )
        self.assertEqual(
            [case["date"] for case in site.cases], ["2025-02-02", "2025-09-08"]
        )
        first = site.cases[0]
        self.assertEqual(first["docket"], "TX2024-000001 and TX2024-000002")
        self.assertEqual(first["name"], "First Company v. State")
        self.assertEqual(
            first["url"], "https://superiorcourt.maricopa.gov/media/a1/tax.pdf"
        )
        self.assertEqual(site._get_precedential_statuses(), ["Unpublished"] * 2)

    def test_missing_malformed_or_duplicate_archive_fails(self):
        valid = '<p><a href="/media/a1/tax.pdf">TX2024-000001</a> 2/2/2025 A v. B</p>'
        for invalid in (
            "<p>Currently unavailable</p>",
            valid.replace("2/2/2025", "February 2025"),
            valid.replace("/media/a1/tax.pdf", "https://example.com/tax.pdf"),
            valid.replace("/media/a1/tax.pdf", "/media/a1/tax.pdf?other=1"),
            valid + valid,
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.parse_archive(invalid)

    def test_only_a_pdf_can_be_stored_as_an_original(self):
        self.assertEqual(Site.cleanup_content(b"%PDF-1.7\n"), b"%PDF-1.7\n")
        with self.assertRaises(InvalidDocumentError):
            Site.cleanup_content(b"<html><title>Superior Court Home</title></html>")
        with self.assertRaises(ValueError):
            Site.cleanup_content(b"<html><title>Human Verification</title></html>")

    @patch.object(Site, "clerk_originals", {LEGACY_URL: CLERK_ORIGINAL})
    def test_approved_relocation_has_same_checkpoint_after_catalogue_update(self):
        row = '<p><a href="{}">TX2024-000001</a> 2/2/2025 A v. B</p>'
        original = self.parse_archive(row.format(LEGACY_URL)).cases
        updated = self.parse_archive(row.format(CLERK_URL)).cases
        self.assertEqual(original, updated)
        self.assertEqual(original[0]["url"], CLERK_URL)
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.parse_archive(row.format(LEGACY_URL) + row.format(CLERK_URL))

    @patch.object(Site, "clerk_originals", {LEGACY_URL: CLERK_ORIGINAL})
    def test_relocation_rejects_changed_archive_identity(self):
        row = f'<p><a href="{LEGACY_URL}">TX2024-000001</a> 2/2/2025 A v. B</p>'
        for invalid in (
            row.replace("000001", "000002"),
            row.replace("2/2/2025", "2/3/2025"),
            row.replace("A v. B", "C v. D"),
        ):
            with self.subTest(row=invalid), self.assertRaisesRegex(
                ValueError, "identity changed"
            ):
                self.parse_archive(invalid)


class ArizonaTaxDownloadTest(IsolatedAsyncioTestCase):
    @patch.object(Site, "clerk_originals", {LEGACY_URL: CLERK_ORIGINAL})
    async def test_download_accepts_verified_clerk_bytes_and_rejects_another_pdf(self):
        site = Site()
        site.request_delay = 0
        with patch(
            "juriscraper.OpinionSiteLinear.OpinionSiteLinear.download_content",
            new_callable=AsyncMock,
            side_effect=[CLERK_PDF, b"%PDF-1.7\nwrong ruling"],
        ) as download:
            self.assertEqual(await site.download_content(CLERK_URL), CLERK_PDF)
            with self.assertRaisesRegex(ValueError, "clerk original changed"):
                await site.download_content(CLERK_URL)
        self.assertEqual(download.await_count, 2)

    async def test_unavailable_pdf_is_retryable_but_access_refusal_stops(self):
        site = Site()
        site.request_delay = 0
        url = f"https://{site.host}/media/ruling/test.pdf"
        request = httpx.Request("GET", url)
        for status, raised in (
            (404, InvalidDocumentError),
            (403, httpx.HTTPStatusError),
        ):
            with self.subTest(status=status):
                response = httpx.Response(status, request=request)
                failure = httpx.HTTPStatusError(
                    "publisher response", request=request, response=response
                )
                with patch(
                    "juriscraper.OpinionSiteLinear.OpinionSiteLinear.download_content",
                    new_callable=AsyncMock,
                    side_effect=failure,
                ), self.assertRaises(raised):
                    await site.download_content(url)

    async def test_html_refusal_stops_before_the_native_skip_path(self):
        site = Site()
        site.request_delay = 0
        url = f"https://{site.host}/media/ruling/test.pdf"
        request = httpx.Request("GET", url)
        for status, body, raised in (
            (200, b"<title>Superior Court Home</title>", InvalidDocumentError),
            (200, b"<title>Human Verification</title>", ValueError),
            (403, b"<title>Forbidden</title>", httpx.HTTPStatusError),
        ):
            with self.subTest(status=status, raised=raised):
                response = httpx.Response(status, request=request, content=body)
                failure = UnexpectedContentTypeError(
                    "publisher HTML response", data={"response": response}
                )
                with patch(
                    "juriscraper.OpinionSiteLinear.OpinionSiteLinear.download_content",
                    new_callable=AsyncMock,
                    side_effect=failure,
                ), self.assertRaises(raised):
                    await site.download_content(url)
