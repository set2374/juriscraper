import unittest
from datetime import date

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state.michigan_business_identity import (
    Identity,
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

    def test_archive_filename_can_join_year_and_case_number(self):
        row = listing("c06-2026000173-cb-(november-20,2026).pdf")
        self.assertEqual(
            identify_original(row, TITLE + RECITAL),
            Identity("micirct6", "26-000173-CB", FILED),
        )
        with self.assertRaisesRegex(InvalidDocumentError, "numbers"):
            identify_original(row, TITLE.replace("000173", "000174") + RECITAL)
        with self.assertRaisesRegex(InvalidDocumentError, "numbers"):
            identify_original(listing("c06-26000173-cb.pdf"), TITLE + RECITAL)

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

    def test_printed_date_underline_in_a_signed_order(self):
        tail = "November 20, 2026_           __/s/ Sample Judge_____"
        self.assertEqual(identify_original(listing(), TITLE + "\f" + tail).filed, FILED)
        for unqualified in (
            tail.replace("20,", "19,"),
            tail.replace("/s/ Sample Judge", "for review"),
        ):
            with self.subTest(unqualified=unqualified), self.assertRaisesRegex(InvalidDocumentError, "date"):
                identify_original(listing(), TITLE + "\f" + unqualified)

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

    def test_wrapped_proposed_order_reference_is_not_a_draft_heading(self):
        text = TITLE + RECITAL + "Plaintiff objected to the\nproposed order. The Court considered the objection."
        self.assertEqual(identify_original(listing(), text).filed, FILED)
        for marked in ("Proposed Order Denying Motion\n" + text, text + "\nDRAFT ORDER\n"):
            with self.subTest(marked=marked), self.assertRaisesRegex(InvalidDocumentError, "decision heading"):
                identify_original(listing(), marked)

    def test_trial_court_session_ocr_preserves_an_exact_dated_court_identity(self):
        title = TITLE.replace("OAKLAND", "BERRIEN")
        row = listing("c02-2026-000173-cb.pdf", circuit=2, filed=date(2026, 8, 31))
        recital = (
            "   /\\ta sess ion of th e Berri en County Trial Court. he ld\n"
            "   On the 31 ' 1 clay of August 2026, in the City of\n"
            "   St. Joseph, Berrien County, Michigan\n"
        )
        self.assertEqual(identify_original(row, title + recital).filed, row["catalogue_date"])
        for changed in (recital.replace("31", "30"), "Plaintiff testified\nOn the 31 ' 1 clay of August 2026"):
            with self.subTest(changed=changed), self.assertRaisesRegex(InvalidDocumentError, "date"):
                identify_original(row, title + changed)
        with self.assertRaisesRegex(InvalidDocumentError, "court"):
            identify_original(row, title + recital.replace("Berri en", "Oakland"))

    def test_trial_court_verdict_heading_and_signed_date_are_independently_required(self):
        row = listing("c02-2026-000173-cb.pdf", circuit=2)
        verdict = TITLE.replace("OAKLAND", "BERRIEN").replace(
            "OPINION AND ORDER", "FINDINGS OF FACT, CONCLUSIONS OF LAW AND VERDICT\nAFTER NON-JURY TRIAL",
        )
        signature = (
            " November 20, 2026                       ___________________\n"
            " Date                                    Sample Judge (P12345)\n"
            "                                         Berrien County Business Court\n"
        )
        self.assertEqual(identify_original(row, verdict + "\f" + signature).filed, FILED)
        for changed in (signature.replace("20,", "19,"), signature.replace("Berrien", "Wayne"),
                        signature.replace("(P12345)", "")):
            with self.subTest(changed=changed), self.assertRaisesRegex(InvalidDocumentError, "date"):
                identify_original(row, verdict + "\f" + changed)
        with self.assertRaisesRegex(InvalidDocumentError, "decision heading"):
            identify_original(row, verdict.replace(" AND VERDICT", "") + "\f" + signature)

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
