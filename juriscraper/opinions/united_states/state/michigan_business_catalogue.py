"""The unfiltered Michigan judiciary Business Court opinion catalogue."""

import asyncio
from collections import Counter, defaultdict
from datetime import date, datetime
import json
import re
from math import ceil
from time import monotonic
from urllib.parse import quote, unquote, urlencode, urlsplit
from zoneinfo import ZoneInfo

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state.michigan_business_identity import (
    CIRCUITS,
    MAX_CATALOGUE_LAG_DAYS,
    docket_keys,
    expected_docket_keys,
    filename_identity,
    identify_original,
)
from juriscraper.PublisherOriginalSite import PublisherOriginalSite

ORIGIN = "https://www.courts.michigan.gov"
ENDPOINT = f"{ORIGIN}/api/BusinessCourtSearch/SearchBusinessCourtDocuments"
DETROIT = ZoneInfo("America/Detroit")
PDF_PATH = re.compile(
    r"/(?:[0-9a-f]{6}/)?siteassets/(?P<directory>business-court-opinions"
    r"|forms/scao-approved/recent-revisions|case-documents/uploads/opinions/final/coa)/[^/\\]+\.pdf",
    re.I,
)
MAX_PAGES = 3000


def document_url(path):
    if not isinstance(path, str) or not path.startswith("/"):
        return None
    parts = urlsplit(path)
    decoded = unquote(parts.path, errors="strict")
    match = PDF_PATH.fullmatch(decoded)
    if (
        parts.scheme or parts.netloc or parts.query or parts.fragment
        or not match
        or any(ord(char) < 32 or ord(char) == 127 for char in decoded)
    ):
        return None
    if match["directory"].lower() != "business-court-opinions":
        circuit, docket = filename_identity(decoded)
        if not circuit or docket is None:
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
    circuit, _ = filename_identity(url) if url else (None, None)
    return {
        "url": url,
        "circuit": circuit,
        "catalogue_date": filed,
        "docket": raw.get("caseNumber"),
        "name": raw.get("caseName"),
        "title": raw.get("title"),
        "publisher_path": raw.get("url"),
    }


def partition_catalogue(rows):
    """Account for each listed row before passing URL-unique batches to the writer."""
    url_counts = Counter(row["url"] for row in rows if row["url"])
    circuits = defaultdict(list)
    holds = []
    for row in rows:
        circuit, url = row["circuit"], row["url"]
        if not url:
            reason = "unverified_locator"
        elif url_counts[url] != 1:
            reason = "shared_locator"
        elif circuit not in CIRCUITS:
            reason = "unresolved_circuit"
        elif not isinstance(row["catalogue_date"], date):
            reason = "missing_listing_date"
        elif not isinstance(row["name"], str) or not row["name"].strip():
            reason = "missing_caption"
        elif row["docket"] is not None and not isinstance(row["docket"], str):
            reason = "malformed_listing_docket"
        else:
            circuits[circuit].append(row)
            continue
        holds.append((reason, row))
    return dict(circuits), holds


