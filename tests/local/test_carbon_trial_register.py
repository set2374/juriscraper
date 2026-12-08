from datetime import date
from hashlib import sha256
from unittest.mock import patch
from unittest import IsolatedAsyncioTestCase, TestCase

import httpx
from lxml import html

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.importer import build_module_list
from juriscraper.opinions.united_states.state import __all__ as scheduled_state_sources
from juriscraper.opinions.united_states.state import pactcomplcarbon as carbon

LISTED = date(2026, 12, 4)
JUDGE = "Roger N. Nanovic"
HEADER = "IN THE COURT OF COMMON PLEAS OF CARBON COUNTY, PENNSYLVANIA\n"


class CarbonDocumentIdentityTests(TestCase):
    def test_native_state_inventory_discovers_the_source(self):
        self.assertIn("pactcomplcarbon", scheduled_state_sources)
        self.assertEqual(build_module_list(carbon.__name__), [carbon.__name__])

    def test_caption_dockets_and_signed_date_come_from_original(self):
        original = HEADER + "No. 25-CV-0010\nNo. 25-CV-0011\nMEMORANDUM OPINION\nNanovic, P. J. - December 3, 2026\nNo. 99-1234 is cited.\n"
        actual = carbon.document_identifiers(original, LISTED, JUDGE)
        self.assertEqual(actual, ("25-CV-0010, 25-CV-0011", date(2026, 12, 3)))
        self.assertEqual(carbon.document_identifiers(
            original.replace(HEADER, HEADER + "Filed December 4, 2026\n"), LISTED, JUDGE
        )[1], LISTED)

    def test_signed_opinion_after_a_multipage_syllabus(self):
        caption = HEADER + "vs. : NO. 603 CR 2019\n"
        summary = caption + "Criminal Law - Investigatory Stop\n"
        summary += ("\f" + "Summary text.\n" * 350) * 2
        signed = caption + "MEMORANDUM OPINION\nNanovic, P.J. , December 4, 2026\n"
        for extra_pages in range(3):
            with self.subTest(page=4 + extra_pages):
                prefaced = summary + ("\f" + "Summary continues.\n" * 285) * extra_pages
                self.assertEqual(carbon.document_identifiers(prefaced + "\f" + signed, LISTED, JUDGE),
                                 ("603-CR-2019", LISTED))
        beyond_limit = summary + ("\f" + "Summary continues.\n" * 285) * 3
        with self.assertRaisesRegex(InvalidDocumentError, "caption boundary is indeterminate"):
            carbon.document_identifiers(beyond_limit + "\f" + signed, LISTED, JUDGE)

        for page in (
            signed.replace("603", "604"),
            signed.replace("MEMORANDUM OPINION", "sealed original\nMEMORANDUM OPINION"),
            signed.replace("December 4", "December 6"),
        ):
            with self.subTest(page=page), self.assertRaises(InvalidDocumentError):
                carbon.document_identifiers(summary + "\f" + page, LISTED, JUDGE)

    def test_prefaced_opinion_holds_competing_signed_pages(self):
        caption = HEADER + "No. 603 CR 2019\n"
        summary = caption + "Summary text.\n" * 700
        opinion = caption + "MEMORANDUM OPINION\nNanovic, P.J. , December 4, 2026\n"
        with self.assertRaisesRegex(InvalidDocumentError, "caption boundary is indeterminate"):
            carbon.document_identifiers(summary + "\f" + opinion + "\f" + opinion, LISTED, JUDGE)

    def test_syllabus_citations_do_not_supply_caption_dockets(self):
        caption = HEADER + "No. 12-1455\n"
        summary = caption + "CIVIL LAW – Foreclosure\nPa.R.C.P.No. 1148 – Counterclaims\n"
        signed = caption + "MEMORANDUM OPINION\nNanovic, P.J. – December 4, 2026\n"
        self.assertEqual(carbon.document_identifiers(summary + "\f" + signed, LISTED, JUDGE),
                         ("12-1455", LISTED))
        with self.assertRaisesRegex(InvalidDocumentError, "caption dockets disagree"):
            carbon.document_identifiers(summary + "\f" + signed.replace("1455", "1456"), LISTED, JUDGE)
        no_caption = summary.replace("No. 12-1455\n", "")
        with self.assertRaisesRegex(InvalidDocumentError, "no bounded docket identity"):
            carbon.document_identifiers(no_caption + "\f" + signed, LISTED, JUDGE)

    def test_decision_and_order_with_spacing_in_printed_judge_name(self):
        original = HEADER + "No. 14-2705\nDECISION AND ORDER OF COURT\nSerfas s, J. - December 4, 2026\n"
        self.assertEqual(carbon.document_identifiers(original, LISTED, "Steven R. Serfass"),
                         ("14-2705", LISTED))
        with self.assertRaises(InvalidDocumentError):
            carbon.document_identifiers(original.replace("Serfas s", "Serfas x"), LISTED, "Steven R. Serfass")

    def test_syllabus_docket_can_print_the_type_before_the_serial(self):
        summary = HEADER + "No. CR 104-2009\nCRIMINAL LAW - Trial standards\n"
        signed = HEADER + "No. 104 CR 2009\nMEMORANDUM OPINION\nNanovic, P.J. - December 4, 2026\n"
        self.assertEqual(carbon.document_identifiers(summary + "\f" + signed, LISTED, JUDGE),
                         ("104-CR-2009", LISTED))
        with self.assertRaisesRegex(InvalidDocumentError, "caption dockets disagree"):
            carbon.document_identifiers(summary + "\f" + signed.replace("2009", "2008"), LISTED, JUDGE)

    def test_plural_docket_field_keeps_each_caption_continuation(self):
        original = (
            HEADER + "Commonwealth v.           : Nos. CR-774-2011\n"
            "                          :      CR-833-2011\n"
            "Defendant                 :      CR-724-2013\n"
            "MEMORANDUM OPINION\nNanovic, P. J. - December 4, 2026\n"
            "An earlier disposition was entered in No. CR-999-2017.\n"
        )
        self.assertEqual(carbon.document_identifiers(original, LISTED, JUDGE),
                         ("CR-774-2011, CR-833-2011, CR-724-2013", LISTED))

    def test_unreadable_continuation_holds_the_entire_document(self):
        for tail in ("", ": CR-?33-2011\n", ": 25-0 ?12\n", ": CR-833-2011\n: CR-?24-2013\n"):
            with self.subTest(tail=tail), self.assertRaises(InvalidDocumentError):
                original = HEADER + "Nos. CR-774-2011\n" + tail + "OPINION\nNanovic, J. - December 4, 2026\n"
                carbon.document_identifiers(original, LISTED, JUDGE)

    def test_caption_party_labels_do_not_hide_a_second_number(self):
        self.assertEqual(carbon.caption_dockets("No. 16-0472 (M4)\nNo. 16-0473 (Ledgestone}"),
                         "16-0472, 16-0473")
        with self.assertRaises(InvalidDocumentError):
            carbon.caption_dockets("No. 16-0472 (see 16-0473)")

    def test_rejects_wrong_or_truncated_identifiers(self):
        base = HEADER + "No. {}\nOPINION\nNanovic, P. J. - {}\n"
        for docket, signed, judge in (
            ("25-0 ?55", "December 4, 2026", JUDGE),
            ("25-0010, 25-0011", "December 4, 2026", JUDGE),
            ("25-0010", "December 6, 2026", JUDGE),
            ("25-0010", "December 4, 2026", "Steven R. Serfass"),
        ):
            with self.subTest(docket=docket, signed=signed, judge=judge):
                with self.assertRaises(InvalidDocumentError):
                    carbon.document_identifiers(base.format(docket, signed), LISTED, judge)


