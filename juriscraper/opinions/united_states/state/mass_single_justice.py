"""Public final decisions from the Massachusetts SJC single-justice archive."""

import asyncio
import hashlib
import re
from dataclasses import dataclass
from datetime import date, datetime
from urllib.parse import urlencode, urljoin

import httpx
from typing_extensions import override

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.string_utils import titlecase
from juriscraper.OpinionSiteLinear import OpinionSiteLinear


@dataclass(frozen=True)
class ReviewedOriginal:
    publisher_docket: str
    publisher_date: str
    docket: str
    decision_date: str
    sha256: str


# The clerk's archived PDFs establish these conflicting display fields.
REVIEWED_ORIGINALS = {
    "338": ReviewedOriginal(
        "SJ-2022-0011", "2021-01-25", "SJ-2022-0011", "2021-01-25",
        "c372958ab82635241b50dc495f34a051e28129675f6af1e16f0300e14d9e1b58",
    ),
    "4019": ReviewedOriginal(
        "SJ-2023-0218", "2014-11-07", "SJ-2023-0218", "2024-11-07",
        "9fbb4db176de929c2010c3a4c6aee8dee71ca77bd98bfb14de79e3aa1c9662d8",
    ),
    "4105": ReviewedOriginal(
        "SJ-2015-00", "2015-03-16", "SJ-2015-0053", "2015-03-16",
        "f632a7b88bf99f1d8312211e63a2a2bf19b6f5b5882cbe0d2d4a7bc92ee0ae5b",
    ),
    "4627": ReviewedOriginal(
        "SJ-2014- 0", "2014-08-12", "SJ-2014-0141", "2014-08-12",
        "e0160459f77a46bfc9c66a73d20b299e78165cb8d7f8942a72fd0f42d9972a6c",
    ),
    "6384": ReviewedOriginal(
        "SJ-2026-0001", "2025-01-16", "SJ-2026-0001", "2025-01-16",
        "69c736fe799fd244254296fc637cda0a87047cc066cc6f9eea242efe1d9d17f2",
    ),
}


