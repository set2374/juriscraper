import re
from datetime import date, timedelta
from unittest import IsolatedAsyncioTestCase, TestCase

import httpx
from lxml import html

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.importer import build_module_list
from juriscraper.opinions.united_states.state import pactcompllycomi as lycoming
from juriscraper.opinions.united_states.state import __all__ as state_sources

FILED = date(2026, 6, 26)
JUDGE = "Ryan M. Tira"
HEADER = "IN THE COURT OF COMMON PLEAS OF LYCOMING COUNTY, PENNSYLVANIA\n"
ORDER = "AND NOW, this 26th day of June, 2026\nBy the Court,\nHon. Ryan M. Tira, Judge\n"
ESTATE = (
    HEADER + "IN RE: ESTATE OF          : ORPHAN’S COURT DIVISION\n"
    "TEST PARTY                : DOCKET NO.: OC-41-24-0128\n"
    "OPINION AND ORDER\n" + ORDER
)


def listing(day, filename, *, category="Civil:"):
    return f"""<div class="opinion">
        <span class="title"><a href="{lycoming.Site.origin}/uploads/opinions/{filename}">Case v. Party</a></span>
        <span class="date">{day:%m.%d.%Y}</span>
        <span class="judge">{JUDGE}</span>
        <span class="posted">(Posted: {day:%B} {day.day}th {day.year})</span>
        <span class="category">{category}</span>
    </div>"""