class CarbonRegisterTests(IsolatedAsyncioTestCase):
    async def test_archive_links_are_unique_and_appellate_links_are_excluded(self):
        site = carbon.Site()
        self.addAsyncCleanup(site.close_session)
        site.html = html.fromstring("""
            <select>
              <option value="Opinions/jnanovic/one.pdf" title="Case One-12-4-2026">Case One</option>
              <option value="Opinions/jnanovic/one.pdf" title="Case One-12-4-2026">Case One</option>
              <option value="Opinions/appellate/appeal.pdf" title="Appeal-12-4-2026">Appeal</option>
              <option value="Opinions/jmatika/ambiguous.pdf" title="Case Two-12-3-2026">Case Two</option>
              <option value="Opinions/jmatika/ambiguous.pdf" title="Case Three-12-3-2026">Case Three</option>
              <option value="Opinions/jserfass/undated.pdf" title="No date">No date</option>
              <option value="Opinions/jserfass/escape%2Fp.pdf" title="Invalid URL-12-4-2026">Invalid URL</option>
            </select>""")
        await site._process_html()
        self.assertEqual(site.publisher_original_hold_count, 3)
        self.assertEqual(len(site.cases), 1)
        self.assertEqual(site.cases[0]["url"], f"{carbon.ORIGIN}/Opinions/jnanovic/one.pdf")
        self.assertEqual(site.cases[0]["date"], LISTED)
        self.assertEqual(site.cases[0]["docket"], "")

    async def test_native_parse_preserves_typed_register_dates(self):
        def register(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(404, text="Not found")
            return httpx.Response(200, text='<select><option value="Opinions/jnanovic/one.pdf" title="Case v. Party-12-4-2026">Case v. Party</option></select>')

        site = carbon.Site(transport=httpx.MockTransport(register))
        site.request_delay = 0
        self.addAsyncCleanup(site.close_session)
        await site.parse()
        [entry] = list(site)
        self.assertEqual(entry["case_dates"], LISTED)
        self.assertEqual(entry["docket_numbers"], "")
        self.assertEqual(entry["precedential_statuses"], "Unpublished")

    async def test_archive_date_delimiters_and_docket_annotations(self):
        def register(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(404, text="Not found")
            return httpx.Response(200, text="""<select>
                <option value="Opinions/jnanovic/plain.pdf" title="A–B v. C–12–4–2026">Plain</option>
                <option value="Opinions/jnanovic/annotated.pdf" title="Case v. Party-12-4-2026 (Case No. SA-42-2026)">Annotated</option>
                <option value="Opinions/jnanovic/month.pdf" title="Case v. Party–12-2026">Month only</option>
                <option value="Opinions/jnanovic/amended.pdf" title="Case v. Party–12-4-2026 AMENDED">Amended</option>
                <option value="Opinions/jnanovic/amended.pdf" title="Case v. Party–12-4-2026 Amended">Amended, repeated</option>
                <option value="Opinions/jnanovic/unknown.pdf" title="Case v. Party–12-4-2026 AMENDED DRAFT">Draft</option>
                <option value="Opinions/jnanovic/conflicting-editions.pdf" title="Case v. Party–12-4-2026">Original</option>
                <option value="Opinions/jnanovic/conflicting-editions.pdf" title="Case v. Party–12-4-2026 AMENDED">Amended</option>
            </select>""")

        site = carbon.Site(transport=httpx.MockTransport(register))
        site.request_delay = 0
        self.addAsyncCleanup(site.close_session)
        await site.parse()
        rows = {row["download_urls"].rsplit("/", 1)[1]: row for row in site}
        self.assertEqual(rows.keys(), {"plain.pdf", "annotated.pdf", "amended.pdf"})
        plain, annotated = rows["plain.pdf"], rows["annotated.pdf"]
        amended = rows["amended.pdf"]
        self.assertEqual(site.publisher_original_hold_count, 3)
        self.assertEqual(amended["case_dates"], LISTED)
        self.assertEqual(amended["case_names"], "Case v. Party")
        self.assertEqual(amended["docket_numbers"], "")
        self.assertEqual(plain["case_dates"], LISTED)
        self.assertEqual(plain["case_names"], "A–B v. C")
        self.assertEqual(plain["docket_numbers"], "")
        self.assertEqual(annotated["case_dates"], LISTED)
        self.assertEqual(annotated["case_names"], "Case v. Party")
        self.assertEqual(annotated["docket_numbers"], "SA-42-2026")
        original = HEADER + "No . SA-42 - 2026\nOPINION\nNanovic, J. - December 4, 2026\n"
        self.assertEqual(site.identify_publisher_document(annotated, original),
                         ("SA-42-2026", LISTED))
        with self.assertRaisesRegex(InvalidDocumentError, "original docket disagree"):
            site.identify_publisher_document(annotated, original.replace("42", "48"))

    async def test_reviewed_filing_date_reconciles_an_incomplete_catalogue_label(self):
        url = carbon.ORIGIN + "/Opinions/jmatika/verified.pdf"
        label = "Example v. Party-12-2026"
        original = b"%PDF-1.7\nverified public court original"
        correction = {
            "label": label, "caption": "Example v. Party", "docket": "26-0123",
            "date": LISTED.isoformat(), "pdf_sha256": sha256(original).hexdigest(),
        }
        current = {"label": label, "body": original}

        def publisher(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(404, text="Not found")
            if str(request.url) == url:
                return httpx.Response(200, headers={"content-type": "application/pdf"}, content=current["body"])
            return httpx.Response(200, text=f"""<select>
                <option value="Opinions/jmatika/verified.pdf" title="{current['label']}">Public record</option>
                <option value="Opinions/jmatika/regular.pdf" title="Regular v. Party-12-4-2026">Other</option>
                </select>""")

        site = carbon.Site(transport=httpx.MockTransport(publisher))
        site.request_delay = 0
        self.addAsyncCleanup(site.close_session)
        with patch.object(site, "read_catalogue_corrections", return_value={url: correction}):
            await site.parse()
            rows = {row["download_urls"]: row for row in site}
            item = rows[url]
            self.assertEqual(item["case_dates"], LISTED)
            self.assertEqual(item["docket_numbers"], "26-0123")
            self.assertEqual(site.publisher_checkpoint_sha256(url), correction["pdf_sha256"])
            self.assertEqual(await site.download_content(url), original)
            self.assertEqual(site.identify_publisher_document(item, HEADER), ("26-0123", LISTED))
            self.assertFalse(site.publisher_checkpoint_matches(url, "26-0124", LISTED))

            for body in (HEADER + "sealed original", "IN THE COURT OF ANOTHER COUNTY"):
                with self.subTest(body=body), self.assertRaises(InvalidDocumentError):
                    site.identify_publisher_document(item, body)
            current["body"] = b"%PDF-1.7\nchanged"
            with self.assertRaisesRegex(InvalidDocumentError, "has changed"):
                await site.download_content(url)

            current["label"] = "Different v. Party-12-4-2026"
            site.cases.clear()
            site.html = html.fromstring(publisher(httpx.Request("GET", carbon.CATALOGUE)).text)
            await site._process_html()
            self.assertNotIn(url, [row["url"] for row in site.cases])
            self.assertIsNone(site.publisher_checkpoint_sha256(url))

    async def test_http_refusal_never_triggers_a_document_or_redirect_request(self):
        requests = []

        def refuse(request):
            requests.append(str(request.url))
            if request.url.path == "/robots.txt":
                return httpx.Response(404, text="Not found")
            return httpx.Response(503, headers={"cf-mitigated": "challenge"}, text="refused")

        site = carbon.Site(transport=httpx.MockTransport(refuse))
        site.request_delay = 0
        self.addAsyncCleanup(site.close_session)
        with self.assertRaisesRegex(ValueError, "declined"):
            await site._download()
        self.assertEqual(requests, [carbon.ORIGIN + "/robots.txt", carbon.CATALOGUE])
