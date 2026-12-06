import unittest
from datetime import date

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state.michigan_business_identity import (
    Identity,
    MissingMichiganPublisherDate,
    filename_identity,
    identify_original,
)

FILED = date(2026, 11, 20)
TITLE = """STATE OF MICHIGAN
IN THE CIRCUIT COURT FOR THE COUNTY OF OAKLAND
BUSINESS COURT
EXAMPLE COMPANY v SAMPLE CORPORATION
Case No. 26-000173-CB
OPINION AND ORDER
"""
RECITAL = """At a session of said Court, held in the County of Oakland,
State of Michigan, on this 20th day of November, 2026.
PRESENT: HON. SAMPLE JUDGE
"""
SIGNATURE = """IT IS SO ORDERED.
Dated: 11/20/26                    /s/ Sample Judge
CIRCUIT COURT JUDGE
"""

def listing(path="c06-2026-000173-cb(november20,2026).pdf", *, docket=None, circuit=6, filed=FILED):
    return {
        "publisher_path": f"/4aabbc/siteassets/business-court-opinions/{path}",
        "circuit": circuit,
        "docket": docket,
        "catalogue_date": filed,
    }


class MichiganBusinessIdentityTests(unittest.TestCase):
    def test_recovers_an_omitted_catalogue_docket_from_title_page(self):
        self.assertEqual(
            identify_original(listing(), TITLE + RECITAL),
            Identity("micirct6", "26-000173-CB", FILED),
        )

    def test_filename_variants_supply_only_a_corroborating_hint(self):
        for prefix in ("c6-", "c06_", "co6-", "c-06-"):
            with self.subTest(prefix=prefix):
                row = listing(prefix + "2026-173-cb.pdf", circuit=None)
                self.assertEqual(filename_identity(row["publisher_path"])[0], 6)
                self.assertEqual(identify_original(row, TITLE + RECITAL).court_id, "micirct6")

    def test_filename_cannot_bind_a_foreign_court(self):
        wrong = TITLE.replace("OAKLAND", "WAYNE") + RECITAL
        with self.assertRaisesRegex(InvalidDocumentError, "court"):
            identify_original(listing(), wrong)

    def test_numeric_court_identity_works_without_a_county_label(self):
        text = TITLE.replace(
            "IN THE CIRCUIT COURT FOR THE COUNTY OF OAKLAND",
            "IN THE SIXTH JUDICIAL CIRCUIT COURT",
        )
        self.assertEqual(identify_original(listing(), text + RECITAL).court_id, "micirct6")

    def test_recital_for_a_different_circuit_requires_review(self):
        recital = "At a session of the 44th Circuit Court, on November 20, 2026."
        with self.assertRaisesRegex(InvalidDocumentError, "court"):
            identify_original(listing(), TITLE + recital)

    def test_signed_date_has_to_match_and_an_unrelated_date_does_not_count(self):
        self.assertEqual(identify_original(listing(), TITLE + "\f" + SIGNATURE).filed, FILED)
        text = TITLE + "The defendant moved on November 20, 2026.\f/s/ Sample Judge\n11/19/26"
        with self.assertRaisesRegex(InvalidDocumentError, "date"):
            identify_original(listing(), text)

    def test_file_date_has_to_be_attributable(self):
        good = "FILED November 20, 2026\n" + TITLE
        self.assertEqual(identify_original(listing(), good).filed, FILED)
        with self.assertRaisesRegex(InvalidDocumentError, "date"):
            identify_original(listing(), TITLE + "filed on November 20, 2026 its motion for ...")

    def test_docket_in_a_body_reference_is_not_a_source_binding(self):
        text = TITLE.replace("Case No. 26-000173-CB", "Case No. 26-000167-CB")
        with self.assertRaisesRegex(InvalidDocumentError, "numbers"):
            identify_original(listing(), text + RECITAL + "\fThe other case is 26-000173-CB.")

    def test_filename_and_catalogue_docket_conflict_is_held(self):
        with self.assertRaisesRegex(InvalidDocumentError, "filename disagree"):
            identify_original(listing(docket="26-000167-CB"), TITLE + RECITAL)

    def test_consolidated_dockets_preserve_both_exact_printed_ids(self):
        text = TITLE.replace("OPINION AND ORDER", "CONSOLIDATED WITH:\nCase No. 26-000821-CB\nOPINION AND ORDER")
        resolved = identify_original(listing(), text + RECITAL)
        self.assertEqual(resolved.docket, "26-000173-CB, 26-000821-CB")

    def test_explicit_other_county_case_is_not_added(self):
        text = TITLE.replace("OPINION AND ORDER", "CONSOLIDATED WITH:\nWayne County No. 26-000821-CB\nOPINION AND ORDER")
        self.assertEqual(identify_original(listing(), text + RECITAL).docket, "26-000173-CB")

    def test_proposed_order_is_rejected(self):
        with self.assertRaisesRegex(InvalidDocumentError, "decision heading"):
            identify_original(listing(), TITLE.replace("OPINION AND ORDER", "PROPOSED ORDER") + RECITAL)

    def test_split_clerk_filing_stamp_corroborates_the_exact_calendar_day(self):
        text = "FILED by Oakland County Circuit Court    2026-000173-CB\n11/20/2026 4:17:22 PM\n" + TITLE
        self.assertEqual(identify_original(listing(), text).filed, FILED)

    def test_case_title_can_follow_a_side_column_in_a_circuit_caption(self):
        text = TITLE.replace("IN THE CIRCUIT COURT FOR THE COUNTY OF OAKLAND", "IN THE 6TH JUDICIAL CIRCUIT FOR OAKLAND COUNTY")
        text = text.replace("OPINION AND ORDER", "Defendant.                          OPINION & ORDER")
        self.assertEqual(identify_original(listing(), text + RECITAL).court_id, "micirct6")

    def test_local_case_prefix_is_preserved_from_the_original(self):
        text = TITLE.replace("OAKLAND", "ST. CLAIR").replace("Case No. 26-", "Case No. W-26-")
        row = listing("c31-2026-000173-cb.pdf", circuit=31)
        self.assertEqual(identify_original(row, text + "\f" + SIGNATURE).docket, "W-26-000173-CB")

    def test_numerical_docket_disagreement_remains_held(self):
        text = TITLE.replace("26-000173-CB", "26-000137-CB") + RECITAL
        with self.assertRaisesRegex(InvalidDocumentError, "numbers"):
            identify_original(listing(), text)

    def test_word_column_between_clerk_and_timestamp_preserves_filed_date(self):
        header = (
            "FILED by Oakland County Circuit Court      2026-000173-CB\n"
            "                         EXAMPLE COMPANY VS SAMPLE CORPORATION\n"
            "  11/20/2026 4:17:22 PM\n"
        )
        self.assertEqual(identify_original(listing(), header + TITLE).filed, FILED)

    def test_three_line_received_stamp_preserves_exact_date(self):
        title = TITLE.replace("OAKLAND", "KENT")
        text = "RECEIVED AND FILED KENT\nCOUNTY CIRCUIT COURT -\n11/20/2026\n" + title
        row = listing("c17-2026-000173-cb.pdf", circuit=17)
        self.assertEqual(identify_original(row, text).filed, FILED)

    def test_label_and_serial_spacing_in_pdf_text(self):
        text = TITLE.replace("Case No. 26-000173-CB", "Case N0: 26-000 173-CB")
        self.assertEqual(identify_original(listing(), text + RECITAL).docket, "26-000173-CB")

    def test_labelled_docket_typography_in_originals(self):
        for caption in (
            "Case No.1 26-000173-CB",
            "Case No.: 26—000173—CB",
            "Case No: 26 000173-CB",
        ):
            with self.subTest(caption=caption):
                text = TITLE.replace("Case No. 26-000173-CB", caption)
                self.assertEqual(identify_original(listing(), text + RECITAL).docket, "26-000173-CB")

    def test_docket_typography_does_not_admit_unbound_or_conflicting_numbers(self):
        for caption in (
            "Case No.12 26-000173-CB",
            "Reference: 26 000173-CB",
            "Case No.1 26-000175-CB",
            "Case No: 26 000173 CBB",
        ):
            with self.subTest(caption=caption), self.assertRaisesRegex(InvalidDocumentError, "numbers"):
                text = TITLE.replace("Case No. 26-000173-CB", caption)
                identify_original(listing(), text + RECITAL)

    def test_wayne_first_page_filing_stamp_can_bind_a_missing_date(self):
        row = listing("c03-2026-000173-cb.pdf", circuit=3)
        text = TITLE.replace("OAKLAND", "WAYNE")
        with self.assertRaises(MissingMichiganPublisherDate):
            identify_original(row, text)
        for stamp in (
            "WAYNE COUNTY CLERK — 11/20/2026 9:25AM Example Clerk\n\n"
            "26-000173-CB FILED INMY OFFICE Sample Clerk",
            "11/20/2026 9:25 AM Example Clerk\nWAYNE COUNTY CLERK\n"
            "26-000173-CB FILED IN MY OFFICE Sample Clerk",
        ):
            with self.subTest(stamp=stamp):
                self.assertEqual(
                    identify_original(row, text, first_page_ocr=stamp),
                    Identity("micirct3", "26-000173-CB", FILED),
                )

    def test_wayne_filing_stamp_requires_issuer_docket_and_matching_clerk_date(self):
        row = listing("c03-2026-000173-cb.pdf", circuit=3)
        text = TITLE.replace("OAKLAND", "WAYNE")
        stamp = "WAYNE COUNTY CLERK 11/20/2026 9:25 AM\n26-000173-CB FILED IN MY OFFICE"
        for invalid in (
            stamp.replace("11/20/", "11/19/"),
            stamp.replace("WAYNE", "OAKLAND"),
            stamp.replace("000173", "000171"),
            stamp.replace("9:25 AM", "19:25 AM"),
            "EXHIBIT TO DECISION\n" + stamp,
        ):
            with self.subTest(stamp=invalid), self.assertRaises(MissingMichiganPublisherDate):
                identify_original(row, text, first_page_ocr=invalid)
        with self.assertRaises(MissingMichiganPublisherDate):
            identify_original(listing(), TITLE, first_page_ocr=stamp)
        with self.assertRaisesRegex(InvalidDocumentError, "numbers"):
            identify_original(row, text.replace("000173", "000171"), first_page_ocr=stamp)

