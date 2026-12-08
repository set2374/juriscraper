from datetime import date
from hashlib import sha256
from pathlib import Path
import json
from stat import S_IFREG
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.robotparser import RobotFileParser

from httpx import HTTPStatusError, MockTransport, Request, Response

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state.delsuperct import (
    ORIGIN,
    Site,
    original_matches,
    read_catalogue_corrections,
)


DOCKET = "N25C-12-316 MAA CCLD"
FILED = date(2026, 12, 4)
URL = ORIGIN + "/opinions/download.aspx?id=404420"
ORIGINAL = f"""SUPERIOR COURT
OF THE
STATE OF DELAWARE

December 4, 2026

C.A. No. {DOCKET}
Opinion and Order
"""


class OriginalIdentityTest(TestCase):
    def test_original_requires_issued_date_and_same_court_and_docket(self):
        self.assertTrue(original_matches(ORIGINAL, DOCKET, FILED))
        for body in (
            ORIGINAL.replace("STATE OF DELAWARE", "STATE OF GEORGIA"),
            ORIGINAL.replace("N25C-12-316", "N25C-12-3160"),
            ORIGINAL.replace("December 4, 2026", "Submitted: December 4, 2026"),
            "SEALED VERSION\n" + ORIGINAL,
        ):
            with self.subTest(body=body):
                self.assertFalse(original_matches(body, DOCKET, FILED))

    def test_alternate_signed_superior_court_headings(self):
        for heading in (
            "IN AND FOR THE SUPERIOR COURT OF DELAWARE",
            "IN THE SUPERIOR COURT FOR THE STATE OF DELAWARE",
        ):
            with self.subTest(heading=heading):
                body = ORIGINAL.replace("SUPERIOR COURT\nOF THE\nSTATE OF DELAWARE", heading)
                self.assertTrue(original_matches(body, DOCKET, FILED))
                self.assertFalse(original_matches(body, "N25C-12-315", FILED))
                self.assertFalse(original_matches(body, DOCKET, date(2026, 12, 3)))

    def test_delaware_heading_still_requires_the_superior_court(self):
        for heading in (
            "IN THE COURT OF CHANCERY OF DELAWARE",
            "IN THE SUPERIOR COURT OF DELAWARE COUNTY, PENNSYLVANIA",
            "IN THE COURT OF CHANCERY OF DELAWARE\nAppeal from the Superior Court of Delaware",
        ):
            with self.subTest(heading=heading):
                body = ORIGINAL.replace("SUPERIOR COURT\nOF THE\nSTATE OF DELAWARE", heading)
                self.assertFalse(original_matches(body, DOCKET, FILED))

    def test_misspelled_heading_requires_dated_caption_and_judicial_closing(self):
        body = (
            "IN THE SUPERIOR COURT OF THE STATE OF DELWARE\n"
            f"                             )   C.A. No. {DOCKET}\n"
            "Date Submitted: December 1, 2026\n"
            "\n"
            "Date Decided: December 4, 2026\n"
            "\fIT IS SO ORDERED.\n\nJane E. Smith, Judge\n"
        )
        self.assertTrue(original_matches(body, DOCKET, FILED))
        self.assertFalse(original_matches(body, "N25C-12-317", FILED))
        for changed in (
            body.replace("SUPERIOR COURT", "COURT OF CHANCERY"),
            body.replace("Date Submitted: December 1, 2026", "Argued: December 1, 2026"),
            body.replace("Date Decided: December 4", "Date Decided: December 3"),
            body.replace("Jane E. Smith, Judge", "Jane E. Smith, Counsel"),
            body + "\fA draft appendix.",
            "SEALED VERSION\n" + body,
        ):
            with self.subTest(changed=changed):
                self.assertFalse(original_matches(changed, DOCKET, FILED))

    def test_reduced_superior_heading_requires_the_public_caption_legend(self):
        caption = (
            "IN THE SUPERIOR OF THE STATE OF DELAWARE\n"
            f"Plaintiff.                 )   C.A. No. {DOCKET}\n"
            "Defendant.                 )    REDACTED PUBLIC\n"
            "Corporation                )    VERSION\n"
            "Submitted: December 1, 2026\nDecided: December 4, 2026\n"
        )
        self.assertTrue(original_matches(caption, DOCKET, FILED))
        for changed in (caption.replace("REDACTED PUBLIC", "CONFIDENTIAL"),
                        caption.replace("VERSION", "COPY"),
                        caption.replace("DELAWARE", "GEORGIA")):
            self.assertFalse(original_matches(changed, DOCKET, FILED))
        self.assertFalse(original_matches(caption, "N25C-12-317", FILED))

    def test_continued_caption_uses_only_the_decision_metadata_at_its_end(self):
        group = "Example, Inc.\nPlaintiffs,   C.A. No. {}\nv.\nRespondent Corp.\nDefendant.\n"
        first = "IN THE SUPERIOR COURT OF THE STATE OF DELAWARE\n" + group.format(DOCKET)
        second = group.format("N25C-12-317 MAA") + "ii\n"
        last = (group.format("N25C-12-318 MAA") + "Submitted: December 1, 2026\n"
                "Decided: December 4, 2026\nMEMORANDUM OPINION AND ORDER\n"
                "The motion is denied.")
        self.assertTrue(original_matches("\f".join((first, second, last)), DOCKET, FILED))
        for altered_pages in ((first + "The case is dismissed.\n", second, last),
                              (first, second, last.replace("Decided: December 4", "Decided: December 3")),
                              (first, second, last.replace("MEMORANDUM OPINION AND ORDER", "EXHIBIT A")),
                              (first, second, second, second, last)):
            self.assertFalse(original_matches("\f".join(altered_pages), DOCKET, FILED))

    def test_ordinal_opening_date_in_an_order(self):
        opening = ORIGINAL.replace("December 4, 2026\n\n", "")
        for sentence in (
            "ORDER\n\nOn this 4th day of December, 2026, upon consideration of the motion",
            "This 4th day of December 2026, the Court enters the following Order:",
            "This 4th day of December, 2026, the Court entered the following ORDER:",
        ):
            with self.subTest(sentence=sentence):
                self.assertTrue(original_matches(opening + sentence, DOCKET, FILED))
                self.assertFalse(original_matches(opening + sentence, DOCKET, date(2026, 12, 3)))
                self.assertFalse(original_matches(opening + sentence, "N25C-12-315", FILED))

    def test_an_ordinal_date_in_background_does_not_prove_issuance(self):
        opening = ORIGINAL.replace("December 4, 2026\n\n", "Decided: December 3, 2026\n\n")
        for sentence in (
            "On this 4th day of December, 2026, upon consideration of the motion",
            "This 4th day of December 2026, the witness entered the courtroom:",
            "\fThis 4th day of December 2026, the Court enters the following Order:",
        ):
            with self.subTest(sentence=sentence):
                self.assertFalse(original_matches(opening + sentence, DOCKET, FILED))

    def test_issued_on_heading_distinguishes_the_redaction_date(self):
        body = ORIGINAL.replace("December 4, 2026", "Issued on December 4, 2026\nRedacted on December 7, 2026")
        self.assertTrue(original_matches(body, DOCKET, FILED))
        self.assertFalse(original_matches(body, DOCKET, date(2026, 12, 7)))
        self.assertFalse(original_matches(body.replace("Issued on", "The motion was issued on"), DOCKET, FILED))

    def test_date_between_order_and_signature_is_required_in_the_final_page(self):
        opening = ORIGINAL.replace("December 4, 2026\n\n", "")
        footer = "\fIT IS SO ORDERED.\n\nDecember 4, 2026.\n\n    /s/Jane Smith\n"
        self.assertTrue(original_matches(opening + footer, DOCKET, FILED))
        for changed in (footer.replace("December 4", "December 3"), footer.replace("/s/Jane Smith", "cc: Counsel"),
                        footer + "\fAn appendix with no signature."):
            self.assertFalse(original_matches(opening + changed, DOCKET, FILED))

    def test_request_order_date_requires_the_actual_signed_disposition(self):
        opening = ORIGINAL.replace("December 4, 2026\n\n", "").replace("Opinion and Order", "")
        body = (opening + "ORDER REGARDING AFFIDAVIT OF MERIT\n\n"
                "This 4th day of December, 2026, at the request of Defendant Example, the court rules.")
        footer = "\fIT IS SO ORDERED.\n\n    /s/ Jane Smith\n"
        self.assertTrue(original_matches(body + footer, DOCKET, FILED))
        self.assertFalse(original_matches(body, DOCKET, FILED))
        self.assertFalse(original_matches(body.replace("at the request of Defendant", "the witness testified for")
                                          + footer, DOCKET, FILED))

    def test_ordinal_recital_requires_the_actual_signed_disposition(self):
        body = ORIGINAL.replace(
            "December 4, 2026\n\n", "",
        ).replace("Opinion and Order", "This 4th day of December, 2026, it appears to the Court that:")
        signed = "\fIT IS SO ORDERED.\n\n/s/ Jane Smith\n"
        self.assertTrue(original_matches(body + signed, DOCKET, FILED))
        self.assertFalse(original_matches(body + signed, DOCKET, date(2026, 12, 3)))
        for changed in (
            body + signed.replace("IT IS SO ORDERED.", "Proposed order"),
            body + signed.replace("/s/ Jane Smith", "cc: Jane Smith"),
            body.replace("it appears to the Court that:", "the motion was received.") + signed,
            body.replace("This 4th day", "\fThis 4th day") + signed,
        ):
            with self.subTest(changed=changed):
                self.assertFalse(original_matches(changed, DOCKET, FILED))

    def test_literal_judgment_and_criminal_numbers(self):
        for docket in ("N24J-01079 SPL", "91009357DI", "1506014357A", "2002007001A/B"):
            with self.subTest(docket=docket):
                self.assertTrue(original_matches(ORIGINAL.replace(DOCKET, docket), docket, FILED))

    def test_involuntary_commitment_docket_must_match_in_full(self):
        docket = "25I-01234 CEB"
        body = ORIGINAL.replace(DOCKET, docket)
        self.assertTrue(original_matches(body, docket, FILED))
        self.assertFalse(original_matches(body, "25I-01235 CEB", FILED))
        self.assertFalse(original_matches(body.replace(docket, "25I-012340 CEB"), docket, FILED))
        self.assertFalse(original_matches("SEALED VERSION\n" + body, docket, FILED))
        self.assertEqual(
            Site.publisher_docket_family(docket),
            r"(^|[^[:alnum:]/])(25I\-01234)([^[:alnum:]/]|$)",
        )

    def test_criminal_suffixes_are_not_interchangeable(self):
        first = "2002007001A"
        combined = f"{first}/B"
        for listed, signed in ((first, combined), (combined, first), (first, "2002007001"),
                               ("1602015453AB", "1602015453A & B")):
            with self.subTest(listed=listed, signed=signed):
                self.assertFalse(original_matches(ORIGINAL.replace(DOCKET, signed), listed, FILED))
        self.assertEqual(Site.publisher_docket_family(first), r"(^|[^[:alnum:]/])(2002007001A)([^[:alnum:]/]|$)")

    def test_alternate_links_are_limited_to_the_exact_publisher_document(self):
        self.assertEqual(Site.publisher_original_aliases(URL), (
            URL,
            ORIGIN + "/Opinions/Download.aspx?id=404420",
            "http://courts.delaware.gov/Opinions/Download.aspx?id=404420",
        ))


