from unittest import TestCase
from urllib.parse import parse_qs, urlsplit

from juriscraper.opinions.united_states.state import ind, indctapp, indctapp_u, indtc


def opinion(**designation):
    return {
        "style": "Example v. Example",
        "caseNumber": "25A-CT-01234",
        "date": "5/28/2026",
        "decision": "Opinion Issued",
        "opinionUrl": "api/Document/Opinion?Id=example",
        "opinion": {"perCuriam": True, "votes": []},
        **designation,
    }


class IndianaPrecedentialStatusTest(TestCase):
    def test_mixed_catalog_has_one_status_per_decision(self):
        for module in (ind, indctapp):
            with self.subTest(court=module.__name__):
                site = module.Site()
                site.html = [
                    opinion(isMemorandum=False),
                    opinion(isMemorandum=True),
                    opinion(),
                    opinion(isMemorandum="false"),
                ]
                site._process_html()
                self.assertEqual(
                    site._get_precedential_statuses(),
                    ["Published", "Unpublished", "Unknown", "Unknown"],
                )

    def test_tax_court_keeps_pdf_based_classification(self):
        site = indtc.Site()
        site.html = [opinion(isMemorandum=False), opinion(isMemorandum=True)]
        site._process_html()
        self.assertEqual(site._get_precedential_statuses(), ["Unknown", "Unknown"])


    def test_supplement_keeps_only_memoranda_and_preserves_published_feed(self):
        published = indctapp.Site()
        memorandum = indctapp_u.Site()
        self.assertEqual(parse_qs(urlsplit(published.url).query), {"courtId": ["9530"]})
        params = parse_qs(urlsplit(memorandum.url).query)
        self.assertEqual(params["showMemorandum"], ["true"])
        self.assertIs(memorandum.publisher_metadata_authoritative, True)
        self.assertIn("fromDate", params)
        self.assertIn("toDate", params)
        memorandum.html = [opinion(isMemorandum=True), opinion(isMemorandum=False)]
        memorandum._process_html()
        self.assertEqual(memorandum._get_precedential_statuses(), ["Unpublished"])

    def test_supplement_fails_closed_on_truncated_or_unclassified_results(self):
        for rows in ([opinion(isMemorandum=True)] * 250, [opinion()]):
            with self.subTest(rows=len(rows)):
                site = indctapp_u.Site()
                site.html = rows
                with self.assertRaises(ValueError):
                    site._process_html()
