"""The unfiltered Michigan judiciary Business Court opinion catalogue."""

import asyncio
import re
from datetime import datetime
from math import ceil
from time import monotonic
from urllib.parse import quote, unquote, urlencode, urlsplit
from zoneinfo import ZoneInfo

from juriscraper.PublisherOriginalSite import PublisherOriginalSite

ORIGIN = "https://www.courts.michigan.gov"
ENDPOINT = f"{ORIGIN}/api/BusinessCourtSearch/SearchBusinessCourtDocuments"
DETROIT = ZoneInfo("America/Detroit")
PDF_PATH = re.compile(
    r"/(?:[0-9a-f]{6}/)?siteassets/business-court-opinions/[^/\\]+\.pdf",
    re.I,
)
CIRCUIT_PREFIX = re.compile(r"c-?([0-9]{2})-", re.I)
MAX_PAGES = 3000


def document_url(path):
    if not isinstance(path, str) or not path.startswith("/"):
        return None
    parts = urlsplit(path)
    decoded = unquote(parts.path, errors="strict")
    if (
        parts.scheme or parts.netloc or parts.query or parts.fragment
        or not PDF_PATH.fullmatch(decoded)
        or any(ord(char) < 32 or ord(char) == 127 for char in decoded)
    ):
        return None
    return f"{ORIGIN}{quote(decoded, safe='/,')}"


def listed_date(value):
    if value is None:
        return None
    when = datetime.fromisoformat(value)
    if when.utcoffset() is None:
        raise ValueError("Michigan catalogue date has no timezone")
    return when.astimezone(DETROIT).date()


def catalogue_row(raw):
    if not isinstance(raw, dict):
        raise ValueError("Michigan catalogue has a non-object listing")
    filed = listed_date(raw.get("pleadingOrderDate"))
    url = document_url(raw.get("url"))
    filename = unquote(url).rsplit("/", 1)[-1] if url else ""
    match = CIRCUIT_PREFIX.match(filename)
    circuit = int(match[1]) if match else None
    if circuit is not None and not 1 <= circuit <= 57:
        circuit = None
    return {
        "url": url,
        "circuit": circuit,
        "catalogue_date": filed,
        "docket": raw.get("caseNumber"),
        "name": raw.get("caseName"),
        "title": raw.get("title"),
        "publisher_path": raw.get("url"),
    }


class Site(PublisherOriginalSite):
    """Read a statewide source snapshot without filtering out untagged rows."""

    archive_name = "Michigan Business Court"
    origin = ORIGIN
    catalogue = ENDPOINT
    pdf_path = re.compile(PDF_PATH.pattern.removeprefix("/"), PDF_PATH.flags)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.request["headers"]["Accept"] = "application/json"

    async def read_page(self, number):
        self.url = f"{ENDPOINT}?{urlencode({'page': number, 'sortOrder': 'Newest'})}"
        await asyncio.sleep(max(0, self.next_request - monotonic()))
        return await self._download()

    @staticmethod
    def validate_page(payload, number, expected=None):
        if not isinstance(payload, dict):
            raise ValueError("Michigan catalogue did not return a JSON object")
        total, size, pages = (payload.get(key) for key in ("totalResults", "pageSize", "totalPages"))
        if (
            any(type(value) is not int for value in (total, size, pages))
            or total < 1 or size < 1 or pages != ceil(total / size)
            or not number <= pages <= MAX_PAGES
        ):
            raise ValueError("Michigan catalogue paging metadata is inconsistent")
        inventory = total, size, pages
        if expected is not None and inventory != expected:
            raise ValueError("Michigan catalogue changed during enumeration")
        # The public results screen paginates with totalPages. The option
        # hasMoreResults can be false on every page of a nonempty result.
        items = payload.get("searchItems")
        count = min(size, total - (number - 1) * size)
        if (
            payload.get("currentPage") != number
            or payload.get("selectedSortOption") != "Newest"
            or payload.get("resultCount") != count
            or not isinstance(items, list)
            or len(items) != count
        ):
            raise ValueError("Michigan catalogue did not return the complete requested page")
        return inventory, items

    async def collect(self):
        inventory, first = self.validate_page(await self.read_page(1), 1)
        total, _, pages = inventory
        raw = list(first)
        last = first
        for number in range(2, pages + 1):
            _, last = self.validate_page(await self.read_page(number), number, inventory)
            raw.extend(last)

        for number, observed in ((1, first), (pages, last)) if pages > 1 else ((1, first),):
            _, replayed = self.validate_page(await self.read_page(number), number, inventory)
            if replayed != observed:
                raise ValueError("Michigan catalogue boundary moved during enumeration")

        rows = [catalogue_row(item) for item in raw]
        dates = [row["catalogue_date"] for row in rows if row["catalogue_date"] is not None]
        if len(rows) != total or dates != sorted(dates, reverse=True):
            raise ValueError("Michigan catalogue has missing or out-of-order postings")
        return rows