class ScannedOriginalTest(IsolatedAsyncioTestCase):
    async def qualification(self, initial, fallback=None):
        site = Site()
        self.addAsyncCleanup(site.request["session"].aclose)
        doctor = AsyncMock()
        request = Request("POST", "http://cl-doctor:5050/extract/doc/text/")
        doctor.post.side_effect = [
            Response(200, json=packet, request=request) for packet in (initial, fallback)
        ]
        client = MagicMock()
        client.return_value.__aenter__.return_value = doctor
        item = {"docket_numbers": DOCKET, "case_dates": FILED}
        binding = patch("juriscraper.opinions.united_states.state.delsuperct.AsyncClient", client)
        with binding:
            await site.qualify_publisher_original(item, b"%PDF-1.7\n")
        return doctor

    async def test_scan_retries_blank_text_with_native_ocr(self):
        doctor = await self.qualification(
            {"content": " \f\f"}, {"content": ORIGINAL, "extracted_by_ocr": True}
        )
        self.assertEqual(doctor.post.await_count, 2)
        first, second = (call.kwargs for call in doctor.post.await_args_list)
        self.assertEqual(first["files"], second["files"])
        self.assertEqual(second["params"], {"ocr_available": True})

    async def test_substantive_text_uses_the_usual_identity_gate(self):
        doctor = await self.qualification({"content": ORIGINAL})
        self.assertEqual(doctor.post.await_count, 1)
        with self.assertRaises(InvalidDocumentError):
            await self.qualification({"content": "Different original"})

    async def test_ocr_must_validate_identity_and_confirm_ocr(self):
        for fallback in (
            {"content": ORIGINAL, "extracted_by_ocr": False},
            {"content": ORIGINAL.replace("December 4", "December 3"), "extracted_by_ocr": True},
            {"content": "SEALED VERSION\n" + ORIGINAL, "extracted_by_ocr": True},
        ):
            with self.subTest(fallback=fallback), self.assertRaises(InvalidDocumentError):
                await self.qualification({"content": "\f"}, fallback)


