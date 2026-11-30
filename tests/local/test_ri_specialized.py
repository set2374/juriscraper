import unittest
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlsplit

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state.ritrib import Site as TrafficSite
from juriscraper.opinions.united_states.state.riwcc import Site as CompensationSite


class RhodeIslandSpecializedCourtTests(unittest.IsolatedAsyncioTestCase):
    async def test_traffic_historical_amendment_requires_both_dockets(self):
        site = TrafficSite()
        self.addAsyncCleanup(site.request["session"].aclose)
        case = {
            "url": "https://www.courts.ri.gov/Decisions/T17-0012Amended.pdf",
            "docket": "T17-0012 and T17-0013 (Amended)",
            "date": "2018-10-16",
            "name": "Respondent Example v. Appellant Example",
        }
        await site._reconcile_docket(case)
        text = (
            "STATE OF RHODE ISLAND\nRHODE ISLAND TRAFFIC TRIBUNAL\n"
            "RESPONDENT EXAMPLE v. APPELLANT EXAMPLE  C.A. No. T2017-0012\n"
            "C.A. No. T17-0013\nDECISION AND ORDER\nDATE: 10/16/2018\f"
        )
        with patch.object(site, "_extract_with_caption_ocr", AsyncMock(return_value=text)):
            await site._validate_original(b"%PDF-1.5", case)
        with patch.object(
            site, "_extract_with_caption_ocr",
            AsyncMock(return_value=text.replace("T17-0013", "T17-0014")),
        ):
            with self.assertRaisesRegex(InvalidDocumentError, "docket conflicts"):
                await site._validate_original(b"%PDF-1.5", case)
        with self.assertRaisesRegex(ValueError, "Invalid Rhode Island Traffic Tribunal docket"):
            await site._reconcile_docket({**case, "docket": "T17-0012 and Unknown"})

    async def test_compensation_bundle_requires_each_signed_docket(self):
        site = CompensationSite()
        self.addAsyncCleanup(site.request["session"].aclose)
        self.assertIn(
            """RIJCourt:"Workers'' Compensation" """.strip(),
            parse_qs(urlsplit(site.url).query)["querytext"][0],
        )
        case = {
            "docket": "2022-02577, 2022-02746, and 2022-02747",
            "date": "2026-10-26",
            "name": "Applicant Example v. Business Company",
        }
        await site._reconcile_docket(case)
        text = "".join(
            "STATE OF RHODE ISLAND\nWORKERS’ COMPENSATION COURT\n"
            f"Applicant Example vs. Business Company ) W.C.C, 2022-{suffix}\n"
            "FINAL DECREE OF THE APPELLATE DIVISION\n"
            "Entered as the final decree of this Court this 26th day of October, 2026.\f"
            for suffix in ("02577", "02746", "02747")
        )
        for original, problem in (
            (text, None),
            (text.replace("02747", "02748"), "docket conflicts"),
            (text.replace("26th", "25th"), "date conflicts"),
        ):
            with (
                self.subTest(problem=problem),
                patch.object(
                    site, "_extract_with_caption_ocr", AsyncMock(return_value=original)
                ),
            ):
                if problem:
                    with self.assertRaisesRegex(InvalidDocumentError, problem):
                        await site._validate_original(b"%PDF-1.5", case)
                else:
                    await site._validate_original(b"%PDF-1.5", case)

    async def test_historical_compensation_year_keeps_a_printed_century(self):
        site = CompensationSite()
        self.addAsyncCleanup(site.request["session"].aclose)
        case = {
            "docket": "1996-02254",
            "date": "1999-10-12",
            "name": "Applicant v. Employer",
        }
        await site._reconcile_docket(case)
        for year in ("96", "1996", "2096"):
            caption = (
                "STATE OF RHODE ISLAND\nWORKERS’ COMPENSATION COURT\n"
                f"Applicant v. Employer ) W.C.C. No. {year}-02254\n"
                "DECISION\n"
            )
            with (
                self.subTest(year=year),
                patch.object(
                    site, "_extract_with_caption_ocr", AsyncMock(return_value=caption)
                ),
            ):
                if year == "2096":
                    with self.assertRaisesRegex(InvalidDocumentError, "docket conflicts"):
                        await site._validate_original(b"%PDF-1.5", case)
                else:
                    await site._validate_original(b"%PDF-1.5", case)

    async def test_traffic_uses_panel_docket_and_signed_date(self):
        site = TrafficSite()
        self.addAsyncCleanup(site.request["session"].aclose)
        case = {
            "url": "https://www.courts.ri.gov/Decisions/RITT-T2026-0005.pdf",
            "docket": "T2026-0005",
            "date": "2026-11-17",
            "name": "State of Rhode Island v. Chantal Jones",
        }
        await site._reconcile_docket(case)
        text = (
            "STATE OF RHODE ISLAND\nRHODE ISLAND TRAFFIC TRIBUNAL\n"
            "STATE OF RHODE ISLAND v. CHANTAL JONES  C.A. No. T26-0005\n"
            "DECISION\nThe hearing took place on August 26, 2026.\f"
            "ENTERED:\nDATE: _Nov. 17, 2026\f"
        )
        for original, problem in (
            (text, None),
            (text.replace("T26-", "M26-"), "docket conflicts"),
            (text.replace("Nov. 17", "Nov. 18"), "date conflicts"),
            (text.replace("CHANTAL JONES", "DIFFERENT PERSON"), "party conflicts"),
        ):
            with (
                self.subTest(problem=problem),
                patch.object(
                    site, "_extract_with_caption_ocr", AsyncMock(return_value=original)
                ),
            ):
                if problem:
                    with self.assertRaisesRegex(InvalidDocumentError, problem):
                        await site._validate_original(b"%PDF-1.5", case)
                else:
                    await site._validate_original(b"%PDF-1.5", case)
