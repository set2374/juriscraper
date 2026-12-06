from datetime import date
from types import SimpleNamespace
import unittest
from xml.etree.ElementTree import Element, SubElement, tostring

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.federal_appellate import ca7, ca7_u
from juriscraper.PublisherOriginalSite import PublisherOriginalSite


def link(docket="26-1001", kind="npDp", role="aut", sequence=1):
    return (
        f"{ca7_u.ORIGIN}{ca7_u.ENDPOINT}?Submit=Display&Path="
        f"Y2026/D12-03/C:{docket}:J:PerCuriam:{role}:T:{kind}:N:{sequence}:S:0"
    )


def rss(*entries):
    root = Element("rss", version="2.0")
    channel = SubElement(root, "channel")
    for url, docket, published in entries:
        item = SubElement(channel, "item")
        SubElement(item, "link").text = url
        SubElement(item, "description").text = f"Disposition in case# {docket} A v B (cv) {{PerCuriam}}"
        SubElement(item, "pubDate").text = published
    return tostring(root)


PUBLISHED = "Thu, 03 Dec 2026 14:00:00 CST"
PDF = b"%PDF-1.4\noriginal publisher page streams\n"
ENVELOPE = (
    b"Cas:26-1001:Typ:cv:Dat:12/03/2026:Jud:PerCuriam:"
    b"Doc:NonprecedentialDisposition:Now:Thu_03_Dec_2026:Cap:A v B\n"
)


class SeventhCircuitDispositionTests(unittest.TestCase):
    def parsed_cases(self, scraper, *entries):
        site = scraper.Site()
        site.request["response"] = SimpleNamespace(content=rss(*entries))
        site._process_html()
        return site.cases

    def test_only_nonprecedential_rows_enter_archive_lane(self):
        rows = self.parsed_cases(
            ca7_u,
            (link(kind="fnOp"), "26-1001", PUBLISHED),
            (link("26-1002"), "26-1002", PUBLISHED),
        )
        self.assertEqual([(row["docket"], row["date"], row["status"]) for row in rows],
                         [("26-1002", date(2026, 12, 3), "Unpublished")])
        self.assertTrue(ca7_u.Site().recheck_all_published_documents)
        self.assertFalse(ca7_u.Site().checkpoint_published_originals)

    def test_published_parser_keeps_existing_status_and_date(self):
        rows = self.parsed_cases(ca7, (link(kind="fnOp"), "26-1001", PUBLISHED))
        self.assertEqual((rows[0]["date"], rows[0]["status"]), (PUBLISHED, "Published"))

    def test_upload_a_day_after_filing_retains_decision_date(self):
        rows = self.parsed_cases(ca7_u, (link(), "26-1001", "Fri, 04 Dec 2026 08:00:00 CST"))
        self.assertEqual(rows[0]["date"], date(2026, 12, 3))

    def test_each_author_role_url_is_retained_for_native_byte_deduplication(self):
        urls = [link(), link(role="con", sequence=2), link(role="dis", sequence=3)]
        rows = self.parsed_cases(ca7_u, *((url, "26-1001", PUBLISHED) for url in urls))
        self.assertEqual([row["url"] for row in rows], urls)

    def test_identity_and_publication_disagreements_fail_closed(self):
        valid = (link(), "26-1001", PUBLISHED)
        for entries in (
            (valid, valid),
            ((link(), "26-1002", PUBLISHED),),
            ((link(), "26-1001", "Wed, 02 Dec 2026 14:00:00 CST"),),
            ((link(), "26-1001", ""),),
            ((link(kind="newType"), "26-1001", PUBLISHED),),
        ):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                self.parsed_cases(ca7_u, *entries)

    def test_only_exact_publisher_disposition_paths_can_be_downloaded(self):
        site = ca7_u.Site()
        self.assertTrue(site.archive_contains_url(link()))
        for url in (
            link(kind="fnOp"),
            link().replace(ca7_u.ORIGIN, "https://mirror.invalid"),
            link() + "&Path=duplicated",
            link() + "&Other=param",
            link() + "#fragment",
        ):
            self.assertFalse(site.archive_contains_url(url))

    def test_unwrap_keeps_original_bytes_and_protects_the_prefix(self):
        unwrap = ca7_u.Site.unwrap_publisher_original
        self.assertEqual(unwrap(link(), ENVELOPE + PDF), PDF)
        self.assertEqual(PublisherOriginalSite.unwrap_publisher_original(link(), PDF), PDF)
        for url, raw in (
            (link("26-1002"), ENVELOPE + PDF),
            (link(kind="fnOp"), ENVELOPE + PDF),
            (link(), ENVELOPE.replace(b"12/03", b"12/04") + PDF),
            (link(), ENVELOPE.replace(b"NonprecedentialDisposition", b"FinalOpinion") + PDF),
            (link(), b"arbitrary wrapper\n" + PDF),
            (link(), ENVELOPE + b"not published document bytes"),
        ):
            with self.subTest(url=url, raw=raw), self.assertRaises(InvalidDocumentError):
                unwrap(url, raw)

    def test_native_transport_refuses_publisher_denials(self):
        site = ca7_u.Site()
        for code in (401, 403, 429):
            with self.assertRaisesRegex(ValueError, "publisher declined"):
                site.require_publisher_response(SimpleNamespace(status_code=code, headers={}))
        with self.assertRaisesRegex(ValueError, "publisher declined"):
            site.require_publisher_response(SimpleNamespace(status_code=200, headers={"retry-after": "60"}))
