"""Delaware's public trial-court decisions listed by revision year."""

import asyncio
import re
from datetime import date
from urllib.parse import urlencode, urljoin

from typing_extensions import override

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state import delaware
from juriscraper.OpinionSite import OpinionSite


class Site(delaware.Site):
    listing = "https://courts.delaware.gov/opinions/List.aspx"
    official_pdf = re.compile(
        r"https://(?:www\.)?courts\.delaware\.gov/opinions/download\.aspx\?id=[1-9]\d*",
        re.IGNORECASE,
    )
    opinion_count = re.compile(r"([\d,]+) Opinions?")
    empty_message = "No results found. Please adjust your filters or search terms and try again."
    page_size = 100
    request_delay = 1.0
    publisher_metadata_authoritative = True
    assess_pdf_text_density = True
    recheck_all_published_documents = True
    checkpoint_published_originals = True
    extract_from_text = OpinionSite.extract_from_text
    agency = ""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.court_id = self.__module__
        now = date.today().year
        self.years = (now, now - 1)
        self.url = self._page_url(self.years[0], 1)
        self.status = "Unknown"
        self.should_have_results = False
        self.expected_content_types = ["application/pdf", "application/octet-stream"]
        self.request["parameters"]["follow_redirects"] = False
        self.make_backscrape_iterable(kwargs)

    def _page_url(self, year, page):
        query = urlencode({
            "ag": self.agency, "period": "year", "year": year,
            "results": self.page_size, "page": page,
        })
        return f"{self.listing}?{query}"

    @override
    def make_backscrape_iterable(self, kwargs):
        start = kwargs.get("backscrape_start")
        end = kwargs.get("backscrape_end")
        self.back_scrape_iterable = []
        if not start and not end:
            return
        if not start or not end:
            raise ValueError("Specify the first and last Delaware revision years")
        start, end = int(start), int(end)
        if not 1900 <= start <= end <= date.today().year:
            raise ValueError("Invalid Delaware revision years")
        self.back_scrape_iterable = list(range(start, end + 1))

    @override
    async def _download_backwards(self, year):
        self.years = (year,)
        self.url = self._page_url(year, 1)
        self.html = await self._download()
        await self._process_html()

    def _parse_page(self, html, page):
        form = html.xpath('//form[@id="frmCourtOpinions"]')
        if len(form) != 1:
            raise ValueError("Missing Delaware public opinions form")
        form = form[0]
        agency = form.xpath('string(.//input[@name="ctlOpinions1hdnagency"]/@value)')
        if agency.casefold() != self.agency.casefold():
            raise ValueError("Delaware register returned a different court")
        header = form.xpath('.//div[contains(@class,"totalcal")]')
        if not header:
            if page == 1 and self.empty_message in " ".join(form.text_content().split()):
                return 0
            raise ValueError("Missing Delaware opinions count")
        label = " ".join(header[0].xpath("string(./span)").split())
        count = self.opinion_count.fullmatch(label)
        if not count:
            raise ValueError("Invalid Delaware opinions count")
        total = int(count[1].replace(",", ""))
        rows = form.xpath(".//table//tr[td[1]/a]")
        expected = min(self.page_size, total - (page - 1) * self.page_size)
        if len(rows) != expected or expected <= 0:
            raise ValueError("Incomplete Delaware results page")
        for row in rows:
            court = " ".join(row.xpath("string(./td[4])").split())
            link = urljoin(self.listing, row.xpath("string(./td[1]/a/@href)").strip())
            if court.casefold() != self.agency.casefold() or not self.official_pdf.fullmatch(link):
                raise ValueError("Invalid Delaware court or original document identity")
        self.html = html
        super()._process_html()
        return total

    @override
    async def _process_html(self):
        first_url = self.url
        try:
            for position, year in enumerate(self.years):
                if position:
                    await asyncio.sleep(self.request_delay)
                    self.url = self._page_url(year, 1)
                    self.html = await self._download()
                start = len(self.cases)
                total = self._parse_page(self.html, 1)
                pages = (total + self.page_size - 1) // self.page_size
                for page in range(2, pages + 1):
                    await asyncio.sleep(self.request_delay)
                    self.url = self._page_url(year, page)
                    if self._parse_page(await self._download(), page) != total:
                        raise ValueError("Delaware opinions count changed during pagination")
                records = self.cases[start:]
                if len(records) != total or len({row["url"] for row in records}) != total:
                    raise ValueError("Delaware revision year did not reconcile")
        finally:
            self.url = first_url

    @override
    @staticmethod
    def cleanup_content(content):
        if not isinstance(content, bytes) or not content.startswith(b"%PDF-"):
            raise InvalidDocumentError("Delaware opinion original is not a PDF")
        return content
