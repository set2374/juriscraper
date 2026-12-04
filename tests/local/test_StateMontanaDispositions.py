from unittest import TestCase

from juriscraper.opinions.united_states.state.mont import Site


class TestMontanaDispositions(TestCase):
    def test_final_orders_are_checkpointed_with_original_metadata(self):
        decisions = [
            "Order - IT IS HEREBY ORDERED that this case is dismissed with prejudice.",
            "Order - IT IS HEREBY ORDERED: 1. This case is dismissed with prejudice.",
            "Order - IT IS THEREFORE ORDERED that this appeal is DISMISSED.",
            "Order - IT IS THEREFORE ORDERED that Gateway’s Petition for Rehearing is DENIED.",
            "Order -IT IS HEREBY ORDERED that the Petition for Rehearing is DENIED; "
            "the motion to stay is denied.",
            "Order - Deny-Petition for Rehearing",
            "Order - Grant - Petition for Rehearing.",
            "Order - IT IS ORDERED that the petition is denied. "
            "This matter is CLOSED on this Order's date.",
            "Order - Final Disposition: The appeal is dismissed.",
        ]
        controls = [
            "Order - IT IS HEREBY ORDERED that the motion to dismiss is DENIED.",
            "Order - IT IS ORDERED that the appeal is dismissed, in part.",
            "Order - IT IS ORDERED that this case is dismissed as to one respondent.",
            "Order - IT IS ORDERED that the petition for rehearing is granted in part.",
            "Order - IT IS ORDERED that the appellant's time to file "
            "a petition for rehearing is extended.",
            "Order - IT IS ORDERED that this matter shall be closed if the fee is unpaid.",
            "Order - IT IS ORDERED that a response to the motion is required.",
        ]
        site = Site()
        site.html = [
            {
                "caseNumber": f"DA 26-{number:04}",
                "cTrackId": str(number),
                "documentDescription": description,
                "fileDate": "2026-12-02 12:00:00.0",
                "title": "Example v. Example",
            }
            for number, description in enumerate(
                [*decisions, *controls, "Opinion Published - Example"], start=1
            )
        ]
        site._process_html()
        expected = {
            site.download_base + str(index)
            for index in range(1, len(decisions) + 1)
        }
        self.assertEqual(site.published_original_checkpoint_urls, expected)
        self.assertEqual(len(site.cases), len(decisions) + 1)
        for order in site.cases[:-1]:
            self.assertEqual(order["status"], "Unpublished")
            self.assertEqual(order["date"], "2026-12-02 12:00:00.0")
        self.assertEqual(site.cases[-1]["status"], "Published")
