from unittest import TestCase

from juriscraper.opinions.united_states.state import ind, indctapp, indtc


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
