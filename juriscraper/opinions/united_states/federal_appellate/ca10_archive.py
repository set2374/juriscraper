"""Tenth Circuit opinions from the court's public dated search."""

import re
from datetime import datetime, timedelta
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from zoneinfo import ZoneInfo

from typing_extensions import override

from juriscraper.OpinionSiteLinear import OpinionSiteLinear

ARCHIVE = "https://www.ca10.uscourts.gov/opinion/search"
MIN_DATE = "field_opinion_date_value[min][date]"
MAX_DATE = "field_opinion_date_value[max][date]"
OPINION_PDF = re.compile(
    r"https://www\.ca10\.uscourts\.gov/sites/ca10/files/opinions/[0-9]+\.pdf"
)
MAX_PAGES = 12


class Site(OpinionSiteLinear):
    # A run of already-held decisions must not hide later rows in the archive.
    recheck_all_published_documents = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.court_id = self.__module__
        today = datetime.now(ZoneInfo("America/Denver")).date()
        self.first_date = today - timedelta(days=7)
        self.last_date = today - timedelta(days=1)
        self.date_filters = {
            MIN_DATE: self.first_date.strftime("%m/%d/%Y"),
            MAX_DATE: self.last_date.strftime("%m/%d/%Y"),
        }
        self.url = f"{ARCHIVE}?{urlencode(self.date_filters)}"
        self.status = "Unknown"

    @override
    async def _process_html(self) -> None:
        first_url = self.url
        page = self.html
        cases = {}
        try:
            for number in range(MAX_PAGES):
                views = [
                    node
                    for node in page.find_class("view-opinions")
                    if "view-display-id-page_1" in node.classes
                ]
                if len(views) != 1:
                    raise ValueError("Missing unique Tenth Circuit archive view")
                view = views[0]
                pager = view.find_class("pager__item--current")
                if (pager or number) and (
                    len(pager) != 1
                    or pager[0].text_content().strip() != str(number + 1)
                ):
                    raise ValueError("Unexpected Tenth Circuit archive page")

                rows = view.xpath(".//div[@class='view-content']//tbody/tr")
                if not rows:
                    empty = view.find_class("view-empty")
                    if (
                        number == 0
                        and not pager
                        and len(empty) == 1
                        and " ".join(empty[0].text_content().split())
                        == "No results matched your query. Search Opinions"
                    ):
                        break
                    raise ValueError("Unrecognized empty Tenth Circuit archive")

                for row in rows:
                    case = self._opinion(row)
                    if case["url"] in cases:
                        raise ValueError("Repeated PDF in Tenth Circuit archive")
                    cases[case["url"]] = case

                next_items = view.find_class("pager__item--next")
                if not next_items:
                    if view.find_class("pager__item--last"):
                        raise ValueError("Missing next Tenth Circuit archive page")
                    break
                links = next_items[0].xpath("./a/@href")
                if len(next_items) != 1 or len(links) != 1:
                    raise ValueError("Ambiguous Tenth Circuit archive pagination")
                if number + 1 == MAX_PAGES:
                    raise ValueError("Tenth Circuit archive exceeded page limit")
                self.url = urljoin(ARCHIVE, links[0])
                parsed = urlsplit(self.url)
                expected = {
                    key: [value]
                    for key, value in self.date_filters.items()
                }
                expected["page"] = [str(number + 1)]
                if (
                    parsed._replace(query="", fragment="").geturl() != ARCHIVE
                    or parsed.fragment
                    or parse_qs(parsed.query, keep_blank_values=True) != expected
                ):
                    raise ValueError(
                        "Tenth Circuit archive pagination changed scope"
                    )
                page = await self._download()
        finally:
            self.url = first_url
        self.cases = list(cases.values())

    def _opinion(self, row):
        docket = row.find_class("views-field-field-opinion-casenumber")
        titles = row.find_class("views-field-field-opinion-case-title")
        dates = row.find_class("views-field-field-opinion-date")
        lower_courts = row.find_class("views-field-field-opinion-origin-court")
        documents = row.find_class("views-field-title")
        if any(
            len(fields) != 1
            for fields in (docket, titles, dates, lower_courts, documents)
        ):
            raise ValueError("Invalid Tenth Circuit archive row")

        # The court displays secondary dockets as child elements of the cell.
        primary_docket = (docket[0].text or "").strip()
        name = titles[0].text_content().strip()
        filed = datetime.strptime(
            dates[0].text_content().strip(), "%m/%d/%Y"
        ).date()
        urls = documents[0].xpath("./a/@href")
        if (
            not primary_docket
            or not name
            or not self.first_date <= filed <= self.last_date
            or len(urls) != 1
            or not OPINION_PDF.fullmatch(urls[0])
        ):
            raise ValueError("Invalid Tenth Circuit archive decision")
        return {
            "docket": primary_docket,
            "name": name,
            "date": filed.isoformat(),
            "lower_court": lower_courts[0].text_content().strip(),
            "url": urls[0],
        }
