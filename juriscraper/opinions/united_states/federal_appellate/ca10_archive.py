"""Tenth Circuit opinions from the court's public dated search."""

import asyncio
import re
from datetime import datetime, timedelta
from time import monotonic
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from urllib.robotparser import RobotFileParser
from zoneinfo import ZoneInfo

from typing_extensions import override

from juriscraper.OpinionSiteLinear import OpinionSiteLinear

ARCHIVE_HOST = "www.ca10.uscourts.gov"
ORIGIN = f"https://{ARCHIVE_HOST}"
ARCHIVE = f"{ORIGIN}/opinion/search"
ROBOTS = f"{ORIGIN}/robots.txt"
DEFAULT_CRAWL_DELAY = 10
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
        self._policy = None
        self._request_interval = DEFAULT_CRAWL_DELAY
        self._next_request_at = 0.0
        self._request_lock = asyncio.Lock()

    @override
    async def _download(self, request_dict=None):
        if self._policy is None and not self.test_mode_enabled():
            await self._load_publisher_policy()
        return await super()._download(request_dict)

    async def _load_publisher_policy(self):
        client = self.request["session"]
        # The RSS source may have contacted the same court earlier in the sweep.
        await asyncio.sleep(DEFAULT_CRAWL_DELAY)
        requested_at = monotonic()
        response = await client.get(
            ROBOTS,
            headers=self.request["headers"],
            follow_redirects=False,
            timeout=15,
        )
        await self._require_public_response(response)
        policy = RobotFileParser(ROBOTS)
        if response.status_code in (404, 410):
            if re.search(r"captcha|access denied", response.text, re.I):
                raise ValueError("The Tenth Circuit publisher declined collection")
            policy.parse([])
        else:
            response.raise_for_status()
            if len(response.content) > 100_000 or not re.search(
                r"(?im)^\s*user-agent:", response.text,
            ):
                raise ValueError("The Tenth Circuit robots policy is indeterminate")
            policy.parse(response.text.splitlines())
        delays = [
            delay
            for agent in (self.user_agent, "CourtListener")
            if (delay := policy.crawl_delay(agent)) is not None
        ]
        self._request_interval = max(delays, default=DEFAULT_CRAWL_DELAY)
        self._next_request_at = requested_at + self._request_interval
        self._policy = policy
        client.event_hooks["request"].append(self._space_publisher_request)
        client.event_hooks["response"].append(self._require_public_response)

    async def _space_publisher_request(self, request):
        url = str(request.url)
        agent = request.headers.get("User-Agent", self.user_agent)
        if (
            (request.url.scheme, request.url.host, request.url.port)
            != ("https", ARCHIVE_HOST, None)
            or not self._policy.can_fetch(agent, url)
        ):
            raise ValueError("The Tenth Circuit robots policy excludes this request")
        async with self._request_lock:
            await asyncio.sleep(max(0, self._next_request_at - monotonic()))
            self._next_request_at = monotonic() + self._request_interval

    @staticmethod
    async def _require_public_response(response):
        if response.status_code in (401, 403, 429) or any(
            name in response.headers
            for name in ("retry-after", "cf-mitigated", "x-amzn-waf-action")
        ):
            raise ValueError("The Tenth Circuit publisher declined collection")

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
