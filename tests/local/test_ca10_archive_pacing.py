from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx

from juriscraper.opinions.united_states.federal_appellate import ca10_archive


PDF_URL = f"{ca10_archive.ORIGIN}/sites/ca10/files/opinions/010111558771.pdf"
PDF = b"%PDF-1.6\npublic opinion fixture"


class ArchivePacingTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 100.0
        self.requests = []

        async def advance(seconds):
            self.now += seconds

        self.enterContext(patch.object(ca10_archive, "monotonic", lambda: self.now))
        self.enterContext(patch.object(ca10_archive.asyncio, "sleep", advance))

    async def open_site(self, policy, *, original=None):
        def send(request):
            self.requests.append((str(request.url), self.now))
            if request.url.path == "/robots.txt":
                return policy
            if request.url.path.endswith(".pdf"):
                if original is not None:
                    return original
                return httpx.Response(
                    200, content=PDF, headers={"content-type": "application/pdf"},
                )
            return httpx.Response(200, text="<html><body>Opinion register</body></html>")

        site = ca10_archive.Site(transport=httpx.MockTransport(send))
        self.addAsyncCleanup(site.request["session"].aclose)
        return site

    async def test_publisher_spacing_applies_to_pagination_and_original_retries(self):
        site = await self.open_site(
            httpx.Response(200, text="User-agent: *\nCrawl-delay: 12\n"),
        )
        await site._download()
        site.url += "&page=1"
        await site._download()
        self.assertEqual(await site.download_content(PDF_URL, doctor_is_available=False), PDF)
        self.assertEqual(await site.download_content(PDF_URL, doctor_is_available=False), PDF)
        self.assertEqual(
            [time for _, time in self.requests],
            [110.0, 122.0, 134.0, 146.0, 158.0],
        )
        self.assertEqual(sum(url == ca10_archive.ROBOTS for url, _ in self.requests), 1)

    async def test_missing_policy_preserves_the_default_interval(self):
        site = await self.open_site(httpx.Response(404, text="Not found"))
        await site._download()
        await site.download_content(PDF_URL, doctor_is_available=False)
        self.assertEqual([time for _, time in self.requests], [110.0, 120.0, 130.0])

    async def test_disallowed_original_and_off_origin_redirect_stop_before_sending(self):
        site = await self.open_site(
            httpx.Response(
                200, text="User-agent: *\nDisallow: /sites/ca10/files/opinions/\n",
            ),
        )
        await site._download()
        with self.assertRaisesRegex(ValueError, "robots policy excludes"):
            await site.download_content(PDF_URL, doctor_is_available=False)
        with self.assertRaisesRegex(ValueError, "robots policy excludes"):
            await site.request["session"].get("https://unrelated.example/redirect-target")
        self.assertEqual(len(self.requests), 2)

    async def test_publisher_refusal_or_retry_after_is_not_retried(self):
        for status, headers in ((403, {}), (429, {}), (503, {"Retry-After": "25"})):
            with self.subTest(status=status):
                self.requests.clear()
                site = await self.open_site(
                    httpx.Response(200, text="User-agent: *\nCrawl-delay: 10\n"),
                    original=httpx.Response(status, headers=headers),
                )
                await site._download()
                with self.assertRaisesRegex(ValueError, "publisher declined"):
                    await site.download_content(PDF_URL, doctor_is_available=False)
                self.assertEqual([url for url, _ in self.requests].count(PDF_URL), 1)