class Site(PublisherOriginalSite):
    """Read a statewide source snapshot without filtering out untagged rows."""

    archive_name = "Michigan Business Court"
    origin = ORIGIN
    catalogue = ENDPOINT
    pdf_path = re.compile(PDF_PATH.pattern.removeprefix("/"), PDF_PATH.flags)
    catalogue_circuits = tuple(sorted(CIRCUITS))
    publisher_match_raw_docket = True
    publisher_checkpoint_listing_lag_days = MAX_CATALOGUE_LAG_DAYS

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.court_id = f"{__package__}.micirct_business_catalogue"
        self.request["headers"]["Accept"] = "application/json"
        self._listings = {}

    @staticmethod
    def circuit_source_id(circuit):
        return f"{__package__}.micirct{circuit}_business_catalogue"

    async def bind_circuit(self, circuit, rows):
        """Expose a batch from partition_catalogue via the native Site interface."""
        if (
            not rows or circuit not in CIRCUITS
            or any(row["circuit"] != circuit for row in rows)
        ):
            raise ValueError("Michigan native batch needs one verified circuit hint")
        listings = {row["url"]: row for row in rows}
        if len(listings) != len(rows):
            raise ValueError("Michigan native batch requires distinct original locators")
        if not all(self.archive_contains_url(url) for url in listings):
            raise ValueError("Michigan native batch contains an unverified locator")
        self._listings = listings
        self.court_id = self.circuit_source_id(circuit)
        self.url = ENDPOINT
        self.cases = [
            {"url": row["url"], "date": row["catalogue_date"],
             "name": row["name"], "docket": row["docket"] or ""}
            for row in rows
        ]
        self.downloader_executed = True
        return await super().parse()

    def identify_publisher_document(self, item, text):
        row = self._listings.get(item["download_urls"])
        if row is None or row["catalogue_date"] != item["case_dates"]:
            raise InvalidDocumentError("Michigan original does not match the bound catalogue row")
        identity = identify_original(row, text)
        if not self.court_id.endswith(f".{identity.court_id}_business_catalogue"):
            raise InvalidDocumentError("Michigan original does not match the bound circuit")
        return identity.docket, identity.filed

    @staticmethod
    def publisher_docket_family(docket):
        """Find candidate native aliases without changing the original docket."""
        keys = docket_keys(docket)
        if not keys:
            raise InvalidDocumentError("Michigan original has no complete docket tokens")
        separator = r"[[:space:]_–-]+"
        numbers = [
            rf"(?:19|20)?{year}{separator}0*{serial}{separator}{kind}"
            for year, serial, kind in sorted(keys)
        ]
        return rf"(^|[^[:alnum:]])(?:{'|'.join(numbers)})($|[^[:alnum:]])"

    def publisher_checkpoint_matches(self, url, docket, filed):
        row = self._listings.get(url)
        if (
            row is None
            or not isinstance(filed, date)
            or not 0 <= (row["catalogue_date"] - filed).days <= MAX_CATALOGUE_LAG_DAYS
        ):
            return False
        _, file_docket = filename_identity(row["publisher_path"])
        try:
            expected = expected_docket_keys(row["docket"], file_docket)
        except InvalidDocumentError:
            return False
        return bool(expected and expected == docket_keys(docket))

    def publisher_checkpoint_matches_consolidated_source(self, url, docket, filed, text):
        """Recheck the printed caption when a consolidated decision has extra dockets."""
        row = self._listings.get(url)
        if row is None:
            return False
        try:
            original = identify_original(row, text)
        except InvalidDocumentError:
            return False
        numbers = docket_keys(docket)
        return (
            len(numbers) > 1
            and docket_keys(original.docket) == numbers
            and original.filed == filed
            and self.court_id == self.circuit_source_id(row["circuit"])
            and original.court_id == f"micirct{row['circuit']}"
        )

    def archive_contains_url(self, url):
        return isinstance(url, str) and url.startswith(ORIGIN + "/") and document_url(url[len(ORIGIN):]) == url

    async def read_page(self, number, *, sort="Newest", court=None):
        query = {"page": number, "sortOrder": sort}
        if court is not None:
            query["court"] = court
        self.url = f"{ENDPOINT}?{urlencode(query)}"
        await asyncio.sleep(max(0, self.next_request - monotonic()))
        return await self._download()

    @staticmethod
    def validate_page(payload, number, expected=None, *, sort="Newest"):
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
            or payload.get("selectedSortOption") != sort
            or payload.get("resultCount") != count
            or not isinstance(items, list)
            or len(items) != count
        ):
            raise ValueError("Michigan catalogue did not return the complete requested page")
        return inventory, items

    @staticmethod
    def court_facet(payload):
        return next(
            (facet for facet in payload.get("facets", ())
             if facet.get("queryStringKey") == "court"),
            {},
        )

    async def read_court_day(self, court, day):
        """Read only the pages that bound a day in one published court facet."""
        pages = {}
        inventory = None

        async def dates_on_page(number):
            nonlocal inventory
            if number not in pages:
                payload = await self.read_page(number, court=court)
                if self.court_facet(payload).get("selectedFacets") != [court]:
                    raise ValueError("Michigan catalogue did not apply its court facet")
                inventory, items = self.validate_page(payload, number, inventory)
                dated = [(filed, row) for row in items
                         if (filed := listed_date(row.get("pleadingOrderDate"))) is not None]
                dates = [filed for filed, _ in dated]
                if dates != sorted(dates, reverse=True):
                    raise ValueError("Michigan court facet returned an out-of-order page")
                pages[number] = dated
            return pages[number]

        await dates_on_page(1)
        _, _, total_pages = inventory
        left, right = 1, total_pages
        while left <= right:
            number = (left + right) // 2
            dated = await dates_on_page(number)
            if not dated or day > dated[0][0]:
                right = number - 1
            elif day < dated[-1][0]:
                left = number + 1
            else:
                break
        else:
            return []

        selected = [row for filed, row in dated if filed == day]
        for step, edge in ((-1, 0), (1, -1)):
            edge_dates = dated
            neighbour = number + step
            while 1 <= neighbour <= total_pages and edge_dates[edge][0] == day:
                edge_dates = await dates_on_page(neighbour)
                if not edge_dates:
                    break
                selected.extend(row for filed, row in edge_dates if filed == day)
                neighbour += step
        return selected

    async def reconcile_date_ties(self, rows, inventory, court_facets=()):
        """Recover date ties split across page boundaries using the reverse sort.

        The API sorts by date alone. A tied record can appear at both sides of
        a boundary while another record with that date is absent. Do not
        certify the collection unless each affected date has its full count
        of distinct source rows.
        """
        total, size, pages = inventory
        by_date = defaultdict(list)
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                raise ValueError("Michigan catalogue has a non-object listing")
            by_date[listed_date(row.get("pleadingOrderDate"))].append((index, row))

        def identity(row):
            return json.dumps(row, sort_keys=True, separators=(",", ":"))

        duplicates = {}
        reverse_pages = set()
        for day, dated_rows in by_date.items():
            unique = {identity(row): row for _, row in dated_rows}
            if len(unique) == len(dated_rows):
                continue
            if day is None:
                raise ValueError("Michigan catalogue repeated an undated row")
            duplicates[day] = unique
            earliest, latest = dated_rows[0][0], dated_rows[-1][0]
            reverse_start = (total - 1 - latest) // size + 1
            reverse_end = (total - 1 - earliest) // size + 1
            reverse_pages.update(range(max(1, reverse_start - 1), min(pages, reverse_end + 1) + 1))

        if not duplicates:
            return rows
        for number in sorted(reverse_pages):
            payload = await self.read_page(number, sort="Oldest")
            _, items = self.validate_page(payload, number, inventory, sort="Oldest")
            for row in items:
                if not isinstance(row, dict):
                    raise ValueError("Michigan catalogue has a non-object reverse listing")
                day = listed_date(row.get("pleadingOrderDate"))
                if day in duplicates:
                    duplicates[day][identity(row)] = row

        reconciled = list(rows)
        for day, recovered in duplicates.items():
            positions = by_date[day]
            if len(recovered) < len(positions):
                circuits = {filename_identity(row.get("url"))[0] for row in recovered.values()}

                def facet_order(label):
                    code = re.search(r"\bC0?([0-9]{1,2})\s*$", label)
                    return (code is None or int(code[1]) not in circuits, label)

                for court in sorted(set(court_facets), key=facet_order):
                    for row in await self.read_court_day(court, day):
                        recovered[identity(row)] = row
                    if len(recovered) >= len(positions):
                        break
            if len(recovered) != len(positions):
                raise ValueError(f"Michigan catalogue date {day} has unresolved page ties")
            for (index, _), replacement in zip(positions, recovered.values(), strict=True):
                reconciled[index] = replacement
        return reconciled

    async def collect(self):
        first_payload = await self.read_page(1)
        inventory, first = self.validate_page(first_payload, 1)
        total, _, pages = inventory
        raw = list(first)
        last = first
        for number in range(2, pages + 1):
            _, last = self.validate_page(await self.read_page(number), number, inventory)
            raw.extend(last)

        court_facets = self.court_facet(first_payload).get("facets", ())
        raw = await self.reconcile_date_ties(raw, inventory, court_facets)
        boundaries = [(1, first)]
        if pages > 1:
            boundaries.append((pages, last))
        for number, observed in boundaries:
            _, replayed = self.validate_page(await self.read_page(number), number, inventory)
            if replayed != observed:
                raise ValueError("Michigan catalogue boundary moved during enumeration")

        rows = [catalogue_row(item) for item in raw]
        dates = [row["catalogue_date"] for row in rows if row["catalogue_date"] is not None]
        if len(rows) != total or dates != sorted(dates, reverse=True):
            raise ValueError("Michigan catalogue has missing or out-of-order postings")
        return rows
