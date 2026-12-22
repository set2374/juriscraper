import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

import httpx

from juriscraper.lib import minnesota_archive_capture as archive
from juriscraper.opinions.united_states.state import minn, minnctapp_u

CAPTURED = datetime(2026, 12, 9, 10, tzinfo=UTC)
ORIGINAL = b"%PDF-1.4\nMinnesota public opinion fixture\n"
URL = "https://mn.gov/law-library-stat/archive/ctapun/2026/OPa260131-120726.pdf"
CASE = {
    "date": "December 7, 2026",
    "name": "Sample v. Example",
    "url": URL,
    "disposition": "",
    "summary": "Public fixture",
    "docket": "a260131",
    "citation": "",
}


class MinnesotaArchiveCaptureTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.temporary = TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    async def capture(self):
        async with minnctapp_u.Site() as site:
            site.cases = [CASE]
            site.parse = AsyncMock(return_value=site)
            site.download_content = AsyncMock(return_value=ORIGINAL)
            with (
                patch.object(archive, "datetime", wraps=datetime) as clock,
                patch.object(archive, "add_delay", new_callable=AsyncMock) as delay,
            ):
                clock.now.return_value = CAPTURED
                self.assertEqual(await archive.collect_source(site, self.root), 1)
            delay.assert_awaited_once_with(site.request_delay + 1, deviation=1)
            site.download_content.assert_awaited_once_with(URL, doctor_is_available=False)

    async def test_replay_after_the_visit_window_never_uses_the_network(self):
        await self.capture()
        async with minnctapp_u.Site() as site:
            site._download = AsyncMock(side_effect=AssertionError("network access"))
            with (
                patch.dict("os.environ", {archive.CAPTURE_ENVIRONMENT: str(self.root)}),
                patch.object(minn, "datetime", wraps=datetime) as clock,
            ):
                clock.now.return_value = CAPTURED + timedelta(hours=3)
                await site.parse()
                self.assertEqual(site[0]["case_dates"].isoformat(), "2026-12-07")
                self.assertEqual(site[0]["download_urls"], URL)
                self.assertEqual(await site.download_content(URL), ORIGINAL)
                with self.assertRaises(KeyError):
                    await site.download_content(URL.replace("0131", "0144"))
            site._download.assert_not_awaited()

    async def test_replay_retains_original_but_does_not_emit_prose_as_citation(self):
        await self.capture()
        manifest = self.root / "ctapun" / "manifest.json"
        content = json.loads(manifest.read_text())
        raw = "A health plan company may seek judicial review under Minn. Stat. § 62Q.73."
        content["cases"][0]["citation"] = raw
        manifest.write_text(json.dumps(content))
        async with minnctapp_u.Site() as site:
            site._download = AsyncMock(side_effect=AssertionError("network access"))
            with (
                patch.dict("os.environ", {archive.CAPTURE_ENVIRONMENT: str(self.root)}),
                patch.object(minn, "datetime", wraps=datetime) as clock,
                self.assertLogs(minn.logger, level="WARNING"),
            ):
                clock.now.return_value = CAPTURED + timedelta(hours=3)
                await site.parse()
                self.assertEqual(site[0]["download_urls"], URL)
                self.assertFalse(site[0].get("citations"))
                self.assertEqual(site.cases[0]["citation"], raw)
                self.assertEqual(await site.download_content(URL), ORIGINAL)
            site._download.assert_not_awaited()
        self.assertEqual(json.loads(manifest.read_text())["cases"][0]["citation"], raw)

    async def test_incomplete_corrupt_stale_and_cross_source_captures_fail(self):
        await self.capture()
        directory = self.root / "ctapun"
        manifest = directory / "manifest.json"
        with self.assertRaisesRegex(ValueError, "does not belong"):
            archive.Capture(self.root, "ctapun", CAPTURED + timedelta(hours=13))
        with self.assertRaises(FileNotFoundError):
            archive.Capture(self.root, "ctappub", CAPTURED)

        original = archive.original_file(directory, URL)
        original.write_bytes(ORIGINAL + b"modified")
        with self.assertRaisesRegex(ValueError, "digest changed"):
            archive.Capture(self.root, "ctapun", CAPTURED)
        original.write_bytes(ORIGINAL)

        content = json.loads(manifest.read_text())
        content["sha256"] = {}
        manifest.write_text(json.dumps(content))
        with self.assertRaisesRegex(ValueError, "incomplete"):
            archive.Capture(self.root, "ctapun", CAPTURED)

    async def test_foreign_original_and_partial_download_publish_no_packet(self):
        async with minnctapp_u.Site() as site:
            site.cases = [{**CASE, "url": URL.replace("mn.gov", "example.org")}]
            site.parse = AsyncMock(return_value=site)
            site.download_content = AsyncMock(return_value=b"<title>Publisher error</title>")
            with self.assertRaisesRegex(ValueError, "invalid"):
                await archive.collect_source(site, self.root)
            site.download_content.assert_not_awaited()
            site.cases = [CASE]
            with patch.object(archive, "add_delay", new_callable=AsyncMock):
                with self.assertRaisesRegex(ValueError, "bounded PDF check"):
                    await archive.collect_source(site, self.root)
            self.assertEqual(list(self.root.iterdir()), [])

    async def test_publisher_refusal_stops_the_capture_without_retrying(self):
        requests = []

        def refuse(request):
            requests.append(str(request.url))
            return httpx.Response(403, headers={"cf-mitigated": "challenge"})

        async with minnctapp_u.Site() as site:
            site.cases = [CASE]
            site.parse = AsyncMock(return_value=site)
            with (
                patch.object(minn, "datetime", wraps=datetime) as clock,
                patch.object(archive, "add_delay", new_callable=AsyncMock),
            ):
                clock.now.return_value = CAPTURED
                async with httpx.AsyncClient(transport=httpx.MockTransport(refuse)) as session:
                    with patch.dict(site.request, {"session": session}):
                        with self.assertRaisesRegex(ValueError, "declined collection"):
                            await archive.collect_source(site, self.root)
        self.assertEqual(requests, [URL])
        self.assertEqual(list(self.root.iterdir()), [])
