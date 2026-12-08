import json
import os
from datetime import date
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state import __all__ as scheduled_state_sources
from juriscraper.opinions.united_states.state import pactcompllehigh as lehigh

DAY = date(2026, 11, 6)
PUBLIC_URL = "https://www.lccpa.org/opinions/PDFs/OPS31/LCCPA_OP_12345.pdf"
ALTERNATE_URL = PUBLIC_URL.replace("12345", "54321")
CANONICAL_PDF = b"%PDF-canonical"
ALTERNATE_PDF = b"%PDF-alternate wrapper"
ORDER = """
IN THE COURT OF COMMON PLEAS OF LEHIGH COUNTY, PENNSYLVANIA
CRIMINAL DIVISION
COMMONWEALTH OF PENNSYLVANIA : Superior Court No. 1234 EDA 2026
v. : Lower Court No. CR-0040-2026
FIRST PARTY :
ORDER
NOW, this 6th
day of November, 2026, the motion is GRANTED.
BY THE COURT:
____________________
Thomas M. Caffrey, J.
"""
CIVIL = """
IN THE COURT OF COMMON PLEAS OF LEHIGH COUNTY, PENNSYLVANIA
CIVIL DIVISION
FIRST PARTY : No. 2025-C-0308
v. : (Consolidated with 2025-C-0646)
SECOND PARTY :
OPINION
The disposition follows.
\f
ORDER
AND NOW, this ____ day of November, 2026, after hearing, it is ORDERED.
BY THE COURT:
____________________
J. Brian Johnson, Judge
"""
PSI_TRANSMISSION = (
    "1. A copy of the appellant’s Pre-Sentence Investigation Report submitted for\n"
    "   review by the Superior Court, and that said report shall be sealed to\n"
    "   preserve its confidentiality pursuant to Pa.R.Crim.P. 703.\n"
)
ASSESSMENT_TRANSMISSION = (
    "1. A copy of Appellant’s Pre-Sentence Investigation Report and Sexually\n"
    "   Violent Predator Assessment, for review by the Superior Court, and that\n"
    "   said reports shall be sealed to preserve their confidentiality pursuant to\n"
    "   Pa.R.Crim.P. 703.\n"
)