class LycomingOriginalTests(TestCase):
    def test_early_signed_order_recognizes_abbreviated_judicial_titles(self):
        caption = HEADER + "Case: No. CV 24-00,724\nOPINION\n"
        start = ORDER.split("Hon.", 1)[0]
        for signature in (
            "\n" + " " * 65 + "_" * 75 + "\n\nDate" + " " * 65 + JUDGE + ", J.\n",
            f"                        {JUDGE}, P.J.\n",
        ):
            with self.subTest(signature=signature):
                self.assertEqual(lycoming.document_identifiers(caption + start + signature, FILED, JUDGE),
                                 ("CV-24-00724", FILED))

    def test_abbreviated_title_requires_the_listed_judge_inside_the_signature_block(self):
        caption = HEADER + "Case: No. CV 24-00,724\nOPINION\n"
        start = ORDER.split("Hon.", 1)[0]
        for signature in (
            "Robert M. Tira, J.\n",
            f"Quoted from {JUDGE}, J.\n",
            f"cc: Counsel\n{JUDGE}, J.\n",
            "\n" * 11 + f"{JUDGE}, J.\n",
        ):
            with self.subTest(signature=signature), self.assertRaisesRegex(InvalidDocumentError, "register judge"):
                lycoming.document_identifiers(caption + start + signature, FILED, JUDGE)

    def test_module_is_discoverable(self):
        self.assertIn("pactcompllycomi", state_sources)
        self.assertEqual(build_module_list(lycoming.__name__), [lycoming.__name__])

    def test_caption_keeps_multiple_dockets_and_ignores_body_references(self):
        text = (
            HEADER + "Commonwealth: NO. CR-377-2025\n"
            "                     : CR-378-2025\n"
            "v.                   : CR-563-2025\n"
            "OPINION\nNo. CR-100-2024 is cited here.\n" + ORDER
        )
        self.assertEqual(lycoming.document_identifiers(text, FILED, JUDGE),
                         ("CR-377-2025, CR-378-2025, CR-563-2025", FILED))

    def test_legacy_criminal_caption_keeps_the_printed_short_year(self):
        filed = date(2004, 12, 1)
        text = (
            "IN THE COURT OF COMMON PLEAS\nLYCOMING COUNTY, PENNSYLVANIA\n"
            "COMMONWEALTH OF PENNSYLVANIA:\nCRIMINAL DIVISION\n"
            "v. Jane Example\nNo. 03-11,424\nORDER\n"
            "AND NOW, this 1st day of December 2004, "
            "relief under docket no. 03-11,424 is denied.\n"
            f"BY THE COURT:\nHon. {JUDGE}, Judge\n"
        )
        self.assertEqual(lycoming.document_identifiers(text, filed, JUDGE),
                         ("CR-03-11424", filed))

        controls = (
            text.replace("LYCOMING COUNTY", "CAMERON COUNTY"),
            text.replace("relief under docket no. 03-11,424", "relief under docket no. 03-11,425"),
            text.replace("CRIMINAL DIVISION", "CRIMINAL DIVISION\nCIVIL ACTION"),
            text.replace("CRIMINAL DIVISION", "CRIMINAL DIVISION\nCIVIL ACTION - IN EQUITY"),
            text.replace("No. 03-11,424\n", "No. 03-11,424\nNo. 03-11,425\n"),
            text + "\nThis is a sealed record.\n",
        )
        for unrelated in controls:
            with self.subTest(unrelated=unrelated), self.assertRaises(InvalidDocumentError):
                lycoming.document_identifiers(unrelated, filed, JUDGE)

    def test_legacy_criminal_aliases_keep_docket_and_county_boundaries(self):
        family = lycoming.Site.publisher_docket_family("CR-03-11424")
        pattern = re.compile(family.replace("[[:space:]", "[\\s"), re.IGNORECASE)
        for variant in (
            "CR-03-11424", "NO. 03-11,424", "NO: 03-11, 424", "03-11424",
            "CP-41-CR-0011424-2003", "CR-11424-1903", "No. 11424-2003",
        ):
            with self.subTest(variant=variant):
                self.assertRegex(variant, pattern)
        for variant in (
            "CP-40-CR-0011424-2003", "CV-03-11424", "CR-11425-2003",
            "CR-11424-2013", "NO. 03-114240", "NO. 03-111,424",
        ):
            with self.subTest(variant=variant):
                self.assertNotRegex(variant, pattern)

    def test_civil_number_preserves_its_full_serial(self):
        original = HEADER + "Case: No. CV 24-00,724\nOPINION\n" + ORDER
        self.assertEqual(lycoming.document_identifiers(original, FILED, JUDGE),
                         ("CV-24-00724", FILED))

    def test_civil_caption_qualifies_printed_short_year_and_preserves_serial(self):
        text = (
            HEADER + "Plaintiff                  : No. 21-00,967\n"
            "v.                          : CIVIL ACTION - LAW\n"
            "Defendant                   : No. 21-01065\n"
            "OPINION\n" + ORDER
        )
        self.assertEqual(
            lycoming.document_identifiers(text, FILED, JUDGE),
            ("CV-21-00967, CV-21-01065", FILED),
        )
        with self.assertRaisesRegex(InvalidDocumentError, "bounded docket identity"):
            lycoming.document_identifiers(text.replace("CIVIL ACTION - LAW", "PLEADING"), FILED, JUDGE)
        equivalent = text.replace("By the Court", "Granted under docket no. 2021-00967.\nBy the Court")
        self.assertEqual(
            lycoming.document_identifiers(equivalent, FILED, JUDGE),
            ("CV-21-00967, CV-21-01065", FILED),
        )
        conflict = text.replace("By the Court", "Dismissed under docket no. 21-07701.\nBy the Court")
        with self.assertRaisesRegex(InvalidDocumentError, "outside its caption"):
            lycoming.document_identifiers(conflict, FILED, JUDGE)

    def test_civil_caption_recognizes_equity_and_mandamus(self):
        for division in ("- EQUITY", "– IN EQUITY", "- MANDAMUS"):
            with self.subTest(division=division):
                text = (
                    HEADER + "Plaintiff : No. 21-00,967\n"
                    f"v.        : CIVIL ACTION {division}\n"
                    "Defendant : No. 21-01065\n"
                    "OPINION\n" + ORDER
                )
                self.assertEqual(
                    lycoming.document_identifiers(text, FILED, JUDGE),
                    ("CV-21-00967, CV-21-01065", FILED),
                )

    def test_civil_caption_ignores_equity_or_mandamus_outside_the_division_field(self):
        for document in (
            "Case : No. 21-00,967\nCIVIL ACTION - EQUITY COMPLAINT\nOPINION\n",
            "Case : No. 21-00,967\nOPINION\nCIVIL ACTION - MANDAMUS\n",
            "Case : No. 21-00,967\nMOTION FOR MANDAMUS\nOPINION\n",
        ):
            with self.subTest(document=document):
                with self.assertRaisesRegex(InvalidDocumentError, "bounded docket identity"):
                    lycoming.document_identifiers(HEADER + document + ORDER, FILED, JUDGE)

    def test_civil_caption_keeps_an_existing_explicit_docket_for_the_same_identity(self):
        text = (
            HEADER + "Plaintiff : No. 2021-00967\n"
            "v.        : CIVIL ACTION — LAW\n"
            "Defendant : No. 21-00,967\n"
            "OPINION\n" + ORDER
        )
        self.assertEqual(lycoming.document_identifiers(text, FILED, JUDGE), ("2021-00967", FILED))

    def test_short_civil_docket_family_keeps_the_numeric_boundaries(self):
        pattern = lycoming.Site.publisher_docket_family("CV-21-00967").replace("[[:space:]", "[\\s")
        for variant in ("CV-21-00967", "CV-2021-967", "2021-00967", "21-967"):
            with self.subTest(variant=variant):
                self.assertRegex(variant, pattern)
        for variant in ("2020-00967", "21-1967", "21-9671", "SA-21-967", "21-967-2", "21967"):
            with self.subTest(variant=variant):
                self.assertNotRegex(variant, pattern)

    def test_issuing_court_accepts_observed_archive_caption_layouts(self):
        document = "Case: No. CV 24-00,724\nOPINION\n" + ORDER
        for heading in (
            "COURT OF COMMON PLEAS, LYCOMING COUNTY, PENNSYLVANIA\n",
            "IN THE COURT OF COMMON PLEAS FOR LYCOMING COUNTY, PENNSYLVANIA\n",
            "IN THE COURT OF COMMON PLEAS OF LYCOMING COUNTY,\n    PENNSYLVANIA\n",
            "IN THE COURT OF COMMON PLEAS OF\n    LYCOMING COUNTY,PENNSYLVANIA\n",
            "IN THE COURT OF COMMON PLEAS OF\n    LYCOMING COUNTY, PA\n",
            "COURT OF COMMON PLEAS, LYCOMING COUNTY, PA.\n",
            "COMMONWEALTH OF PA,   : IN THE COURT OF COMMON PLEAS OF\n"
            "                      : LYCOMING COUNTY, PENNSYLVANIA\n",
            "Claimant              : IN THE COURT OF COMMON PLEAS\n\n"
            "Respondent            : LYCOMING COUNTY,\n"
            "                      : PA.\n",
        ):
            with self.subTest(heading=heading):
                self.assertEqual(lycoming.document_identifiers(heading + document, FILED, JUDGE),
                                 ("CV-24-00724", FILED))

    def test_issuing_court_rejects_another_county_and_a_heading_in_the_body(self):
        caption = "Case: No. CV 24-00,724\nOPINION\n"
        for document in (
            "COURT OF COMMON PLEAS, CLINTON COUNTY, PENNSYLVANIA\n" + caption + ORDER,
            caption + HEADER + ORDER,
            "COURT OF COMMON PLEAS, LYCOMING COUNTY, PENNSYLVANIA (quoted)\n" + caption + ORDER,
            "COURT OF COMMON PLEAS, LYCOMING COUNTY, PARKSIDE\n" + caption + ORDER,
            "Claimant   : IN THE COURT OF COMMON PLEAS OF\n"
            "           : CLINTON COUNTY, PA\n" + caption + ORDER,
            "Claimant   : IN THE COURT OF COMMON PLEAS OF\n"
            "           : LYCOMING COUNTY\n" + caption + ORDER,
            "Claimant   : Quoted: IN THE COURT OF COMMON PLEAS OF\n"
            "           : LYCOMING COUNTY, PA\n" + caption + ORDER,
            caption + "Claimant : IN THE COURT OF COMMON PLEAS\n"
            "           : LYCOMING COUNTY, PA\n" + ORDER,
        ):
            with self.subTest(document=document), self.assertRaisesRegex(InvalidDocumentError, "court heading"):
                lycoming.document_identifiers(document, FILED, JUDGE)

    def test_full_criminal_docket_and_short_signed_reference(self):
        original = (
            HEADER + "Commonwealth : No. CP-41-CR-0000429-2024\n"
            "             :     CP-41-CR-1596-2024\n"
            "OPINION AND ORDER\n" + ORDER.replace("By the Court", "Relief in case 429-2024.\nBy the Court")
        )
        self.assertEqual(lycoming.document_identifiers(original, FILED, JUDGE),
                         ("CP-41-CR-0000429-2024, CP-41-CR-1596-2024", FILED))
        with self.assertRaisesRegex(InvalidDocumentError, "outside its caption"):
            lycoming.document_identifiers(original.replace("case 429-2024", "case 429-2025"), FILED, JUDGE)
        with self.assertRaisesRegex(InvalidDocumentError, "another county"):
            lycoming.document_identifiers(original.replace("CP-41-CR-1596", "CP-42-CR-1596"), FILED, JUDGE)

    def test_criminal_division_binds_the_printed_serial_and_year(self):
        caption = (
            HEADER + "COMMONWEALTH OF PENNSYLVANIA  : No. 01373-2008\n"
            "                             : CRIMINAL DIVISION\n"
            "                             : No. CP-41-CR-0001373-2008\n"
            "                             : No. 516-2009\n"
            "OPINION\n"
        )
        signed = ORDER.replace("By the Court", "Granted under docket no. 516-2009.\nBy the Court")
        self.assertEqual(
            lycoming.document_identifiers(caption + signed, FILED, JUDGE),
            ("CP-41-CR-0001373-2008, CR-516-2009", FILED),
        )
        with self.assertRaisesRegex(InvalidDocumentError, "outside its caption"):
            lycoming.document_identifiers(
                caption + signed.replace("516-2009", "517-2009"), FILED, JUDGE,
            )

    def test_legacy_criminal_serial_requires_an_explicit_criminal_caption(self):
        caption = HEADER + "COMMONWEALTH OF PENNSYLVANIA : No. 01373-2008\n"
        for alternative in (
            caption + "                     : CIVIL ACTION\n",
            caption.replace("COMMONWEALTH OF PENNSYLVANIA", "Private Plaintiff")
            + "                     : CRIMINAL DIVISION\n",
            caption + "                     : CRIMINAL DIVISION (citation)\n",
        ):
            with self.subTest(alternative=alternative), self.assertRaisesRegex(
                InvalidDocumentError, "bounded docket identity"
            ):
                lycoming.document_identifiers(alternative + "OPINION\n" + ORDER, FILED, JUDGE)

        with self.assertRaisesRegex(InvalidDocumentError, "invalid criminal docket serial"):
            lycoming.document_identifiers(
                caption.replace("01373", "00000") + " : CRIMINAL DIVISION\nOPINION\n" + ORDER,
                FILED, JUDGE,
            )

    def test_criminal_docket_family_preserves_lycoming_county_serial_and_year(self):
        pattern = lycoming.Site.publisher_docket_family("CR-1373-2008").replace("[[:space:]", "[\\s")
        for spelling in ("CP-41-CR-0001373-2008", "CR-01373-2008"):
            with self.subTest(spelling=spelling):
                self.assertRegex(spelling, pattern)
        for spelling in (
            "CP-40-CR-0001373-2008", "1373-2008", "CR-1373-2009",
            "CR-13739-2008", "CV-1373-2008",
        ):
            with self.subTest(spelling=spelling):
                self.assertNotRegex(spelling, pattern)

    def test_labeled_civil_docket_can_follow_a_colon(self):
        original = HEADER + "Parties    : DOCKET NO.: 2023-01345\nOPINION\n" + ORDER
        self.assertEqual(lycoming.document_identifiers(original, FILED, JUDGE),
                         ("2023-01345", FILED))

    def test_estate_caption_accepts_county_bearing_orphans_court_docket(self):
        self.assertEqual(lycoming.document_identifiers(ESTATE, FILED, JUDGE),
                         ("OC-41-24-0128", FILED))
        other_docket = ESTATE.replace("By the Court", "Granted under docket no. OC-41-24-0129.\nBy the Court")
        with self.assertRaisesRegex(InvalidDocumentError, "outside its caption"):
            lycoming.document_identifiers(other_docket, FILED, JUDGE)

    def test_orphans_court_docket_still_requires_public_estate_identity(self):
        for altered in (
            ESTATE.replace("OC-41", "OC-42"),
            ESTATE.replace("24-0128", "24-0000"),
            ESTATE.replace("ESTATE OF", "GUARDIANSHIP OF"),
            ESTATE.replace("ORPHAN’S COURT DIVISION", "CIVIL ACTION"),
            ESTATE.replace("OPINION AND ORDER", "NO. 2024-01912\nOPINION AND ORDER"),
            ESTATE + "A minor beneficiary is protected by the order.\n",
            ESTATE + "The exhibits remain under seal.\n",
        ):
            with self.subTest(altered=altered), self.assertRaises(InvalidDocumentError):
                lycoming.document_identifiers(altered, FILED, JUDGE)

    def test_orphans_court_docket_family_preserves_court_year_and_serial(self):
        pattern = lycoming.Site.publisher_docket_family("OC-41-24-0128").replace("[[:space:]", "[\\s")
        self.assertRegex("OC 41-24-128", pattern)
        for number in ("OC-42-24-128", "OC-41-25-128", "OC-41-24-1280", "CR-41-24-128"):
            self.assertNotRegex(number, pattern)

    def test_terminal_accordingly_disposition_requires_the_publisher_date(self):
        dated_order = ORDER.replace("AND NOW, this", "Accordingly, this")
        original = HEADER + "NO. CR-377-2025\nOPINION\n\f" + dated_order
        self.assertEqual(lycoming.document_identifiers(original, FILED, JUDGE),
                         ("CR-377-2025", FILED))
        with self.assertRaisesRegex(InvalidDocumentError, "written order date"):
            lycoming.document_identifiers(original, FILED + timedelta(days=1), JUDGE)

    def test_signature_date_recognizes_the_courts_inline_date_layouts(self):
        original = HEADER + "No. CP-41-CR-0000429-2024\nOPINION\nFindings.\n\f"
        for value in ("6/26/26", "06/26/2026", "June 26, 2026"):
            signed = f"DATE: {value}     By the Court,\nHon. Ryan M. Tira, Judge\n"
            with self.subTest(value=value):
                self.assertEqual(lycoming.document_identifiers(original + signed, FILED, JUDGE),
                                 ("CP-41-CR-0000429-2024", FILED))

    def test_date_field_matches_the_issuer_within_the_printed_signature_block(self):
        original = HEADER + "No. CP-41-CR-0000429-2024\nOPINION\nFindings.\nBY THE COURT,\n"
        for signed in (
            f"\n\nDATE: June 26, 2026              {JUDGE}, Judge\n",
            f"\n\n___________________\n{JUDGE}, Judge\nDate: June 26, 2026\n",
            f"\n\n{JUDGE}, Judge\n\n\nDate: 06/26/2026________\n",
        ):
            with self.subTest(signed=signed):
                self.assertEqual(
                    lycoming.document_identifiers(original + signed, FILED, JUDGE),
                    ("CP-41-CR-0000429-2024", FILED),
                )

    def test_date_field_in_other_material_cannot_date_a_blank_order(self):
        original = HEADER + "NO. CR-377-2025\nOPINION\nAND NOW, this ____ day of June, 2026.\n"
        for signed in (
            "BY THE COURT,\nDATE: June 26, 2026     Ryan M. Sample, Judge\n",
            f"BY THE COURT,\n{JUDGE}, Judge\ncc: Clerk\nDate: June 26, 2026\n",
            f"BY THE COURT,\n{JUDGE}, Judge\nDate: ______\n",
            f"BY THE COURT,\n{JUDGE}, Judge\n" + "\n" * 12 + "Date: June 26, 2026\n",
            f"DATE: June 26, 2026\nBY THE COURT,\n{JUDGE}, Judge\n",
            f"BY THE COURT,\nDATE: June 26, 2026 {JUDGE}, Judge\n",
        ):
            with self.subTest(signed=signed), self.assertRaisesRegex(
                InvalidDocumentError, "written order date"
            ):
                lycoming.document_identifiers(original + signed, FILED, JUDGE)

    def test_adjacent_date_must_agree_with_the_operative_order_and_publisher(self):
        original = HEADER + "NO. CR-377-2025\nOPINION\n"
        signed = f"BY THE COURT,\n{JUDGE}, Judge\nDate: June 27, 2026\n"
        with self.assertRaisesRegex(InvalidDocumentError, "written order date"):
            lycoming.document_identifiers(original + signed, FILED, JUDGE)
        original += "AND NOW, this 26th day of June 2026.\n"
        with self.assertRaisesRegex(InvalidDocumentError, "written order date"):
            lycoming.document_identifiers(original + signed, FILED + timedelta(days=1), JUDGE)

    def test_signature_date_requires_agreement_with_other_signed_dates(self):
        original = HEADER + "NO. CR-377-2025\nOPINION\n"
        dated = ORDER.replace("By the Court", "DATE: 6/27/26     By the Court")
        with self.assertRaisesRegex(InvalidDocumentError, "written order date"):
            lycoming.document_identifiers(original + dated, FILED, JUDGE)
        with self.assertRaisesRegex(InvalidDocumentError, "invalid signed date"):
            lycoming.document_identifiers(original + dated.replace("6/27/26", "6/31/26"), FILED, JUDGE)

    def test_signature_date_keeps_the_signer_and_docket_checks(self):
        original = HEADER + "NO. CR-377-2025\nOPINION\n"
        signed = "DATE: June 26, 2026     By the Court,\nHon. Ryan M. Tira, Judge\n"
        with self.assertRaisesRegex(InvalidDocumentError, "register judge"):
            lycoming.document_identifiers(original + signed.replace("Tira", "Gardner"), FILED, JUDGE)
        with self.assertRaisesRegex(InvalidDocumentError, "outside its caption"):
            lycoming.document_identifiers(original + "Relief denied under docket no. CR-999-2025.\n"
                                           + signed, FILED, JUDGE)

    def test_disposition_dockets_must_be_supported_by_the_caption(self):
        original = (
            HEADER + "No. CR-377-2025\n       : CR-378-2025\nOPINION\n"
            "An earlier motion under docket no. CR-101-2024 was denied.\n"
            + ORDER.replace("By the Court", "Relief is denied with respect to\n"
                            "docket nos. CR-377-2025, and CR-378-2025.\nBy the Court")
        )
        self.assertEqual(lycoming.document_identifiers(original, FILED, JUDGE),
                         ("CR-377-2025, CR-378-2025", FILED))
        for phrase in ("with respect to docket nos. CR-377-2025, and CR-562-2025",
                       "under docket\nno. CR-562-2025",
                       "under docket no.: CR-562-2025"):
            changed = original.replace("with respect to\ndocket nos. CR-377-2025, and CR-378-2025", phrase)
            with self.subTest(phrase=phrase), self.assertRaisesRegex(InvalidDocumentError, "outside its caption"):
                lycoming.document_identifiers(changed, FILED, JUDGE)

    def test_uncorroborated_provenance_is_held(self):
        original = HEADER + "NO. CR-377-2025\nOPINION\n" + ORDER
        for altered, day, judge in (
            (original.replace("LYCOMING", "CARBON"), FILED, JUDGE),
            (original.replace("2025", "25"), FILED, JUDGE),
            (original, FILED + timedelta(days=1), JUDGE),
            (original, FILED, "Ryan C. Gardner"),
            (original + "Sealed case", FILED, JUDGE),
            (original.replace("Hon. Ryan M. Tira, Judge", "cc: Ryan M. Tira, Judge"), FILED, JUDGE),
        ):
            with self.subTest(altered=altered, day=day, judge=judge), self.assertRaises(InvalidDocumentError):
                lycoming.document_identifiers(altered, day, judge)