class PublisherAccessTest(IsolatedAsyncioTestCase):
    async def test_robots_restriction_is_checked_across_case_variants(self):
        visits = []

        def handle(request):
            visits.append(str(request.url))
            return Response(200, text="User-agent: *\nDisallow: /Opinions/Download.aspx?ID=404420\nDisallow: /Opinions/List.aspx\n")

        site = Site(transport=MockTransport(handle))
        self.addAsyncCleanup(site.request["session"].aclose)
        with patch("juriscraper.opinions.united_states.state.delsuperct.asyncio.sleep", new_callable=AsyncMock):
            with self.assertRaisesRegex(ValueError, "disallows the Superior register"):
                await site._download()
        with self.assertRaises(InvalidDocumentError):
            await site.download_content(URL)
        self.assertEqual(visits, [ORIGIN + "/robots.txt"])

    async def test_refusal_and_noindex_have_distinct_dispositions(self):
        def handle(request):
            return response

        site = Site(transport=MockTransport(handle))
        self.addAsyncCleanup(site.request["session"].aclose)
        site.rules = RobotFileParser()
        site.rules.parse(["User-agent: *", "Allow: /"])
        with patch("juriscraper.opinions.united_states.state.delsuperct.asyncio.sleep", new_callable=AsyncMock):
            response = Response(200, content=b"%PDF-1.7\n", headers={"X-Robots-Tag": "noindex"})
            with self.assertRaisesRegex(InvalidDocumentError, "restricts indexing"):
                await site.download_content(URL)
            response = Response(403)
            with self.assertRaises(HTTPStatusError):
                await site.download_content(URL)
            response = Response(200, content=b"<html>Challenge</html>",
                                headers={"content-type": "text/html"})
            with self.assertRaisesRegex(ValueError, "publisher refusal"):
                await site.download_content(URL)