class TestLehighOriginals(unittest.TestCase):
    def test_registered_aliases_use_the_lower_criminal_docket(self):
        for docket in ("40-2026", "CP-39-CR-0040-2026", "CR-40-2026"):
            item = dict(docket_numbers=docket, judges="Caffrey, Thomas M.", case_dates=DAY)
            self.assertEqual(lehigh.document_identifiers(item, ORDER), ("CR-0040-2026", DAY))

    def test_consolidated_civil_dockets_and_explicit_publisher_filing_date(self):
        item = dict(docket_numbers="2025-C-0308 - CV 2025-C-0646",
                    judges="Johnson, J. Brian", case_dates=DAY)
        self.assertEqual(lehigh.document_identifiers(item, CIVIL), ("2025-C-0308, 2025-C-0646", DAY))

    def test_register_filing_can_follow_the_dated_original_order(self):
        item = dict(docket_numbers="CR-40-2026", judges="Caffrey, Thomas M.", case_dates=date(2026, 11, 7))
        self.assertEqual(lehigh.document_identifiers(item, ORDER), ("CR-0040-2026", date(2026, 11, 7)))

    def test_vehicle_impoundment_is_distinct_from_sealing_or_impounding_a_record(self):
        item = dict(docket_numbers="CR-40-2026", judges="Caffrey, Thomas M.", case_dates=DAY)
        narrative = "\nThe car driven by the defendant was later found by\n  33\n\fpolice and impounded.\n"
        self.assertEqual(lehigh.document_identifiers(item, ORDER + narrative), ("CR-0040-2026", DAY))
        for restricted in ("The companion record was impounded.", "The supporting report shall be sealed."):
            with self.assertRaises(InvalidDocumentError):
                lehigh.document_identifiers(item, ORDER + narrative + restricted)

    def test_numbered_transmission_item_seals_a_separate_appellate_exhibit(self):
        item = dict(docket_numbers="CR-40-2026", judges="Caffrey, Thomas M.", case_dates=DAY)
        for transmission in (PSI_TRANSMISSION, ASSESSMENT_TRANSMISSION):
            with self.subTest(transmission=transmission):
                order = ORDER.replace("BY THE COURT:", transmission + "BY THE COURT:")
                self.assertEqual(lehigh.document_identifiers(item, order), ("CR-0040-2026", DAY))

    def test_transmission_item_does_not_clear_other_access_markers(self):
        item = dict(docket_numbers="CR-40-2026", judges="Caffrey, Thomas M.", case_dates=DAY)
        order = ORDER.replace("BY THE COURT:", PSI_TRANSMISSION + "BY THE COURT:")
        for restricted in (
            order + "\nThis opinion shall be sealed.\n",
            order.replace("FIRST PARTY", "FIRST PARTY, JUVENILE DIVISION"),
            order.replace("Pre-Sentence Investigation Report", "record in this case"),
            order.replace("703.", "703. The opinion remains under seal."),
            ORDER + PSI_TRANSMISSION,
            order + "\nPRE-SENTENCE INVESTIGATION REPORT\n",
            order + "\nSEXUALLY VIOLENT PREDATOR ASSESSMENT\n",
        ):
            with self.subTest(restricted=restricted), self.assertRaisesRegex(
                InvalidDocumentError, "access review marker"
            ):
                lehigh.document_identifiers(item, restricted)

    def test_original_binding_rejects_conflicts_and_protected_content(self):
        item = dict(docket_numbers="CR-40-2026", judges="Caffrey, Thomas M.", case_dates=DAY)
        for invalid in (
            ORDER.replace("LEHIGH", "YORK"),
            ORDER.replace("CR-0040", "CP-24-CR-0040"),
            ORDER.replace("CR-0040", "CR-0041"),
            ORDER.replace("6th", "7th"),
            ORDER.replace("6th", "2nd"),
            ORDER.replace("November", "December"),
            ORDER.replace("Caffrey", "Steinberg"),
            ORDER.replace("the motion is GRANTED", "the underlying record is sealed"),
            ORDER.replace("ORDER\n", "SECOND PARTY : No. CR-1234-2026\nORDER\n", 1),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(InvalidDocumentError):
                lehigh.document_identifiers(item, invalid)


class TestLehighSite(unittest.IsolatedAsyncioTestCase):
    def duplicate_receipt(self):
        return {
            "court_id": "pactcompllehigh",
            "docket": "CR-0040-2026, CR-0061-2026",
            "filed": DAY.isoformat(),
            "canonical": {"url": PUBLIC_URL, "sha256": sha256(CANONICAL_PDF).hexdigest()},
            "alternate": {"url": ALTERNATE_URL, "sha256": sha256(ALTERNATE_PDF).hexdigest()},
        }

    def row(self, url, docket):
        return {
            "url": url, "name": "First Party", "docket": docket,
            "judge": "Caffrey, Thomas M.", "date": DAY, "posted": date(2026, 11, 30),
        }

    async def test_duplicate_receipt_accounts_for_both_listings_and_keeps_other_orders(self):
        separate = PUBLIC_URL.replace("12345", "11111")
        rows = [self.row(PUBLIC_URL, "40-2026"), self.row(ALTERNATE_URL, "61-2026"),
                self.row(separate, "40-2026")]
        async with lehigh.Site() as site:
            download = AsyncMock(side_effect=(CANONICAL_PDF, ALTERNATE_PDF))
            with (
                patch.object(site, "discover_pages", AsyncMock(return_value=rows)),
                patch.object(site, "duplicate_receipts", return_value=[self.duplicate_receipt()]),
                patch.object(site, "download_content", download),
                self.assertLogs(lehigh.__name__, "INFO") as report,
            ):
                await site._process_html()
            self.assertEqual([row["url"] for row in site.cases], [PUBLIC_URL, separate])
            self.assertEqual(set(site.listed), {PUBLIC_URL, ALTERNATE_URL, separate})
            self.assertEqual([call.args[0] for call in download.await_args_list], [PUBLIC_URL, ALTERNATE_URL])
            self.assertIn("1 reviewed duplicate copies across 3 publication links", report.output[0])

    async def test_changed_original_or_listing_never_suppresses_an_alternate(self):
        cases = (
            ([self.row(ALTERNATE_URL, "61-2026")], (), 0),
            ([self.row(PUBLIC_URL, "40-2026"), self.row(ALTERNATE_URL, "99-2026")], (), 0),
            ([self.row(PUBLIC_URL, "40-2026"), self.row(ALTERNATE_URL, "61-2026")],
             (CANONICAL_PDF, b"%PDF-a different order"), 2),
            ([self.row(PUBLIC_URL, "40-2026"), self.row(ALTERNATE_URL, "61-2026")],
             (InvalidDocumentError("unavailable"),), 1),
        )
        async with lehigh.Site() as site:
            for rows, downloads, calls in cases:
                download = AsyncMock(side_effect=downloads)
                with (
                    self.subTest(rows=rows, downloads=downloads),
                    patch.object(site, "discover_pages", AsyncMock(return_value=rows)),
                    patch.object(site, "duplicate_receipts", return_value=[self.duplicate_receipt()]),
                    patch.object(site, "download_content", download),
                ):
                    await site._process_html()
                    self.assertEqual([row["url"] for row in site.cases], [row["url"] for row in rows])
                    self.assertEqual(download.await_count, calls)

    async def test_duplicate_validation_stops_on_publisher_denial(self):
        async with lehigh.Site() as site:
            site.listed = {PUBLIC_URL: self.row(PUBLIC_URL, "40-2026"),
                           ALTERNATE_URL: self.row(ALTERNATE_URL, "61-2026")}
            download = AsyncMock(side_effect=ValueError("publisher declined the request"))
            with (
                patch.object(site, "duplicate_receipts", return_value=[self.duplicate_receipt()]),
                patch.object(site, "download_content", download),
                self.assertRaisesRegex(ValueError, "publisher declined"),
            ):
                await site.reviewed_duplicates()
            download.assert_awaited_once_with(PUBLIC_URL)

    async def test_duplicate_receipt_requires_safe_file_and_nonoverlapping_urls(self):
        async with lehigh.Site() as site:
            with TemporaryDirectory() as directory:
                receipt = Path(directory) / "receipt.json"
                link = Path(directory) / "link.json"
                link.symlink_to(receipt)
                entry = self.duplicate_receipt()
                packet = {"schema_version": 1, "groups": [], "aliases": [entry]}
                receipt.write_text(json.dumps(packet), encoding="utf-8")
                with patch.dict(os.environ, {lehigh.RECEIPTS_ENV: str(link)}):
                    with self.assertRaises(InvalidDocumentError):
                        site.duplicate_receipts()
                with patch.dict(os.environ, {lehigh.RECEIPTS_ENV: str(receipt)}):
                    with patch.object(lehigh.os, "fstat", return_value=SimpleNamespace(st_mode=0o100664, st_uid=0)):
                        with self.assertRaises(InvalidDocumentError):
                            site.duplicate_receipts()
                    with patch.object(lehigh.os, "fstat", return_value=SimpleNamespace(st_mode=0o100644, st_uid=0)):
                        self.assertEqual(site.duplicate_receipts(), [entry])
                        packet["aliases"].append(entry)
                        receipt.write_text(json.dumps(packet), encoding="utf-8")
                        with self.assertRaises(InvalidDocumentError):
                            site.duplicate_receipts()

    async def test_native_cases_use_linked_original_checkpoints(self):
        self.assertIn("pactcompllehigh", scheduled_state_sources)
        rows = [{
            "url": PUBLIC_URL,
            "name": "Commonwealth of Pennsylvania v. First Party",
            "docket": "40-2026",
            "judge": "Caffrey, Thomas M.",
            "date": DAY,
            "posted": date(2026, 11, 30),
        }]
        async with lehigh.Site() as site:
            with patch.object(site, "discover_pages", AsyncMock(return_value=rows)):
                await site._process_html()
            self.assertEqual(site.publication_scope, "keyword_filtered")
            self.assertTrue(site.checkpoint_published_originals)
            self.assertTrue(site.publisher_checkpoint_matches(PUBLIC_URL, "CR-0040-2026", DAY))
            self.assertFalse(site.publisher_checkpoint_matches(PUBLIC_URL, "CR-0040-2026", date(2026, 11, 5)))
            self.assertFalse(site.publisher_checkpoint_matches(PUBLIC_URL, "CR-0041-2026", DAY))
            self.assertFalse(site.publisher_checkpoint_matches(PUBLIC_URL.replace("12345", "9876"), "CR-0040-2026", DAY))
            self.assertLessEqual(site.cases[0].keys(), site.valid_keys)