class LycomingRegisterTests(IsolatedAsyncioTestCase):
    async def test_pages_follow_exact_publisher_links_without_using_post_date_as_filed(self):
        today = date.today()
        earlier = today - timedelta(days=16)
        next_url = lycoming.Site.catalogue + "?page=2"
        first = f'<section>{listing(today,"first.pdf")}<a class="next" href="{next_url}">Next</a></section>'
        second = f'<section>{listing(earlier,"second.pdf")}</section>'

        def response(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nDisallow: /admin")
            return httpx.Response(200, text=second if str(request.url)==next_url else first)

        site = lycoming.Site(transport=httpx.MockTransport(response))
        site.request_delay = 0
        self.addAsyncCleanup(site.close_session)
        await site.parse()
        self.assertEqual({entry["case_dates"] for entry in site}, {today, earlier})
        self.assertTrue(all(entry["precedential_statuses"]=="Unpublished" for entry in site))
        self.assertEqual(site.url, lycoming.Site.catalogue)

    async def test_protected_rows_are_reported_and_external_urls_cannot_enter(self):
        now = date.today()
        site = lycoming.Site()
        self.addAsyncCleanup(site.close_session)
        page = html.fromstring(listing(now, "custody.pdf", category="Custody:"))
        self.assertEqual(site.parse_register_page(page)[0][2], None)
        self.assertEqual(site.publisher_original_hold_count, 1)
        for url in ("https://example.org", lycoming.Site.origin+":9999"):
            page = html.fromstring(listing(now, "wrong.pdf").replace(lycoming.Site.origin, url))
            with self.assertRaisesRegex(ValueError, "decision identity"):
                site.parse_register_page(page)


class FilingReceiptTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.site = lycoming.Site()
        self.addAsyncCleanup(self.site.close_session)
        self.url = self.site.origin + "/uploads/opinions/archive.pdf"
        self.row = dict(
            name="Case v. Party", judge=JUDGE, listed=FILED.isoformat(),
            posted=FILED.isoformat(), category="Civil:", docket="CV-26-00123",
            filed=(FILED + timedelta(days=1)).isoformat(), pdf_sha256="a" * 64,
        )
        self.page = listing(FILED, "archive.pdf")

    def install(self, **changes):
        from unittest.mock import patch
        packet = {self.url: dict(self.row, **changes)}
        with patch.object(lycoming, "read_catalogue_correction_packet", return_value=packet):
            self.site.reviewed = self.site.filing_receipts()

    def test_reviewed_date_is_exact_in_both_directions(self):
        for offset in (-13, 1, 5):
            filed = FILED + timedelta(days=offset)
            self.install(filed=filed.isoformat())
            posted, link, item = self.site.parse_register_page(html.fromstring(self.page))[0]
            self.assertEqual((posted, link, item["date"]), (FILED, self.url, filed))
            self.assertEqual(self.site.publisher_checkpoint_sha256(link), "a" * 64)
            self.assertTrue(self.site.publisher_checkpoint_matches(link, "CV-26-00123", filed))
            self.assertFalse(self.site.publisher_checkpoint_matches(link, "CV-26-00124", filed))
            self.assertFalse(self.site.publisher_checkpoint_matches(link, "CV-26-00123", FILED))
            self.assertIsNone(self.site.publisher_checkpoint_sha256(link + ".pdf"))

    def test_changed_identity_clears_an_earlier_match(self):
        for field, value in (
            ("name", "Different"), ("category", "Criminal:"), ("judge", "Other"),
            ("listed", "2026-06-25"), ("posted", "2026-06-27"),
        ):
            self.install()
            self.site.parse_register_page(html.fromstring(self.page))
            self.install(**{field: value})
            row = self.site.parse_register_page(html.fromstring(self.page))[0][2]
            self.assertEqual((row["date"], row["docket"]), (FILED, ""))
            self.assertFalse(self.site.publisher_checkpoint_matches(
                self.url, self.row["docket"], date.fromisoformat(self.row["filed"])
            ))

    async def test_no_new_intake_or_restricted_row(self):
        self.install()
        self.site.parse_register_page(html.fromstring(self.page))
        with self.assertRaises(InvalidDocumentError):
            await self.site.download_content(self.url)
        restricted = html.fromstring(self.page.replace("Civil:", "Custody:"))
        self.assertIsNone(self.site.parse_register_page(restricted)[0][2])
        self.assertEqual(self.site.publisher_original_hold_count, 1)

    def test_reject_invalid_receipt(self):
        for invalid in ({"pdf_sha256": "x" * 64}, {"docket": ""}, {"category": "Custody:"},
                        {"filed": "2999-02-01"}, {"posted": "2026-06-01"}):
            with self.assertRaises(InvalidDocumentError):
                self.install(**invalid)
