from unittest import TestCase

from lxml.html import fromstring

from juriscraper.opinions.united_states.state.lactapp_4 import Site


CARD = """
<div class="opinion-result">
  <p><strong>2026-CA-0010</strong></p>
  <p><strong>Parties:</strong> FIRST PARTY
    <span aria-hidden="true">vs.</span><span class="sr-only"> versus </span>
    SECOND PARTY</p>
  <p><strong>{date_label}:</strong> 12/16/2026</p>
  {decree}
  <p><strong>Document:</strong>
    <a href="{url}">{document_label}
      <span class="sr-only">(opens in a new tab)</span></a>
  </p>
</div>
"""


class LouisianaFourthOpinionSearchTest(TestCase):
    def test_opinion_and_writ_preserve_distinct_urls_for_one_docket(self):
        site = Site()
        self.assertEqual(site.url, "https://www.la4th.org/Search.aspx")
        decision = CARD.format(
            date_label="Opinion Date",
            decree="<p><strong>Decree:</strong> AFFIRMED</p>",
            document_label="View Opinion (PDF)",
            url="/opinion/2026/1000.pdf",
        )
        writ = CARD.format(
            date_label="Decision Date",
            decree="",
            document_label="View Writ Disposition (PDF)",
            url="https://www.la4th.org/opinion/2026/1001.pdf",
        )
        site.html = fromstring(
            f'<div class="opinion-result-toolbar">{decision}{writ}</div>'
        )
        site._process_html()
        self.assertEqual(len(site.cases), 2)
        self.assertEqual(
            [case["name"] for case in site.cases],
            ["First Party vs. Second Party"] * 2,
        )
        self.assertEqual(site._get_docket_numbers(), ["2026-CA-0010"] * 2)
        self.assertEqual(site._get_dispositions(), ["Affirmed", ""])
        self.assertEqual(site._get_precedential_statuses(), ["Published", "Unknown"])
        self.assertEqual(
            site._get_download_urls(),
            [f"https://www.la4th.org/opinion/2026/{n}.pdf" for n in (1000, 1001)],
        )

    def test_malformed_date_or_offsite_link_stops_the_collect(self):
        site = Site()
        for date_label, url in (
            ("Unrecognized Date", "/opinion/2026/1000.pdf"),
            ("Opinion Date", "https://example.invalid/opinion/2026/1000.pdf"),
        ):
            with self.subTest(date_label=date_label, url=url):
                site.html = fromstring(
                    CARD.format(
                        date_label=date_label,
                        decree="",
                        document_label="View Opinion (PDF)",
                        url=url,
                    )
                )
                with self.assertRaises(ValueError):
                    site._process_html()
