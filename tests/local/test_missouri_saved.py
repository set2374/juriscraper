import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import httpx

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states import state
from juriscraper.opinions.united_states.state import mo_saved, moctapp_saved

PDF = b"%PDF-1.7\n1 0 obj\n<</Type/Catalog>>\nendobj\n"


def case(court_id, docket, saved_as, data, **overrides):
    row = {
        "court_id": court_id,
        "district": "" if court_id == "mo" else "Western",
        "docket": docket,
        "name": f"State of Missouri v. Example {docket}",
        "date": "2026-07-07",
        "status": "Published",
        "kind": "opinion",
        "judge": "Division Three: Thomas N. Chapman, Presiding Judge",
        "author": "Thomas N. Chapman",
        "per_curiam": False,
        "url": f"https://www.courts.mo.gov/file.jsp?id={docket[2:]}",
        "file": saved_as,
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    row.update(overrides)
    return row


class MissouriSavedOpinionTests(unittest.IsolatedAsyncioTestCase):
    def manifest(self, cases, files):
        folder = Path(tempfile.mkdtemp())
        for name, data in files.items():
            (folder / name).write_bytes(data)
        path = folder / "missouri-saved-manifest.json"
        path.write_text(
            json.dumps(
                {
                    "schema": mo_saved.SCHEMA,
                    "since": "2026-06-24",
                    "cases": cases,
                }
            )
        )
        return path

    async def parse(self, module, path):
        with mock.patch.dict(os.environ, {mo_saved.MANIFEST_ENV: str(path)}):
            site = module.Site()
        await site.request["session"].aclose()

        def refuse(request):
            raise AssertionError(f"network request to {request.url}")

        site.request["session"] = httpx.AsyncClient(
            transport=httpx.MockTransport(refuse)
        )
        await site.parse()
        return site

    async def test_each_court_reads_only_its_own_saved_cases(self):
        appeals = PDF + b"appeals"
        supreme = PDF + b"supreme"
        path = self.manifest(
            [
                case("moctapp", "WD88288", "WD88288-opinion.pdf", appeals),
                case("mo", "SC101253", "SC101253-opinion.pdf", supreme),
            ],
            {"WD88288-opinion.pdf": appeals, "SC101253-opinion.pdf": supreme},
        )
        site = await self.parse(moctapp_saved, path)
        self.assertEqual(list(site.docket_numbers), ["WD88288"])
        self.assertEqual(list(site.precedential_statuses), ["Published"])
        self.assertEqual(
            list(site.download_urls),
            ["https://www.courts.mo.gov/file.jsp?id=88288"],
        )
        self.assertEqual(
            await site.download_content(site.download_urls[0]), appeals
        )
        court = await self.parse(mo_saved, path)
        self.assertEqual(list(court.docket_numbers), ["SC101253"])
        self.assertEqual(court.court_id.split(".")[-1].split("_")[0], "mo")
        self.assertEqual(site.court_id.split(".")[-1].split("_")[0], "moctapp")

    async def test_a_summary_order_keeps_its_status_and_per_curiam(self):
        data = PDF + b"order"
        path = self.manifest(
            [
                case(
                    "moctapp",
                    "ED113972",
                    "ED113972-opinion.pdf",
                    data,
                    status="Unpublished",
                    per_curiam=True,
                    author="PER CURIAM",
                    judge="",
                )
            ],
            {"ED113972-opinion.pdf": data},
        )
        site = await self.parse(moctapp_saved, path)
        self.assertEqual(list(site.precedential_statuses), ["Unpublished"])
        self.assertEqual(list(site.per_curiam), [True])

    async def test_a_changed_or_non_pdf_file_is_refused(self):
        path = self.manifest(
            [case("moctapp", "WD88288", "WD88288-opinion.pdf", PDF)],
            {"WD88288-opinion.pdf": PDF + b"edited"},
        )
        site = await self.parse(moctapp_saved, path)
        with self.assertRaises(InvalidDocumentError):
            await site.download_content(site.download_urls[0])
        with self.assertRaises(InvalidDocumentError):
            await site.download_content(
                "https://www.courts.mo.gov/file.jsp?id=1"
            )

    async def test_a_case_outside_the_court_host_or_folder_is_refused(self):
        for overrides in (
            {"url": "https://example.com/opinion.pdf"},
            {"file": "../elsewhere.pdf"},
            {"status": "Errata"},
        ):
            with self.subTest(**overrides):
                path = self.manifest(
                    [
                        case(
                            "moctapp",
                            "WD88288",
                            "WD88288-opinion.pdf",
                            PDF,
                            **overrides,
                        )
                    ],
                    {"WD88288-opinion.pdf": PDF},
                )
                with self.assertRaises(InvalidDocumentError):
                    await self.parse(moctapp_saved, path)

    async def test_a_scholar_record_loads_as_html_under_its_scholar_url(self):
        record = (
            b"<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\">"
            b"<meta name=\"litigus-source\" content=\"Google Scholar via SearchAPI\">"
            b"</head><body><p>No. WD88602.</p></body></html>\n"
        )
        url = mo_saved.SCHOLAR_URL_PREFIX + "588480170213830289"
        path = self.manifest(
            [
                case(
                    "moctapp",
                    "WD88602",
                    "scholar-588480170213830289.html",
                    record,
                    url=url,
                    caselaw_id="588480170213830289",
                )
            ],
            {"scholar-588480170213830289.html": record},
        )
        site = await self.parse(moctapp_saved, path)
        self.assertEqual(list(site.download_urls), [url])
        self.assertEqual(await site.download_content(url), record)

    async def test_a_scholar_record_must_be_html_and_keyed_by_its_id(self):
        url = mo_saved.SCHOLAR_URL_PREFIX + "588480170213830289"
        html = b"<!DOCTYPE html>\n<html><body>record</body></html>\n"
        path = self.manifest(
            [
                case(
                    "moctapp",
                    "WD88602",
                    "scholar.html",
                    PDF,
                    url=url,
                    caselaw_id="588480170213830289",
                )
            ],
            {"scholar.html": PDF},
        )
        site = await self.parse(moctapp_saved, path)
        with self.assertRaises(InvalidDocumentError):
            await site.download_content(url)  # a PDF where an HTML record belongs
        for overrides in (
            {"url": url},  # no caselaw_id
            {"url": url, "caselaw_id": "1"},  # id and URL disagree
            {"caselaw_id": "588480170213830289"},  # a court URL with an id
        ):
            with self.subTest(**overrides):
                path = self.manifest(
                    [case("moctapp", "WD88602", "scholar.html", html, **overrides)],
                    {"scholar.html": html},
                )
                with self.assertRaises(InvalidDocumentError):
                    await self.parse(moctapp_saved, path)

    def test_the_nightly_package_does_not_run_them(self):
        self.assertNotIn("mo_saved", state.__all__)
        self.assertNotIn("moctapp_saved", state.__all__)


if __name__ == "__main__":
    unittest.main()