class Site(OpinionSiteLinear):
    archive = "https://sjcsinglejusticearchive.com"
    search_path = "/disposition/searchdisposition"
    pdf_pattern = re.compile(
        re.escape(archive)
        + r"/Disposition/DownloadDisposition/[1-9]\d*\?dispositionId=([1-9]\d*)"
    )
    result_count = re.compile(r"SHOWING RESULTS:\s*(\d+)\s+of\s+(\d+)")
    docket_pattern = re.compile(
        r"SJ-([0-9OI]{2}|[0-9OI]{4})-([0-9OI]{1,6})(?:-?incorrect)?",
        re.IGNORECASE,
    )
    docket_digits = str.maketrans({"O": "0", "I": "1"})
    page_size = 100
    request_delay = 1.5
    publisher_metadata_authoritative = True
    assess_pdf_text_density = True
    recheck_all_published_documents = True
    checkpoint_published_originals = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.court_id = self.__module__
        self.archive_window = None
        self.url = self._page_url(1)
        self.status = "Unknown"
        self.expected_content_types = ["application/pdf", "text"]
        self.reviewed_content = {}
        self.should_have_results = True
        self.request["parameters"]["follow_redirects"] = False
        self.make_backscrape_iterable(kwargs)

    @override
    def make_backscrape_iterable(self, kwargs):
        start = kwargs.get("backscrape_start")
        end = kwargs.get("backscrape_end")
        if not start and not end:
            self.back_scrape_iterable = []
            return
        if not start or not end:
            raise ValueError("SJC archive backscrape requires both decision dates")
        window = date.fromisoformat(start), date.fromisoformat(end)
        if not window[0] <= window[1] <= date.today():
            raise ValueError("Invalid SJC archive backscrape dates")
        self.back_scrape_iterable = [window]

    @override
    async def _download_backwards(self, window):
        self.archive_window = window
        self.url = self._page_url(1)
        self.html = await self._download()
        await self._process_html()

    def _page_url(self, page):
        parameters = {
            "Action": "Search",
            "CurrentPageNo": page,
            "PageSize": self.page_size,
            "SortColumnName": "Decision Date Descending Order",
        }
        if self.archive_window:
            start, end = self.archive_window
            parameters["ReleaseDateFrom"] = start.strftime("%m/%d/%Y")
            parameters["ReleaseDateTo"] = end.strftime("%m/%d/%Y")
        return f"{self.archive}{self.search_path}?{urlencode(parameters)}"

    def _catalog_page(self, html, expected_page):
        regions = html.xpath("//main[@aria-label='Search Results']")
        if len(regions) != 1:
            raise ValueError("Missing SJC archive results")
        results = regions[0]
        counts = self.result_count.fullmatch(
            " ".join(results.xpath("string(.//h2[@class='panel-title'])").split())
        )
        page_numbers = results.xpath(".//input[@name='CurrentPageNo']/@value")
        rows = results.xpath(".//ol/li[@data-rowtype]")
        if counts is None or page_numbers != [str(expected_page)]:
            raise ValueError("Invalid SJC archive page marker")
        displayed, total = map(int, counts.groups())
        expected_rows = min(self.page_size, total - self.page_size * (expected_page - 1))
        if (
            displayed != len(rows)
            or displayed != expected_rows
            or (displayed == 0 and self.archive_window is None)
        ):
            raise ValueError("Incomplete SJC archive page")
        return total, rows

    def _decision(self, row):
        def text(label):
            return " ".join(
                row.xpath(
                    f"string(./div/div[starts-with(@aria-labelledby,'{label}-heading-')])"
                ).split()
            )

        docket_label = text("docket")
        docket = self.docket_pattern.fullmatch("".join(docket_label.split()))
        filed = datetime.strptime(text("release"), "%m/%d/%Y").date()
        if self.archive_window:
            start, end = self.archive_window
            if not start <= filed <= end:
                raise ValueError("SJC archive returned a result outside requested dates")
        name = text("case")
        links = row.xpath(".//a[normalize-space(.)='Download PDF']/@href")
        url = urljoin(self.archive, links[0]) if len(links) == 1 else ""
        document = self.pdf_pattern.fullmatch(url)
        if not docket or not name or not document or filed > date.today():
            raise ValueError("Invalid identity in SJC archive decision")

        year_label, sequence_label = (
            label.upper().translate(self.docket_digits) for label in docket.groups()
        )
        year = int(year_label)
        if len(year_label) == 2:
            year += (filed.year // 100) * 100
            if year > filed.year:
                year -= 100
        sequence = int(sequence_label)
        known = REVIEWED_ORIGINALS.get(document[1])
        if known:
            if (docket_label, filed.isoformat()) != (
                known.publisher_docket,
                known.publisher_date,
            ):
                raise ValueError("Reviewed SJC archive entry no longer matches the register")
            canonical_docket = known.docket
            decision_date = known.decision_date
        else:
            if not 1900 <= year <= filed.year or sequence == 0:
                raise ValueError("Inconsistent SJC archive docket and decision date")
            canonical_docket = f"SJ-{year}-{sequence:04d}"
            decision_date = filed.isoformat()

        return document[1], {
            "docket": canonical_docket,
            "summary": f"Publisher docket label: {docket_label}. "
            f"Publisher-listed date: {filed.isoformat()}.",
            "name": titlecase(name),
            "date": decision_date,
            "judge": text("justice"),
            "url": url,
        }

    async def _verify_reviewed_original(self, publisher_id, url):
        original = REVIEWED_ORIGINALS[publisher_id]
        content = await self.download_content(url)
        if hashlib.sha256(content).hexdigest() != original.sha256:
            raise ValueError("Reviewed SJC original changed")
        self.reviewed_content[url] = content

    @override
    async def _process_html(self):
        total, rows = self._catalog_page(self.html, 1)
        page_count = (total + self.page_size - 1) // self.page_size
        seen = set()
        first_url = self.url
        try:
            for page in range(1, page_count + 1):
                if page > 1:
                    await asyncio.sleep(self.request_delay)
                    self.url = self._page_url(page)
                    page_total, rows = self._catalog_page(await self._download(), page)
                    if page_total != total:
                        raise ValueError("SJC archive total changed during pagination")
                for row in rows:
                    publisher_id, decision = self._decision(row)
                    if publisher_id in seen:
                        raise ValueError("Repeated document in SJC archive")
                    seen.add(publisher_id)
                    if publisher_id in REVIEWED_ORIGINALS:
                        await self._verify_reviewed_original(publisher_id, decision["url"])
                    self.cases.append(decision)
        finally:
            self.url = first_url

    @override
    async def download_content(self, download_url, **kwargs):
        if download_url in self.reviewed_content:
            return self.reviewed_content[download_url]
        await asyncio.sleep(self.request_delay)
        try:
            return await super().download_content(download_url, **kwargs)
        except httpx.RemoteProtocolError:
            # A closed PDF stream should not force the engine to list the
            # entire archive again. Make one paced retry of the same request.
            await asyncio.sleep(self.request_delay)
            return await super().download_content(download_url, **kwargs)

    @override
    @staticmethod
    def cleanup_content(content):
        # The publisher serves some PDF attachments with type "text".
        if not isinstance(content, bytes) or not content.startswith(b"%PDF-"):
            raise InvalidDocumentError("SJC archive document is not a PDF")
        return content
