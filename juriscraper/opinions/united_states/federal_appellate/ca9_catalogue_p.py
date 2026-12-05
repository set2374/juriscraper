"""Recent published Ninth Circuit decisions from the court's public paginator."""

import asyncio
import re
from datetime import datetime, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from typing_extensions import override

from juriscraper.lib.string_utils import titlecase
from juriscraper.opinions.united_states.federal_appellate import ca9_p

MAX_PAGES = 16
DAYS_OF_OVERLAP = 7
PDF_URL = re.compile(
    r"https://cdn\.ca9\.uscourts\.gov/datastore/(?P<stream>opinions|memoranda)/"
    r"(?P<date>[0-9]{4}/[0-9]{2}/[0-9]{2})/"
    r"(?P<docket>[0-9]{2}-[0-9]+)(?:_[A-Za-z0-9_-]+)?\.pdf"
)


class Site(ca9_p.Site):
    stream = "opinions"
    catalogue = "https://f5jwsmd7tb.execute-api.us-west-2.amazonaws.com/dev/opinions"
    publication_status = "Published"
    recheck_all_published_documents = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.url = self.catalogue
        self.status = self.publication_status
        self.should_have_results = False
        today = datetime.now(ZoneInfo("America/Los_Angeles")).date()
        self.cutoff = today - timedelta(days=DAYS_OF_OVERLAP)
        self.today = today

    @override
    async def _download(self, request_dict=None):
        page = await super()._download(request_dict)
        response = self.request["response"]
        if (
            str(response.url) != self.url
            or response.history
            or response.headers.get("retry-after")
            or response.headers.get("cf-mitigated")
            or response.headers.get("x-amzn-waf-action")
            or not isinstance(page, dict)
        ):
            raise ValueError("Ninth Circuit catalogue returned an unverified response")
        return page

    @override
    async def _process_html(self):
        page = self.html
        seen_cursors = set()
        seen_urls = set()
        older_pages = 0

        try:
            for page_index in range(MAX_PAGES):
                rows, pagination = self._page(page, page_index)
                dates = []
                for row in rows:
                    case, filed = self._decision(row)
                    if case["url"] in seen_urls:
                        raise ValueError("Ninth Circuit catalogue repeated a PDF URL")
                    seen_urls.add(case["url"])
                    dates.append(filed)
                    if self.cutoff <= filed <= self.today:
                        self.cases.append(case)
                if not pagination["has_next"]:
                    return
                if not dates:
                    raise ValueError("Empty continuation in Ninth Circuit catalogue")
                older_pages = older_pages + 1 if max(dates) < self.cutoff else 0
                if older_pages == 2:
                    return
                cursor = pagination.get("next_cursor")
                if (
                    not isinstance(cursor, str)
                    or not 0 < len(cursor) <= 4096
                    or cursor in seen_cursors
                ):
                    raise ValueError("Ninth Circuit catalogue cursor did not advance")
                seen_cursors.add(cursor)
                if page_index + 1 == MAX_PAGES:
                    raise ValueError("Ninth Circuit catalogue exceeded its page budget")
                self.url = f"{self.catalogue}?{urlencode({'cursor': cursor})}"
                await asyncio.sleep(0.3)
                page = await self._download()
        finally:
            self.url = self.catalogue

    def _page(self, page, page_index):
        rows = page.get(self.stream)
        pagination = page.get("pagination")
        if not isinstance(rows, list) or not isinstance(pagination, dict):
            raise ValueError("Ninth Circuit catalogue page has the wrong shape")
        size = pagination.get("page_size")
        if (
            type(size) is not int
            or not 1 <= size <= 100
            or len(rows) > size
            or not isinstance(pagination.get("has_next"), bool)
            or (page_index == 0 and not rows)
        ):
            raise ValueError("Ninth Circuit catalogue page cannot be conserved")
        return rows, pagination

    def _decision(self, row):
        if not isinstance(row, dict):
            raise ValueError("Ninth Circuit catalogue contains an unrecognized row")
        name, docket, url, printed_date = (
            row.get(field)
            for field in ("case_name", "case_num", "file_name", "short_date")
        )
        if any(not isinstance(field, str) or not field.strip() for field in (name, docket, url, printed_date)):
            raise ValueError("Ninth Circuit catalogue decision metadata is incomplete")
        filed = datetime.strptime(printed_date, "%m/%d/%Y").date()
        if filed < self.cutoff:
            # Older pages can use earlier URL schemas. Keep their dates for
            # cursor coverage without attempting to ingest those records.
            return {"url": url}, filed
        match = PDF_URL.fullmatch(url)
        if (
            not match
            or match["stream"] != self.stream
            or match["docket"] != docket
            or match["date"] != filed.strftime("%Y/%m/%d")
            or filed > self.today
        ):
            raise ValueError("Ninth Circuit PDF disagrees with its official catalogue")
        return {
            "url": url,
            "docket": docket,
            "name": titlecase(name),
            "date": filed.isoformat(),
            "status": self.status,
        }, filed
