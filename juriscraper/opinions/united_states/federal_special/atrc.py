"""Public judicial orders of the Alien Terrorist Removal Court."""

import re
from datetime import date, datetime
from urllib.parse import urljoin

from typing_extensions import override

from juriscraper.lib.html_utils import get_html_parsed_text
from juriscraper.OpinionSiteLinear import OpinionSiteLinear


class Site(OpinionSiteLinear):
    base_url = "https://www.atrc.uscourts.gov"
    publisher_metadata_authoritative = True
    recheck_all_published_documents = True
    assess_pdf_text_density = True
    register_path = (
        "/case-information/"
        "applications-motions-opinions-orders-documents-and-docket-reports"
    )
    docket_pattern = re.compile(r"20\d{2}-TRC-[1-9]\d*", re.IGNORECASE)
    judicial_title = re.compile(
        r"^(?:order|opinion|memorandum opinion|judgment|decision|"
        r"findings and conclusions|minute order)\b",
        re.IGNORECASE,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.court_id = self.__module__
        self.url = self.base_url + self.register_path
        self.status = "Unknown"
        self.should_have_results = True
        self.request["parameters"]["follow_redirects"] = False

    async def _court_html(self, url):
        response = await self.request["session"].get(
            url,
            headers=self.request["headers"],
            timeout=22,
            follow_redirects=False,
        )
        response.raise_for_status()
        if (
            str(response.url) != url
            or "text/html" not in response.headers.get("content-type", "")
            or len(response.content) > 1_000_000
        ):
            raise ValueError("Unexpected public court HTML response")
        return get_html_parsed_text(response.text)

    def _register_rows(self, page):
        tables = page.xpath("//table[thead/tr/th[contains(., 'Posting Date')]]")
        if len(tables) != 1:
            raise ValueError("Could not identify the public docket register")
        for row in tables[0].xpath("./tbody/tr"):
            cells = row.xpath("./td")
            if len(cells) != 4:
                raise ValueError("Malformed row in public docket register")
            title = " ".join(cells[3].text_content().split())
            if not self.judicial_title.match(title):
                continue
            posted, filed = (
                datetime.strptime(
                    " ".join(cell.text_content().split()), "%B %d, %Y"
                ).date()
                for cell in cells[:2]
            )
            docket = cells[2].text_content().strip().upper()
            links = cells[3].xpath("./a/@href")
            detail_url = urljoin(self.base_url, links[0]) if len(links) == 1 else ""
            if (
                not self.docket_pattern.fullmatch(docket)
                or not filed <= posted <= date.today()
                or not re.fullmatch(
                    re.escape(self.base_url) + r"/opinions/[a-z0-9-]+", detail_url
                )
            ):
                raise ValueError("Judicial register entry has inconsistent metadata")
            yield title, filed, docket, detail_url

    def _opinion_pdf(self, detail, title, filed, docket):
        if " ".join(detail.xpath("string(//main//h1)").split()) != title:
            raise ValueError("Decision title disagrees with its register entry")
        detail_text = " ".join(detail.xpath("string(//main)").split())
        display_date = filed.strftime("%B %d, %Y")
        matches_date = display_date in detail_text or display_date.replace(
            " 0", " "
        ) in detail_text
        if not matches_date or docket not in detail_text.upper():
            raise ValueError(
                "Decision case number or filing date disagrees with the register"
            )
        urls = {
            urljoin(self.base_url, href)
            for href in detail.xpath("//main//a/@href")
            if href.lower().endswith(".pdf")
        }
        if len(urls) != 1:
            raise ValueError("The decision page has no unique PDF")
        pdf = urls.pop()
        if not re.fullmatch(
            re.escape(self.base_url)
            + r"/sites/cst/atrc/files/documents/(?:[A-Za-z0-9._-]|%[0-9A-Fa-f]{2})+\.pdf",
            pdf,
        ) or any(value in pdf.casefold() for value in ("%2f", "%5c", "%2e")):
            raise ValueError("The decision page points outside the court's document repository")
        return pdf

    @override
    async def _process_html(self):
        page = self.html
        seen_pages = {self.url}
        seen_details = set()
        seen_pdfs = set()
        while True:
            for title, filed, docket, detail_url in self._register_rows(page):
                if detail_url in seen_details:
                    raise ValueError("A judicial register entry appeared twice")
                seen_details.add(detail_url)
                detail = await self._court_html(detail_url)
                pdf = self._opinion_pdf(detail, title, filed, docket)
                if pdf in seen_pdfs:
                    raise ValueError(
                        "Multiple register entries point to the same court PDF"
                    )
                seen_pdfs.add(pdf)
                self.cases.append(
                    {
                        "name": f"In re {docket}",
                        "date": filed.isoformat(),
                        "docket": docket,
                        "summary": title,
                        "url": pdf,
                    }
                )
            links = page.xpath(
                "//nav[@aria-label='Pagination']//a[@rel='next' or "
                "contains(@class,'usa-pagination__next-page')]/@href"
            )
            if not links:
                break
            next_url = urljoin(self.url, links[0])
            if (
                len(links) != 1
                or not re.fullmatch(re.escape(self.url) + r"\?page=[1-9]\d*", next_url)
                or next_url in seen_pages
                or len(seen_pages) >= 80
            ):
                raise ValueError("The court's register pager is invalid or incomplete")
            seen_pages.add(next_url)
            page = await self._court_html(next_url)
