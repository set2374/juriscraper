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
    def test_stamped_scans_bind_county_ordinal_and_case_before_recovering_heading(self):
        row = listing(docket="26-000173-CB")
        stamp = "FILED by Oakland County Circuit Court 2026-000173-CB\n"
        text = stamp + TITLE.replace("IN THE CIRCUIT COURT FOR THE COUNTY OF OAKLAND",
                                     "SIXTH JUDICIAL CIRCUIT COURT") + SIGNATURE
        expected = Identity("micirct6", "26-000173-CB", FILED)
        damaged = text.replace("STATE OF MICHIGAN", "STATE OF MICIDGAN")
        for source in (
            damaged,
            text.replace("OPINION AND ORDER", "0 PIN ION AND ORDER"),
            text.replace("STATE OF", "STAIB OF").replace(
                "OPINION AND ORDER", "AMENDED OPINION AND ORDER CORRECTING NOVEMBER 10, 2026 ORDER"
            ),
        ):
            with self.subTest(source=source):
                self.assertEqual(identify_original(row, source), expected)
        for rejected in (
            damaged.replace(stamp, ""),
            damaged.replace("Oakland", "Wayne"),
            damaged.replace("SIXTH", "SEVENTH"),
            damaged.replace("SIXTH JUDICIAL CIRCUIT COURT", "SIXTH CIRCUIT COURT IN A PRIOR CASE"),
            damaged.replace("2026-000173", "2026-000174"),
            damaged.replace("Case No.", "See also"),
            damaged.replace("MICIDGAN", "MINNESOTA"),
            damaged.replace("11/20/26", "11/21/26"),
            damaged.replace("OPINION AND ORDER", "0 PIN ION AND ORDER REQUESTED"),
            damaged.replace("OPINION AND ORDER", "PROPOSED\nAMENDED OPINION AND ORDER"),
            damaged.replace("OPINION AND ORDER", "DRAFT AMENDED OPINION AND ORDER"),
        ):
            with self.subTest(rejected=rejected), self.assertRaises(InvalidDocumentError):
                identify_original(row, rejected)
        with self.assertRaises(InvalidDocumentError):
            identify_original(listing(), damaged)

    def test_punctuated_circuit_court_caption_preserves_the_exact_county(self):
        for separator in (".", ", ", ": "):
            with self.subTest(separator=separator):
                text = TITLE.replace("COURT FOR", f"COURT{separator}FOR") + RECITAL
                self.assertEqual(identify_original(listing(), text),
                                 Identity("micirct6", "26-000173-CB", FILED))
                with self.assertRaisesRegex(InvalidDocumentError, "court"):
                    identify_original(listing(), text.replace("OAKLAND", "WAYNE"))

    def test_consent_judgment_requires_verified_issuance(self):
        consent = TITLE.replace(
            "OPINION AND ORDER",
            "HON. SAMPLE JUDGE\nSAMPLE CORPORATION    CONSENT JUDGMENT FOR INJUNCTIVE RELIEF",
        )
        identity = Identity("micirct6", "26-000173-CB", FILED)
        self.assertEqual(identify_original(listing(), consent + "\n" + SIGNATURE), identity)
        self.assertEqual(identify_original(listing(), consent + "\nFILED 11/20/2026"), identity)
        for footer in (
            RECITAL,
            SIGNATURE.replace("/s/ Sample Judge", "Sample Judge"),
            SIGNATURE.replace("Sample Judge", "Different Judge"),
            SIGNATURE.replace("11/20/26", "11/10/26"),
            SIGNATURE.replace("Dated:", "We stipulate and consent.\nDated:"),
        ):
            with self.subTest(footer=footer), self.assertRaisesRegex(InvalidDocumentError, "date"):
                identify_original(listing(), consent + "\n" + footer)

    def test_draft_consent_judgment_is_held_even_with_a_date(self):
        consent = TITLE.replace(
            "OPINION AND ORDER",
            "SAMPLE CORPORATION    PROPOSED CONSENT JUDGMENT\nCONSENT JUDGMENT",
        )
        with self.assertRaisesRegex(InvalidDocumentError, "heading"):
            identify_original(listing(), consent + "\nFILED 11/20/2026")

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

    def test_publisher_venue_headings_preserve_the_issuing_court(self):
        original = "IN THE CIRCUIT COURT FOR THE COUNTY OF OAKLAND"
        for heading in (
            "IN THE CIRCUIT         COURT FOR THE COUNTY OF OAKLAND",
            "IN THE CIRCUIT FOR THE         COUNTY OF OAKLAND",
            "IN THE BUSINESS COURT FOR THE COUNTY OF OAKLAND",
            "IN THE 6 th CIRCUIT COURT FOR THE COUNTY OF OAKLAND",
        ):
            with self.subTest(heading=heading):
                text = TITLE.replace("STATE OF MICHIGAN", "STATEOFMICHIGAN")
                text = text.replace(original, heading)
                self.assertEqual(
                    identify_original(listing(), text + SIGNATURE),
                    Identity("micirct6", "26-000173-CB", FILED),
                )
                with self.assertRaisesRegex(InvalidDocumentError, "court"):
                    identify_original(
                        listing(), text.replace("OAKLAND", "WAYNE") + SIGNATURE,
                    )

    def test_letter_spaced_state_line_still_requires_an_unambiguous_circuit(self):
        text = TITLE.replace("STATE OF MICHIGAN", "S TA TE OF M I C H I GAN")
        self.assertEqual(
            identify_original(listing(), text + SIGNATURE),
            Identity("micirct6", "26-000173-CB", FILED),
        )
        for malformed in (
            text.replace("OAKLAND", "WAYNE"),
            text.replace("M I C H I GAN", "M I N N E S O T A"),
            text.replace("S TA TE", "APPEAL FROM THE S TA TE"),
            text.replace("OF OAKLAND", "OF OAKLAND\nIN THE 3rd CIRCUIT COURT"),
            text.replace("S TA TE OF M I C H I GAN\n", "Preface\n" * 12)
            + "\nS TA TE OF M I C H I GAN",
        ):
            with self.subTest(malformed=malformed):
                with self.assertRaisesRegex(InvalidDocumentError, "court"):
                    identify_original(listing(), malformed + SIGNATURE)

    def test_business_court_reference_requires_a_venue_heading(self):
        original = "IN THE CIRCUIT COURT FOR THE COUNTY OF OAKLAND"
        for title in (
            TITLE.replace(original, "Appeal from the Business Court for the County of Oakland"),
            TITLE.replace("STATE OF MICHIGAN", "STATE OF OHIO"),
            TITLE.replace(original, original + "\nIN THE 3 rd CIRCUIT COURT"),
        ):
            with self.subTest(title=title):
                with self.assertRaisesRegex(InvalidDocumentError, "court"):
                    identify_original(listing(), title + SIGNATURE)

    def test_recital_for_a_different_circuit_requires_review(self):
        recital = "At a session of the 44th Circuit Court, on November 20, 2026."
        with self.assertRaisesRegex(InvalidDocumentError, "court"):
            identify_original(listing(), TITLE + recital)

    def test_known_signed_dates_are_retained_before_catalogue_publication(self):
        self.assertEqual(identify_original(listing(), TITLE + "\f" + SIGNATURE).filed, FILED)
        for text, filed in (
            (TITLE + "\f/s/ Sample Judge\n11/19/26", date(2026, 11, 19)),
            (TITLE + "\fDated: November 15 , 2026\nChief Circuit Court Judge", date(2026, 11, 15)),
            (TITLE + "At a session of said Court, held in the County of Oakland, on November 13, 2026.", date(2026, 11, 13)),
        ):
            with self.subTest(text=text):
                self.assertEqual(identify_original(listing(), text).filed, filed)

    def test_archive_footer_binds_the_capitalized_cover_judge(self):
        title = TITLE.replace("OPINION AND ORDER", "Hon. Avery Q. Sample\nOPINION AND ORDER")
        for footer in (
            "Dated: November 1 9, 2026\nat Pontiac, Michigan.      —•\n'\nHonorable Avery Q. Sample\n",
            "Date: November 19, 2026\n____________________\nAvery Q. Sample (P12345)\nCircuit Judge\n",
        ):
            with self.subTest(footer=footer):
                self.assertEqual(
                    identify_original(listing(), title + "\f" + footer).filed,
                    date(2026, 11, 19),
                )
                wrong_signer = footer.replace("Avery Q. Sample", "Jamie P. Example")
                with self.assertRaisesRegex(InvalidDocumentError, "date"):
                    identify_original(listing(), title + "\f" + wrong_signer)
        unrelated = "Dated: November 1 9, 2026\nAn unrelated filing.\nHonorable Avery Q. Sample\n"
        with self.assertRaisesRegex(InvalidDocumentError, "date"):
            identify_original(listing(), title + "\f" + unrelated)

    def test_split_clerk_label_binds_to_the_existing_circuit(self):
        stamp = "Fl LED 11/19/2026\n  Avery Q. Sample\n  6th Circuit Court\n\n"
        self.assertEqual(identify_original(listing(), stamp + TITLE).filed, date(2026, 11, 19))
        with self.assertRaisesRegex(InvalidDocumentError, "date"):
            identify_original(listing(), stamp.replace("6th Circuit Court", "8th District Court") + TITLE)

    def test_received_stamp_binds_the_exact_printed_day_with_or_without_apostrophe(self):
        for label in ("REC'D & FILED", "RECD& FILED"):
            stamp = (
                f"                 {label}\n"
                "                 NOV 1 9 2026\n"
                "                 HON. AVERY Q. SAMPLE\n"
                "                 6TH CIRCUIT COURT\n"
            )
            with self.subTest(label=label):
                self.assertEqual(identify_original(listing(), stamp + TITLE).filed, date(2026, 11, 19))

    def test_unrelated_future_old_and_ambiguous_dates_remain_held(self):
        for text in (
            TITLE + "The defendant moved on November 19, 2026.",
            TITLE + "\f/s/ Sample Judge\n11/21/26",
            TITLE + "\f/s/ Sample Judge\n11/12/26",
            TITLE + "At a session of said Court, on November 17, 2026.\f/s/ Sample Judge\n11/18/26",
        ):
            with self.subTest(text=text), self.assertRaisesRegex(InvalidDocumentError, "date"):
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

    def test_consolidation_column_binds_unlabelled_caption_numbers(self):
        column = 72
        lead = "Other Plaintiff".ljust(column) + "26-000173-CB,\n"
        marker = " " * column + "Consolidated with\n"
        linked = "Other Defendant".ljust(column) + "26-000821-CB\n"
        heading = "OPINION AND ORDER"
        layout = lead + marker + "Defendants.\n\n" + linked
        text = TITLE.replace(heading, layout + heading) + RECITAL
        self.assertEqual(identify_original(listing(), text).docket, "26-000173-CB, 26-000821-CB")
        for invalid in (
            layout.replace("Consolidated with", "Related to"),
            layout.replace(linked, " " + linked),
            layout + " " * column + "26-000825-CB\n",
        ):
            with self.subTest(layout=invalid):
                text = TITLE.replace(heading, invalid + heading) + RECITAL
                self.assertEqual(identify_original(listing(), text).docket, "26-000173-CB")
        self.assertEqual(
            identify_original(listing(), TITLE + RECITAL + layout).docket,
            "26-000173-CB",
        )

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
        earlier_recital = recital.replace("31", "30")
        self.assertEqual(identify_original(row, title + earlier_recital).filed, date(2026, 8, 30))
        for changed in (recital.replace("31", "23"), "Plaintiff testified\nOn the 31 ' 1 clay of August 2026"):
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
        earlier_signature = signature.replace("20,", "19,")
        self.assertEqual(identify_original(row, verdict + "\f" + earlier_signature).filed, date(2026, 11, 19))
        for changed in (signature.replace("20,", "12,"), signature.replace("Berrien", "Wayne"),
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

    def test_split_electronic_stamp_accepts_date_without_a_time(self):
        title = TITLE.replace("OAKLAND", "MACOMB")
        row = listing("c16-2026-000173-cb.pdf", circuit=16)
        stamp = (
            "FILED by Macomb County Circuit Court               2026-000173-CB\n"
            "                                              EXAMPLE V SAMPLE\n"
            "      11/20/2026\n"
        )
        self.assertEqual(identify_original(row, stamp + title).filed, FILED)
        for unbound in (stamp.replace("Macomb", "Oakland"), stamp.replace("11/20", "11/21")):
            with self.subTest(stamp=unbound), self.assertRaises(InvalidDocumentError):
                identify_original(row, unbound + title)

    def test_received_filing_stamp_binds_date_to_the_verified_circuit(self):
        title = TITLE.replace("OAKLAND", "KENT")
        row = listing("c17-2026-000173-cb.pdf", circuit=17)
        stamp = (
            "                                         RED'D & FILED\n"
            "Party in caption,\n"
            "         Defendant,                      NOV 2 0 2026\n"
            "                                         HON. ALEX SAMPLE\n"
            "                                         17TH CIRCUIT COURT\n"
        )
        self.assertEqual(identify_original(row, title + stamp).filed, FILED)
        for unbound in (stamp.replace("17TH", "16TH"), stamp.replace("NOV 2 0", "NOV 2 1"),
                        stamp.replace("RED'D & FILED", "LODGED BY COUNSEL")):
            with self.subTest(stamp=unbound), self.assertRaises(InvalidDocumentError):
                identify_original(row, title + unbound)

    def test_dated_closing_block_requires_the_same_named_cover_judge(self):
        title = TITLE + "Hon. Alex R. Sample\n"
        closing = "\fIT IS ORDERED.\nDated: November 20, 2026\nat Pontiac, Michigan.     onorable Alex R. Sample"
        self.assertEqual(identify_original(listing(), title + closing).filed, FILED)
        with self.assertRaisesRegex(InvalidDocumentError, "date"):
            identify_original(listing(), title + closing.replace("Alex R. Sample", "Taylor A. Other"))

    def test_session_date_keeps_court_context_with_layout_punctuation(self):
        templates = (
            "At a session of said Court on this 20 day of November       , 2026.\nPRESENT: HON. SAMPLE JUDGE",
            "At a session of said Court held on Founders Day (November 20), 2026.\nPRESENT: HON. SAMPLE JUDGE",
            "Ata session of said Court held on\n11/20/2026\nPRESENT: HON. SAMPLE JUDGE",
        )
        for recital in templates:
            with self.subTest(recital=recital):
                self.assertEqual(identify_original(listing(), TITLE + recital).filed, FILED)
        with self.assertRaisesRegex(InvalidDocumentError, "date"):
            identify_original(listing(), TITLE + "A party testified on Founders Day (November 20), 2026.")

    def test_additional_clerk_stamp_preserves_the_known_decision_date(self):
        title = TITLE.replace("OAKLAND", "MACOMB")
        row = listing("c16-2026-000173-cb.pdf", circuit=16)
        stamp = "FILED by Macomb County Circuit Court        2026-000173-CB\n     11/20/2026\n"
        older = RECITAL.replace("Oakland", "Macomb").replace("20th", "19th")
        self.assertEqual(identify_original(row, stamp + title + older).filed, date(2026, 11, 19))

    def test_archive_name_variants_corroborate_an_independently_printed_docket(self):
        for filename in (
            "c06.26-000173-cb.pdf",
            "c06,-2026-000173-cb.pdf",
            "c062026-000173-cb.pdf",
            "06-2026-000173-cb.pdf",
            "opinion-c06-2026-000173-cb.pdf",
            "corrected-opinion-c06-2026-000173-cb.pdf",
        ):
            with self.subTest(filename=filename):
                self.assertEqual(
                    identify_original(listing(filename), TITLE + RECITAL),
                    Identity("micirct6", "26-000173-CB", FILED),
                )
                with self.assertRaises(InvalidDocumentError):
                    identify_original(listing(filename), TITLE.replace("000173", "000217") + RECITAL)

    def test_archive_name_does_not_guess_a_circuit_or_accept_a_draft_prefix(self):
        for filename in (
            "2026-000173-cb.pdf",
            "06-26-000173-cb.pdf",
            "draft-opinion-c06-2026-000173-cb.pdf",
            "c06.2026-unverified-filename.pdf",
        ):
            with self.subTest(filename=filename):
                self.assertEqual(filename_identity(filename), (None, None))

    def test_archive_circuit_alone_cannot_override_the_issuing_court(self):
        row = listing("corrected-opinion-c17-2026-000173-cb.pdf", circuit=17)
        with self.assertRaisesRegex(InvalidDocumentError, "court"):
            identify_original(row,TITLE + RECITAL)

    def test_clerk_stamp_conflict_blocks_an_otherwise_complete_original(self):
        stamp = "FILED by Oakland County Circuit Court    2026-000174-CB\n11/20/2026\n"
        for original in (stamp + TITLE, stamp + TITLE + SIGNATURE,
                         stamp.replace("000174-CB", "000173-CZ") + TITLE + RECITAL):
            with self.subTest(original=original), self.assertRaisesRegex(InvalidDocumentError, "stamp"):
                identify_original(listing(), original)
        # A document quoted inside an opinion is not the cover stamp.
        self.assertEqual(identify_original(listing(), TITLE + RECITAL + "\f" + stamp).filed, FILED)

    def test_clerk_filing_column_is_independent_of_caption_fragment(self):
        row = listing("c16-2026-173-cb.pdf", circuit=16)
        title = TITLE.replace("OAKLAND", "MACOMB")
        stamp = "FILED by Macomb County Circuit Court          2026-000173-CB\n"
        day = "   11/20/2026                               EXAMPLE, INC.\n"
        for value in (day, day.replace("2026 ", "2026 1:15:03 PM ")):
            self.assertEqual(identify_original(row, stamp + value + title).filed, FILED)
        for prefix in (
            stamp.replace("000173", "000174") + day, stamp.replace("Macomb", "Oakland") + day,
            stamp.replace("2026-000173-CB", "") + day, stamp + day.replace("11/20", "11/21"),
            stamp + "11/20/2026 Example was filed later\n", stamp + day.replace("INC.", "11/21/2026"),
            stamp + day.replace("EXAMPLE, INC.", "hearing was held"),
        ):
            with self.subTest(prefix=prefix), self.assertRaises(InvalidDocumentError):
                identify_original(row, prefix + title)

    def test_judicial_timestamp_confirms_the_signer_on_the_last_page(self):
        footer = (
            "IT IS SO ORDERED.\n   Date: ----\n"
            '   ""signed by ALICE SMITH 11/19/2026 04:42:26 SBdAWlco\n'
            "------    Hon. Alice B. Smith, Circuit Court Judge\n\n5\n"
        )
        self.assertEqual(identify_original(listing(), TITLE + footer).filed, date(2026, 11, 19))
        for bad in (
            footer.replace("ALICE", "BOB"), footer.replace("SMITH", "JONES"),
            footer.replace("11/19", "11/12"), footer.replace("04:42:26", "29:99:99"),
            footer.replace("ORDERED", "REQUESTED"), footer.replace("Circuit Court Judge", "Attorney"),
            footer + "\fAppendix", footer.replace("signed by", "submitted by"),
        ):
            with self.subTest(bad=bad), self.assertRaises(InvalidDocumentError):
                identify_original(listing(), TITLE + bad)

    def test_wayne_scanned_caption_requires_the_full_filename_serial(self):
        row = listing("c03-2026-000173-cb(nov20,2026).pdf", circuit=3)
        template = TITLE.replace("OAKLAND", "WAYNE") + SIGNATURE
        for label in (
            "Case No. 26—OO0173—CB", "Case No: 26-OOO173-CB",
            "Case No. 26—000173-CB", "Case No. 26-O00173—CB",
            "professional limited liability company                   Case No: 26-OOO173-CB",
            "AM                  Case No. 26—OO0173—CB",
            "Plaintiffs,                Case No. 26—000173—CB",
        ):
            with self.subTest(label=label):
                text = template.replace("Case No. 26-000173-CB", label)
                expected = Identity("micirct3", "26-000173-CB", FILED)
                self.assertEqual(identify_original(row, text), expected)
                self.assertEqual(identify_original(dict(row, docket="26-000173-CB"), text), expected)

    def test_wayne_scans_do_not_repair_conflicting_or_incomplete_identity(self):
        row = listing("c03-2026-000173-cb(nov20,2026).pdf", circuit=3)
        label = "Case No. 26—OOO173—CB"
        text = TITLE.replace("OAKLAND", "WAYNE").replace("Case No. 26-000173-CB", label) + SIGNATURE
        for bad_row in (
            dict(row, publisher_path=None, docket="26-000173-CB"),
            dict(row, docket="26-000174-CB"), dict(row, docket="26-OOO173-CB"),
            dict(row, circuit=6), dict(row, catalogue_date=date(2026, 12, 12)),
            dict(row, publisher_path="c03-2026-173-cb.pdf"),
            dict(row, docket="1926-000173-CB"), dict(row, docket="26-173-CB"),
            dict(row, docket="26-000173-CB-A"),
            dict(row, publisher_path="c03-2026-000173-cb-A.pdf"),
        ):
            with self.subTest(row=bad_row), self.assertRaises(InvalidDocumentError):
                identify_original(bad_row, text)
        for changed in (
            text.replace("OOO173", "OOO137"), text.replace("OOO173", "OO173"),
            text.replace("OOO173", "001O73"), text.replace("OOO173", "OOI173"),
            text.replace("26—", "25—"), text.replace("—CB", "—CK"),
            text.replace("—CB", "—CB-A"), text.replace("Case No.", "Related"),
            text.replace("WAYNE", "OAKLAND"), text.replace("OPINION", "DRAFT OPINION"),
            text.replace(label, "Related " + label),
            text.replace(label, "See also                " + label),
            text.replace(label, "Other docket 26-000124-CB\n" + label),
            text.replace(label, "Consolidated with\n" + label),
            text.replace(label, label + "\nCase No. 26—OOO174—CB"),
            text.replace(label, label + "\nCase No. 26-000174-CB"),
            text.replace(label, "") + label,
        ):
            with self.subTest(source=changed), self.assertRaises(InvalidDocumentError):
                identify_original(row, changed)
        with self.assertRaises(InvalidDocumentError):
            identify_original(listing(), text.replace("WAYNE", "OAKLAND"))
