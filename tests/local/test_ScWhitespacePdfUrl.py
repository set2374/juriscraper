import unittest
from unittest.mock import patch

from lxml.html import fromstring

from juriscraper.lib.exceptions import EmptyFileError
from juriscraper.OpinionSiteLinear import OpinionSiteLinear
from juriscraper.opinions.united_states.state import sc, scctapp_u


SAMPLE_HTML = """
<div>
  <div class="result-heading"><h3>December 23, 2026</h3></div>
  <div class="case-result">
    <span class="case-number">2022-001641</span>
    <span class="case-name">Robert Klomparens v. SCDHEC</span>
    <a class="download-link" href="https://www.sccourts.org/media/opinions/unpublishedopinions/HTMLFiles/COA/2026-UP-562 .pdf">Download</a>
  </div>
  <div class="case-result">
    <span class="case-number">2024-000868</span>
    <span class="case-name">Thomas &amp; Nicole Betancourt v. City of Mullins Zoning Board</span>
    <a class="download-link" href="  https://www.sccourts.org/media/opinions/unpublishedopinions/HTMLFiles/COA/2026-UP-563  .pdf  ">Download</a>
  </div>
  <div class="case-result">
    <span class="case-number">2025-000611</span>
    <span class="case-name">State v. Mark T. Frick</span>
    <a class="download-link" href="https://www.sccourts.org/media/opinions/unpublishedopinions/HTMLFiles/COA/2026-UP-572.pdf">Download</a>
  </div>
</div>
"""


class ScWhitespacePdfUrlTest(unittest.IsolatedAsyncioTestCase):
    def test_process_html_preserves_exact_internal_spaces_and_strips_outer_whitespace(self):
        site = scctapp_u.Site()
        site.html = fromstring(SAMPLE_HTML)
        site._process_html()

        self.assertEqual(
            [case["url"] for case in site.cases],
            [
                "https://www.sccourts.org/media/opinions/unpublishedopinions/HTMLFiles/COA/2026-UP-562 .pdf",
                "https://www.sccourts.org/media/opinions/unpublishedopinions/HTMLFiles/COA/2026-UP-563  .pdf",
                "https://www.sccourts.org/media/opinions/unpublishedopinions/HTMLFiles/COA/2026-UP-572.pdf",
            ],
        )

    async def test_download_content_exact_two_space_success_does_not_retry(self):
        site = scctapp_u.Site()
        two_space_url = (
            "https://www.sccourts.org/media/opinions/unpublishedopinions/"
            "HTMLFiles/COA/2026-UP-563  .pdf"
        )

        with (
            patch.object(sc.Site, "test_mode_enabled", return_value=False),
            patch.object(
                OpinionSiteLinear,
                "download_content",
                return_value=b"%PDF-1.7 exact",
            ) as mocked,
        ):
            payload = await site.download_content(two_space_url)

        self.assertEqual(payload, b"%PDF-1.7 exact")
        self.assertEqual(mocked.await_count, 1)
        self.assertEqual(mocked.await_args_list[0].args[0], two_space_url)

    async def test_download_content_broken_double_space_falls_back_to_single_space(self):
        site = scctapp_u.Site()
        double_url = (
            "https://www.sccourts.org/media/opinions/unpublishedopinions/"
            "HTMLFiles/COA/2026-UP-563  .pdf"
        )
        single_url = (
            "https://www.sccourts.org/media/opinions/unpublishedopinions/"
            "HTMLFiles/COA/2026-UP-563 .pdf"
        )

        async def fake_parent_download(url, *args, **kwargs):
            if url == single_url:
                return b"%PDF-1.7 single"
            raise EmptyFileError(url)

        with (
            patch.object(sc.Site, "test_mode_enabled", return_value=False),
            patch.object(
                OpinionSiteLinear,
                "download_content",
                side_effect=fake_parent_download,
            ) as mocked,
        ):
            payload = await site.download_content(double_url)

        self.assertEqual(payload, b"%PDF-1.7 single")
        self.assertEqual(
            [call.args[0] for call in mocked.await_args_list],
            [double_url, single_url],
        )

    async def test_download_content_broken_double_space_falls_back_to_zero_space(self):
        site = scctapp_u.Site()
        double_url = (
            "https://www.sccourts.org/media/opinions/unpublishedopinions/"
            "HTMLFiles/COA/2026-UP-563  .pdf"
        )
        single_url = (
            "https://www.sccourts.org/media/opinions/unpublishedopinions/"
            "HTMLFiles/COA/2026-UP-563 .pdf"
        )
        zero_url = (
            "https://www.sccourts.org/media/opinions/unpublishedopinions/"
            "HTMLFiles/COA/2026-UP-563.pdf"
        )

        async def fake_parent_download(url, *args, **kwargs):
            if url == zero_url:
                return b"%PDF-1.7 canonical"
            raise EmptyFileError(url)

        with (
            patch.object(sc.Site, "test_mode_enabled", return_value=False),
            patch.object(
                OpinionSiteLinear,
                "download_content",
                side_effect=fake_parent_download,
            ) as mocked,
        ):
            payload = await site.download_content(double_url)

        self.assertEqual(payload, b"%PDF-1.7 canonical")
        self.assertEqual(
            [call.args[0] for call in mocked.await_args_list],
            [double_url, single_url, zero_url],
        )

    async def test_download_content_broken_single_space_falls_back_to_zero_space(self):
        site = scctapp_u.Site()
        single_url = (
            "https://www.sccourts.org/media/opinions/unpublishedopinions/"
            "HTMLFiles/COA/2026-UP-562 .pdf"
        )
        zero_url = (
            "https://www.sccourts.org/media/opinions/unpublishedopinions/"
            "HTMLFiles/COA/2026-UP-562.pdf"
        )

        async def fake_parent_download(url, *args, **kwargs):
            if url == zero_url:
                return b"%PDF-1.7 canonical-single"
            raise EmptyFileError(url)

        with (
            patch.object(sc.Site, "test_mode_enabled", return_value=False),
            patch.object(
                OpinionSiteLinear,
                "download_content",
                side_effect=fake_parent_download,
            ) as mocked,
        ):
            payload = await site.download_content(single_url)

        self.assertEqual(payload, b"%PDF-1.7 canonical-single")
        self.assertEqual(
            [call.args[0] for call in mocked.await_args_list],
            [single_url, zero_url],
        )

    async def test_download_content_propagates_empty_file_without_spaces(self):
        site = scctapp_u.Site()
        missing_url = (
            "https://www.sccourts.org/media/opinions/unpublishedopinions/"
            "HTMLFiles/COA/2026-UP-999.pdf"
        )

        with (
            patch.object(sc.Site, "test_mode_enabled", return_value=False),
            patch.object(
                OpinionSiteLinear,
                "download_content",
                side_effect=EmptyFileError(missing_url),
            ) as mocked,
        ):
            with self.assertRaises(EmptyFileError):
                await site.download_content(missing_url)

        self.assertEqual(mocked.await_count, 1)
