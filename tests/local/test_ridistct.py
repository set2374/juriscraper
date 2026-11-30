import unittest
from datetime import date
from hashlib import sha256
from unittest.mock import AsyncMock, patch

import httpx

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state.ridistct import Site


class DistrictCourtRegisterTests(unittest.IsolatedAsyncioTestCase):
    async def test_entered_date_receipt_binds_original_bytes(self):
        site = Site()
        self.addAsyncCleanup(site.request["session"].aclose)
        url = "https://www.courts.ri.gov/Decisions/District-AA23-86.pdf"
        original = b"%PDF-1.5 reviewed"
        site.date_receipts = {
            url: ("2025-08-28", "2025-08-29", sha256(original).hexdigest())
        }
        listing = {"url": url, "date": "2025-08-28", "docket": "AA-2023-0086"}
        case = dict(listing)
        with patch.object(site, "download_content", AsyncMock(return_value=original)):
            await site._reconcile_docket(case)
        self.assertEqual(case["date"], "2025-08-29")
        self.assertEqual(case["content"], original)

        with patch.object(site, "download_content", AsyncMock(return_value=b"%PDF-1.5 changed")):
            with self.assertRaisesRegex(ValueError, "date receipt changed"):
                await site._reconcile_docket(dict(listing))

    async def test_consolidated_register_entry_requires_each_docket(self):
        site = Site()
        self.addAsyncCleanup(site.request["session"].aclose)
        case = {
            "url": "https://www.courts.ri.gov/Decisions/District-AA22-86_87.pdf",
            "docket": "AA-2022-0086 and AA-2022-0087",
            "date": "2026-11-23",
            "name": "In re consolidated proceeding",
        }
        await site._reconcile_docket(case)
        text = (
            "STATE OF RHODE ISLAND     DISTRICT COURT\n"
            "A.A. No. 22-86\nA.A. No. 22-87\nORDER"
        )
        with patch.object(site, "_extract_original_text", AsyncMock(return_value=text)):
            await site._validate_original(b"%PDF-1.5", case)
        with patch.object(
            site, "_extract_original_text", AsyncMock(return_value=text.replace("22-87", "22-88"))
        ):
            with self.assertRaisesRegex(InvalidDocumentError, "docket conflicts"):
                await site._validate_original(b"%PDF-1.5", case)

    async def test_admits_only_the_registered_district_original(self):
        url = "https://www.courts.ri.gov/Decisions/District-AA22-86.pdf"
        original = b"%PDF-1.5 verified"
        fields = {
            "Path": url,
            "RIJCourt": "District",
            "ContentType": "RIJDecision",
            "RIJDateOWSDATE": "11/23/2026 5:00:00 AM;2026-11-23T05:00:00Z",
            "RIJLongTitleOWSMTXT": (
                "Laurie Vieira v. Department of Labor and Training, Board of Review"
            ),
            "RIJLongNumberOWSMTXT": "AA-2022-0086",
        }
        rows = [
            {"Cells": {"results": [
                {"Key": field, "Value": value} for field, value in fields.items()
            ]}}
        ]
        response = {
            "d": {"query": {"PrimaryQueryResult": {"RelevantResults": {
                "TotalRows": 1, "TotalRowsIncludingDuplicates": 1, "RowCount": 1,
                "Table": {"Rows": {"results": rows}},
            }}}}
        }

        def publisher(request):
            if request.url.path.endswith(".pdf"):
                return httpx.Response(
                    200, headers={"Content-Type": "application/pdf"}, content=original
                )
            self.assertIn("RIJCourt:District", request.url.params["querytext"])
            return httpx.Response(200, json=response)

        site = Site()
        site.first_day = date(2025, 1, 1)
        site.end_day = date(2027, 1, 1)
        site.url = site._page_url(0)
        await site.request["session"].aclose()
        caption = (
            "STATE OF RHODE ISLAND                    DISTRICT COURT\n"
            "PROVIDENCE, Sc.                          SIXTH DIVISION\n"
            "Ruth Glover                     No. 6AA-2022-00034\n"
            "Laurie Vieira                   No. 6AA-2022-00086\n"
            "v.\nDEPARTMENT OF LABOR AND TRAINING, BOARD OF REVIEW\n"
            "ORDER\nEntered as an Order of this Court at Providence on this "
            "23rd day of November, 2026.\f"
        )
        async with httpx.AsyncClient(transport=httpx.MockTransport(publisher)) as client:
            site.request["session"] = client
            await site.parse()
            self.assertEqual(site[0]["docket_numbers"], "AA-2022-0086")
            self.assertEqual(site[0]["case_dates"], date(2026, 11, 23))
            for text, mistake in (
                (caption, None),
                (caption.replace("DISTRICT COURT", "SUPERIOR COURT"), "heading"),
                (caption.replace("00086", "00087"), "docket conflicts"),
                (caption.replace("23rd", "24th"), "date conflicts"),
            ):
                with (
                    self.subTest(mistake=mistake),
                    patch.object(site, "_extract_original_text", AsyncMock(return_value=text)),
                ):
                    if mistake:
                        with self.assertRaisesRegex(InvalidDocumentError, mistake):
                            await site.download_content(url, doctor_is_available=False)
                    else:
                        self.assertEqual(
                            await site.download_content(url, doctor_is_available=False),
                            original,
                        )
