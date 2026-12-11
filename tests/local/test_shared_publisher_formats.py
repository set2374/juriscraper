import re
import unittest
from urllib.robotparser import RobotFileParser

import httpx

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.PublisherOriginalSite import PublisherOriginalSite


class PdfSite(PublisherOriginalSite):
    archive_name = "Example register"
    origin = "https://example.org"
    catalogue = origin + "/register"
    pdf_path = re.compile(r"orders/\d+\.pdf")


class ArticleSite(PublisherOriginalSite):
    archive_name = PdfSite.archive_name
    origin = PdfSite.origin
    catalogue = PdfSite.catalogue
    publisher_document_path = re.compile(r"articles/\d+")


class SharedPublisherFormats(unittest.IsolatedAsyncioTestCase):
    def make_site(self, kind, response):
        site = kind(transport=httpx.MockTransport(lambda request: response))
        self.addAsyncCleanup(site.close_session)
        site.rules = RobotFileParser()
        site.rules.parse(["User-agent: *", "Disallow: /articles/13"])
        site.request_delay = 0
        return site

    async def test_article_requires_its_own_path_permission_and_media_type(self):
        response = httpx.Response(200, html="<p>Opinion</p>")
        site = self.make_site(ArticleSite, response)
        url = site.origin + "/articles/1"
        self.assertFalse(site.archive_contains_url(url + "?variant=2"))
        self.assertEqual(await site.fetch_publisher_original(url, "text/html"), response.content)
        self.assertEqual(response.request.headers["accept"], "text/html")
        for path in ("/articles/13", "/orders/1.pdf"):
            with self.assertRaises(InvalidDocumentError):
                await site.fetch_publisher_original(site.origin + path, "text/html")

    async def test_articles_reject_wrong_media_and_noindex(self):
        url = ArticleSite.origin + "/articles/1"
        site = self.make_site(ArticleSite, httpx.Response(200, headers={"Content-Type": "text/html-other"}))
        with self.assertRaisesRegex(ValueError, "unexpected document content"):
            await site.fetch_publisher_original(url, "text/html")
        site = self.make_site(ArticleSite, httpx.Response(200, html="withheld", headers={"X-Robots-Tag": "noindex"}))
        with self.assertRaises(InvalidDocumentError):
            await site.fetch_publisher_original(url, "text/html")

    async def test_default_pdf_checks_bytes_after_negotiation(self):
        for body in (b"%PDF-original", b"unexpected"):
            response = httpx.Response(200, content=body, headers={"Content-Type": "application/pdf"})
            site = self.make_site(PdfSite, response)
            url = site.origin + "/orders/1.pdf"
            if body.startswith(b"%PDF-"):
                self.assertEqual(await site.download_content(url), body)
            else:
                with self.assertRaises(InvalidDocumentError):
                    await site.download_content(url)
            self.assertEqual(response.request.headers["accept"], "application/pdf")