class PublishedLayoutTests(unittest.TestCase):
    def test_ottawa_letter_spacing_with_a_matched_circuit(self):
        row = listing("c20-2026-000173-cb.pdf", circuit=20)
        title = TITLE.replace("STATE OF MICHIGAN", "S T A TE OF M I C H I G A N").replace("OAKLAND", "OTTAWA")
        self.assertEqual(identify_original(row, "FILED 11/20/2026\n" + title).court_id, "micirct20")
        with self.assertRaises(InvalidDocumentError):
            identify_original(row, "FILED 11/20/2026\n" + title.replace("OTTAWA", "KENT"))

    def test_macomb_needs_both_the_clerk_stamp_and_issuing_caption(self):
        row = listing("c16-2026-000173-cb.pdf", circuit=16)
        title = TITLE.replace("MICHIGAN", "MICIDGAN").replace(
            "IN THE CIRCUIT COURT FOR THE COUNTY OF OAKLAND", "SIXTEENTH JUDICIAL CIRCUIT COURT"
        )
        filing = "FILED by Macomb County Circuit Court 11/20/2026\n"
        self.assertEqual(identify_original(row, filing + title).court_id, "micirct16")
        for stamp, caption in (
            ("", title),
            (filing, title.replace("SIXTEENTH", "SEVENTEENTH")),
            (filing, title.replace("Case No. 26-000173-CB", "Case No. 26-000175-CB")),
        ):
            with self.subTest(stamp=stamp, caption=caption), self.assertRaises(InvalidDocumentError):
                identify_original(row, stamp + caption)

    def test_kent_dated_adjoining_judge_block(self):
        row = listing("c17-2026-000173-cb.pdf", circuit=17)
        title = TITLE.replace("OAKLAND", "KENT")
        date_and_judge = "Dated: November 20, 2026\nat Grand Rapids, Michigan.       Honorable Example Judge\n"
        self.assertEqual(identify_original(row, title + "\f" + date_and_judge).filed, FILED)
        for tail in (
            date_and_judge.replace("20,", "19,"),
            date_and_judge.replace("Honorable Example Judge", ""),
            date_and_judge.replace("at Grand Rapids", "at Port Huron"),
            date_and_judge.replace("Dated:", "The motion was dated:"),
        ):
            with self.subTest(tail=tail), self.assertRaises(InvalidDocumentError):
                identify_original(row, title + "\f" + tail)

    def test_wrapped_kent_stamp_matches_issuing_county_and_date(self):
        row = listing("c17-2026-000173-cb.pdf", circuit=17)
        title = TITLE.replace("OAKLAND", "KENT")
        stamp = "RECEIVED AND\nFILED KENT\nCOUNTY\nCIRCUIT\nCOURT -\n11/20/2026\n12:00:00 AM\n"
        self.assertEqual(identify_original(row, stamp + title).filed, FILED)
        for stamp_error in (stamp.replace("KENT", "OTTAWA"), stamp.replace("11/20/", "11/19/")):
            with self.subTest(stamp=stamp_error), self.assertRaises(InvalidDocumentError):
                identify_original(row, stamp_error + title)
