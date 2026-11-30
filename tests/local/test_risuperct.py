import unittest
from datetime import date
from hashlib import sha256
from unittest.mock import patch

import httpx

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state.risuperct import Site


def row(number=1, **overrides):
    cells = {
        "RIJCourt": "Superior",
        "ContentType": "RIJDecision",
        "Path": f"https://www.courts.ri.gov/Decisions/P2-2026-{number:04d}.pdf",
        "RIJDateOWSDATE": "5/1/2026 4:00:00 AM;2026-05-01T04:00:00Z",
        "RIJLongTitleOWSMTXT": f"State v. Example {number}",
        "RIJLongNumberOWSMTXT": f"P2-2026-{number:04d}",
    }
    cells.update(overrides)
    return {
        "Cells": {
            "results": [
                {"Key": key, "Value": value} for key, value in cells.items()
            ]
        }
    }


def page(total, *rows):
    results = {
        "TotalRows": total,
        "TotalRowsIncludingDuplicates": total,
        "RowCount": len(rows),
        "Table": {"Rows": {"results": list(rows)}},
    }
    primary = {"RelevantResults": results}
    return {"d": {"query": {"PrimaryQueryResult": primary}}}


class SuperiorCourtRegisterTests(unittest.IsolatedAsyncioTestCase):
    async def parse(self, replies, original=None, receipts=None):
        site = Site()
        site.first_day = date(2025, 1, 1)
        site.end_day = date(2027, 1, 1)
        site.page_size = 2
        site.request_delay = 0
        site.docket_receipts = receipts or {}
        site.url = site._page_url(0)
        await site.request["session"].aclose()

        def respond(request):
            if request.url.path.endswith(".pdf"):
                return httpx.Response(
                    200,
                    headers={"Content-Type": "application/pdf"},
                    content=original,
                )
            self.assertEqual(request.url.path, "/_api/search/query")
            self.assertIn("RIJCourt:Superior", request.url.params["querytext"])
            self.assertIn("RIJPublishedOrder", request.url.params["querytext"])
            self.assertEqual(
                request.url.params["sortlist"], "'[DocId]:ascending'"
            )
            payload = replies[int(request.url.params["startrow"])]
            return httpx.Response(200, json=payload)

        transport = httpx.MockTransport(respond)
        client = httpx.AsyncClient(transport=transport)
        self.addAsyncCleanup(client.aclose)
        site.request["session"] = client
        await site.parse()
        self.assertEqual(site.url, site._page_url(0))
        return site

    def doctor_response(self, pdf, status, payload):
        def respond(request):
            self.assertEqual(request.url.path, "/extract/doc/text/")
            self.assertNotIn("ocr_available", request.url.params)
            self.assertIn(pdf, request.content)
            return httpx.Response(status, json=payload)

        client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        return patch(
            "juriscraper.opinions.united_states.state.risuperct.AsyncClient",
            return_value=client,
        )

    async def test_original_caption_admission(self):
        pdf = b"%PDF-1.5 valid"
        title = "Lucas Reyes and Alba Reyes v. Mortgage Registration Systems"
        site = await self.parse(
            {0: page(1, row(RIJLongTitleOWSMTXT=title))}, pdf
        )
        url = site[0]["download_urls"]
        header = "STATE OF RHODE ISLAND\nPROVIDENCE, SC.   SUPERIOR COURT\n"
        other_caption = (
            "DISCOVER BANK, Plaintiff\n v. \n"
            "DIANA OBRIEN-AUTY, Defendant    Civil Action No. PC-2026-0001\n"
            "DECISION\nThe case of Lucas Reyes against Mortgage Registration "
            "Systems is distinguishable.\f"
        )
        with self.doctor_response(pdf, 200, {"content": header + other_caption}):
            with self.assertRaisesRegex(InvalidDocumentError, "conflicts"):
                await site.download_content(url, doctor_is_available=False)

        for caption in (
            "LUCAS AND ALBA REYES\n v. \nMORTGAGE REGISTRATION SYSTEMS\n",
            "LUCAS REYES\n v. \nTHE NEW ENGLAND SERVICING GROUP\n",
            "IN RE: PETITION OF THE NEW ENGLAND SERVICING GROUP\n",
            "\f" + header + other_caption,
        ):
            with self.subTest(caption=caption):
                with self.doctor_response(pdf, 200, {"content": header + caption}):
                    self.assertEqual(
                        await site.download_content(url, doctor_is_available=False),
                        pdf,
                    )

    async def test_unavailable_or_invalid_extraction_fails_closed(self):
        pdf = b"%PDF-1.5 valid"
        title = "Kristin and Matthew Riley v. Narragansett Pension Board"
        site = await self.parse(
            {0: page(1, row(RIJLongTitleOWSMTXT=title))}, pdf
        )
        url = site[0]["download_urls"]
        for status, payload in ((503, {}), (200, {"content": []})):
            with self.subTest(status=status):
                with self.doctor_response(pdf, status, payload):
                    with self.assertRaisesRegex(InvalidDocumentError, "extraction"):
                        await site.download_content(url, doctor_is_available=False)

    async def test_conflicting_title_cannot_use_cached_docket_original(self):
        pdf = b"%PDF-1.5 valid"
        url = "https://www.courts.ri.gov/Decisions/P2-2026-0001.pdf"
        bad_row = row(
            RIJLongNumberOWSMTXT="P2-2006-0001",
            RIJLongTitleOWSMTXT="Mark and Susan Steele v. South Kingstown",
        )
        receipts = {url: ("P2-2006-0001", "P2-2026-0001", sha256(pdf).hexdigest())}
        caption = (
            "STATE OF RHODE ISLAND\nPROVIDENCE, SC.   SUPERIOR COURT\n"
            "KRISTIN RILEY AND MATTHEW RILEY\n v. \nNARRAGANSETT PENSION BOARD\n"
            "Civil Action No. PC-2026-0001\n"
            "DECISION\n"
        )
        with self.doctor_response(pdf, 200, {"content": caption}):
            with self.assertRaisesRegex(InvalidDocumentError, "conflicts"):
                await self.parse({0: page(1, bad_row)}, pdf, receipts)

    async def test_all_pages_through_native_normalization(self):
        replies = {0: page(3, row(), row(2)), 2: page(3, row(3))}
        site = await self.parse(replies)
        records = {item["docket_numbers"]: item for item in site}
        self.assertEqual(
            set(records), {"P2-2026-0001", "P2-2026-0002", "P2-2026-0003"}
        )
        first = records["P2-2026-0001"]
        self.assertEqual(first["case_dates"], date(2026, 5, 1))
        third = records["P2-2026-0003"]
        self.assertTrue(third["download_urls"].endswith("P2-2026-0003.pdf"))

    async def test_rejects_short_page_and_changing_totals(self):
        for replies in (
            {0: page(3, row())},
            {0: page(3, row(), row(2)), 2: page(4, row(3))},
        ):
            with (
                self.subTest(replies=replies),
                self.assertRaisesRegex(ValueError, "Incomplete"),
            ):
                await self.parse(replies)

    async def test_rejects_repeated_url(self):
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            await self.parse({0: page(3, row(), row(2)), 2: page(3, row())})

    async def test_rejects_wrong_source_and_nondispositions(self):
        for invalid in (
            row(RIJCourt="Supreme"),
            row(ContentType="RIJAdministrativeOrder"),
            row(Path="https://example.org/Decisions/test.pdf"),
        ):
            with (
                self.subTest(invalid=invalid),
                self.assertRaisesRegex(ValueError, "Unexpected"),
            ):
                await self.parse({0: page(1, invalid)})

    async def test_rejects_missing_or_conflicting_metadata(self):
        for invalid in (
            row(RIJLongNumberOWSMTXT=None),
            row(RIJDateOWSDATE=""),
            row(RIJDateOWSDATE="5/1/2026 4:00:00 AM;2026-05-02T04:00:00Z"),
            row(RIJDateOWSDATE="5/1/2024 4:00:00 AM;2024-05-01T04:00:00Z"),
        ):
            with (
                self.subTest(invalid=invalid),
                self.assertRaisesRegex(ValueError, "Rhode Island"),
            ):
                await self.parse({0: page(1, invalid)})

    async def test_fails_closed_on_unreconciled_publisher_docket(self):
        bad_row = row(RIJLongNumberOWSMTXT="P2-2006-0001")
        with self.assertRaisesRegex(ValueError, "Unresolved"):
            await self.parse({0: page(1, bad_row)})

    async def test_docket_receipt_requires_the_reviewed_original(self):
        pdf = b"%PDF-1.5 valid"
        bad_row = row(RIJLongNumberOWSMTXT="P2-2006-0001")
        url = "https://www.courts.ri.gov/Decisions/P2-2026-0001.pdf"
        receipts = {
            url: ("P2-2006-0001", "P2-2026-00001", sha256(pdf).hexdigest())
        }
        site = await self.parse({0: page(1, bad_row)}, pdf, receipts)
        self.assertEqual(site[0]["docket_numbers"], "P2-2026-00001")
        for rows in ((row(2), bad_row), (bad_row, row(2))):
            with self.subTest(rows=rows):
                mixed = await self.parse({0: page(2, *rows)}, pdf, receipts)
                contents = {item["download_urls"]: item.get("content") for item in mixed}
                self.assertEqual(contents[url], pdf)
                self.assertIsNone(
                    contents["https://www.courts.ri.gov/Decisions/P2-2026-0002.pdf"]
                )
        with self.assertRaisesRegex(ValueError, "original changed"):
            await self.parse({0: page(1, bad_row)}, b"%PDF-1.5 new", receipts)

    def test_accepts_pdf_originals_only(self):
        self.assertEqual(Site.cleanup_content(b"%PDF-1.7"), b"%PDF-1.7")
        with self.assertRaises(InvalidDocumentError):
            Site.cleanup_content(b"<html>Outside scope</html>")
