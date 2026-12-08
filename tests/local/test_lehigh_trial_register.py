from datetime import date
import unittest
from unittest.mock import AsyncMock, patch

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state import __all__ as scheduled_state_sources
from juriscraper.opinions.united_states.state import pactcompllehigh as lehigh

DAY = date(2026, 11, 6)
PUBLIC_URL = "https://www.lccpa.org/opinions/PDFs/OPS31/LCCPA_OP_12345.pdf"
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
