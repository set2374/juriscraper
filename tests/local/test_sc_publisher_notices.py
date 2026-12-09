import unittest

from lxml import html

from juriscraper.opinions.united_states.state import sc, sc_u, scctapp


def opinion_row(number, link=""):
    return f"""
    <div class="accordion-item case-result">
      <span class="case-number">{number}</span>
      <span class="case-name">Sample v. State</span>
      <div class="result-info"><p></p></div>
      {link}
    </div>
    """


def parse_rows(site, *rows):
    site.html = html.fromstring(
        "<div><div class='result-heading'><h3>December 8, 2026</h3></div>"
        + "".join(rows)
        + "</div>"
    )
    site._process_html()
    return site


class SouthCarolinaPublisherNoticesTest(unittest.TestCase):
    def test_mixed_page_keeps_release_and_records_linkless_notice(self):
        link = '<a class="download-link" href="/media/10002.pdf">Download</a>'
        site = parse_rows(
            sc.Site(), opinion_row(10001), opinion_row(10002, link)
        )

        self.assertEqual(site.publisher_original_hold_count, 1)
        self.assertEqual([row["docket"] for row in site.cases], ["10002"])
        self.assertEqual(site.cases[0]["url"], "/media/10002.pdf")
        self.assertEqual(site.cases[0]["date"], "December 8, 2026")
        self.assertEqual(site.status, "Published")

    def test_all_notices_leave_a_hold_for_each_unavailable_original(self):
        empty_link = '<a class="download-link" href=" ">Download</a>'
        site = parse_rows(
            sc.Site(), opinion_row(10001, empty_link), opinion_row(10002)
        )

        self.assertFalse(site.cases)
        self.assertEqual(site.publisher_original_hold_count, 2)

    def test_missing_links_on_other_feeds_still_fail(self):
        for site in (sc_u.Site(), scctapp.Site()):
            with (
                self.subTest(court=site.court, status=site.status),
                self.assertRaisesRegex(ValueError, "Missing opinion download"),
            ):
                parse_rows(site, opinion_row(10001))