class CatalogueCorrectionTest(IsolatedAsyncioTestCase):
    async def correction_site(self, body=b"%PDF-1.7\noriginal", restricted=False):
        site = Site(transport=MockTransport(lambda request: Response(200, content=body)))
        self.addAsyncCleanup(site.request["session"].aclose)
        site.rules = RobotFileParser()
        rule = "Disallow: /opinions/download.aspx" if restricted else "Allow: /"
        site.rules.parse(["User-agent: *", rule])
        site.catalogue_corrections = {URL: {
            "caption": "Public caption",
            "listed": {"docket": DOCKET, "date": "2026-12-03"},
            "decision": {"docket": DOCKET, "date": "2026-12-04"},
            "pdf_sha256": sha256(b"%PDF-1.7\noriginal").hexdigest(),
        }}
        case = {"name": "Public caption", "docket": DOCKET, "date": "12/03/2026", "url": URL}
        return site, case

    async def test_correction_checks_publisher_bytes_before_admission(self):
        site, case = await self.correction_site()
        corrected = await site.qualify_catalogue_case(case)
        self.assertEqual(corrected["date"], "2026-12-04")
        self.assertEqual(corrected["docket"], DOCKET)
        self.assertEqual(case["date"], "12/03/2026")

    async def test_unchanged_catalogue_fields_and_public_permission_are_required(self):
        site, case = await self.correction_site(b"%PDF-1.7\nchanged")
        with self.assertRaisesRegex(InvalidDocumentError, "PDF has changed"):
            await site.qualify_catalogue_case(case)
        with self.assertRaisesRegex(InvalidDocumentError, "no longer matches"):
            await site.qualify_catalogue_case({**case, "name": "Different caption"})
        site, case = await self.correction_site(restricted=True)
        with self.assertRaisesRegex(InvalidDocumentError, "Publisher restricts"):
            await site.qualify_catalogue_case(case)

    async def test_correction_file_rejects_bad_metadata_and_writable_packets(self):
        site, _ = await self.correction_site()
        packet = {"schema_version": 1, "corrections": site.catalogue_corrections}
        with TemporaryDirectory() as directory:
            path = Path(directory) / "corrections.json"
            path.write_text(json.dumps(packet))
            details = SimpleNamespace(st_uid=0, st_mode=S_IFREG | 0o444, st_size=path.stat().st_size)
            with (patch.dict("os.environ", {"LITIGUS_NATIVE_DE_SUPERIOR_CATALOGUE_CORRECTIONS": str(path)}),
                  patch("juriscraper.opinions.united_states.state.delsuperct.os.fstat", return_value=details)):
                self.assertEqual(read_catalogue_corrections(), site.catalogue_corrections)
                details.st_mode |= 0o020
                with self.assertRaises(InvalidDocumentError):
                    read_catalogue_corrections()
                details.st_mode &= ~0o020
                packet["corrections"][URL]["decision"]["date"] = "2026-12-42"
                path.write_text(json.dumps(packet))
                with self.assertRaises(InvalidDocumentError):
                    read_catalogue_corrections()

    async def test_reviewed_extra_digit_is_valid_only_on_the_exact_listed_side(self):
        site, case = await self.correction_site()
        correction = site.catalogue_corrections[URL]
        listed = "20010012555"
        decision = "2010012555"
        correction["listed"]["docket"] = listed
        correction["decision"]["docket"] = decision
        case["docket"] = listed
        packet = {"schema_version": 1, "corrections": site.catalogue_corrections}
        with TemporaryDirectory() as directory:
            path = Path(directory) / "corrections.json"
            path.write_text(json.dumps(packet))
            details = SimpleNamespace(st_uid=0, st_mode=S_IFREG | 0o444, st_size=path.stat().st_size)
            with (patch.dict("os.environ", {"LITIGUS_NATIVE_DE_SUPERIOR_CATALOGUE_CORRECTIONS": str(path)}),
                  patch("juriscraper.opinions.united_states.state.delsuperct.os.fstat", return_value=details)):
                self.assertEqual(read_catalogue_corrections(), site.catalogue_corrections)
                self.assertEqual((await site.qualify_catalogue_case(case))["docket"], decision)
                with self.assertRaisesRegex(InvalidDocumentError, "no longer matches"):
                    await site.qualify_catalogue_case({**case, "docket": "20010012556"})
                for malformed, corrected in (("20010012556", decision), (decision, listed)):
                    correction["listed"]["docket"] = malformed
                    correction["decision"]["docket"] = corrected
                    path.write_text(json.dumps(packet))
                    with self.assertRaisesRegex(InvalidDocumentError, "corrections"):
                        read_catalogue_corrections()
