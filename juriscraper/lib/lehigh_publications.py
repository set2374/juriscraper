"""Discover Lehigh County's public keyword matches by posting date."""

import asyncio
import re
from datetime import date, datetime
from time import monotonic
from urllib.parse import urljoin

from juriscraper.PublisherOriginalSite import PublisherOriginalSite

QUERY = "COURT OR OPINION OR ORDER"
PAGE_SIZE = 50
MAX_PAGES = 8
MAX_WINDOW_DAYS = 90
MAX_HTML_BYTES = 2_000_000
SORT = r"sorted by posting date - most recent first[.]"
ALL_MATCHES = re.compile(rf"Displaying all ([0-9,]+) matches, {SORT}")
PAGE_MATCHES = re.compile(rf"Displaying matches ([0-9,]+) to ([0-9,]+) of ([0-9,]+) documents found, {SORT}")


def collapse(node):
    return " ".join(node.text_content().split())


def field(row, label):
    labels = row.xpath(".//strong[normalize-space()=$label]", label=f"{label}:")
    if len(labels) != 1:
        raise ValueError(f"Missing or ambiguous Lehigh {label} field")
    return collapse(labels[0].getparent()).removeprefix(f"{label}:").strip()


class LehighPublications(PublisherOriginalSite):
    """List public PDF candidates for independent qualification before intake."""

    archive_name = "Lehigh"
    origin = "https://www.lccpa.org"
    catalogue = f"{origin}/opinions/LCCPA-Opinions/"
    pdf_path = re.compile(r"opinions/PDFs/OPS[0-9]{2}/LCCPA_OP_[0-9]+[.]pdf\Z")

    def checked_document(self, response, body=None):
        self.require_publisher_response(response)
        payload = response.content if body is None else body
        if (
            response.status_code != 200
            or response.headers.get("content-type", "").split(";", 1)[0].strip() != "text/html"
            or len(payload) > MAX_HTML_BYTES
        ):
            raise ValueError("Unexpected Lehigh opinion search response")
        document = self._make_html_tree(payload.decode(response.encoding or "utf-8"))
        if len(document.xpath('//form[@id="mainSearchForm"]')) != 1:
            raise ValueError("Lehigh opinion search form is missing")
        return document

    async def search_page(self, session, start, end, offset):
        await asyncio.sleep(max(0, self.next_request - monotonic()))
        fields = {
            "SessionID": session,
            "startingmatch": str(offset),
            "ui_expand_advanced": "1",
            "form_searchterms": QUERY,
            "form_numbresults": str(PAGE_SIZE),
            "ui_date_type": "posting",
            "ui_timeframe": "RANGE",
            "ui_range_start": start.isoformat(),
            "ui_range_end": end.isoformat(),
            "form_sortorder": "5",
            "Opinion_Search_DoAdvanced": "",
        }
        try:
            async with self.request["session"].stream(
                "POST", self.catalogue, data=fields, headers=self.request["headers"], timeout=20
            ) as response:
                self.require_publisher_response(response)
                if response.status_code != 200:
                    raise ValueError(f"Lehigh opinion search returned HTTP {response.status_code}")
                body = bytearray()
                async for chunk in response.aiter_bytes(65_536):
                    body.extend(chunk)
                    if len(body) > MAX_HTML_BYTES:
                        raise ValueError("Lehigh opinion search exceeded the response size bound")
                # The form token is transient. Do not send the request data to the normal POST logger.
                return self.checked_document(response, body)
        finally:
            self.next_request = monotonic() + self.request_delay

    def read_page(self, document, start, end, offset):
        container = document.xpath('//div[contains(concat(" ", normalize-space(@class), " "), " opinion-system-container ")]')
        if len(container) != 1:
            raise ValueError("Lehigh opinion search results are missing")
        section = container[0]
        criteria = {collapse(badge) for badge in section.xpath('.//span[contains(@class,"badge bg-white")]')}
        if criteria != {f"Body or Caption Contains: {QUERY}", f"Posting Date: {start} to {end}"}:
            raise ValueError("Lehigh opinion search criteria did not round trip")
        messages = section.xpath('.//div[contains(@class,"border shadow-sm p-3 fw-bold text-secondary w-100")]')
        if len(messages) != 1:
            raise ValueError("Lehigh opinion search count is missing")
        message = collapse(messages[0])
        if match := ALL_MATCHES.fullmatch(message):
            total = int(match[1].replace(",", ""))
            first, last = 1, total
        elif match := PAGE_MATCHES.fullmatch(message):
            first, last, total = (int(value.replace(",", "")) for value in match.groups())
        elif offset == 0 and message == "One matching document found.":
            first = last = total = 1
        elif offset == 0 and message.startswith("No matches found."):
            first, last, total = 1, 0, 0
        else:
            raise ValueError("Lehigh opinion search count is unrecognized")

        links = section.xpath('.//a[contains(concat(" ", normalize-space(@class), " "), " opinion-title-link ")]')
        if first != offset + 1 or last != min(offset + PAGE_SIZE, total) or len(links) != last - offset:
            raise ValueError("Lehigh opinion search page does not match its reported range")
        rows = []
        for link in links:
            address = urljoin(self.origin, link.get("href") or "")
            if not self.archive_contains_url(address):
                raise ValueError("Lehigh opinion search links outside the public PDF archive")
            group = link.xpath('ancestor::div[contains(@class,"list-group-item")][1]')
            if len(group) != 1:
                raise ValueError("Lehigh opinion search row is malformed")
            row = group[0]
            posted = datetime.strptime(field(row, "Posted"), "%b %d, %Y").date()
            filed = datetime.strptime(field(row, "Filed"), "%b %d, %Y").date()
            if not start <= posted <= end or filed > posted:
                raise ValueError("Lehigh opinion dates conflict with the posting window")
            rows.append({
                "url": address,
                "name": collapse(link),
                "docket": field(row, "Docket"),
                "judge": field(row, "Judge"),
                "date": filed,
                "posted": posted,
            })
        return total, rows

    async def discover(self, start: date, end: date):
        await super()._download()
        return await self.discover_pages(start, end)

    async def discover_pages(self, start: date, end: date):
        if not 0 <= (end - start).days < MAX_WINDOW_DAYS:
            raise ValueError("Lehigh posting window must span 1 to 90 days")
        document = self.checked_document(self.request["response"])
        rows = {}
        expected = None
        for _ in range(MAX_PAGES):
            tokens = document.xpath('//form[@id="mainSearchForm"]/input[@name="SessionID"]/@value')
            if len(tokens) != 1 or not tokens[0]:
                raise ValueError("Lehigh opinion search session is missing")
            document = await self.search_page(tokens[0], start, end, len(rows))
            total, page_rows = self.read_page(document, start, end, len(rows))
            if expected is not None and expected != total:
                raise ValueError("Lehigh opinion search count changed during pagination")
            expected = total
            for row in page_rows:
                if row["url"] in rows:
                    raise ValueError("Lehigh opinion search repeated a result during pagination")
                rows[row["url"]] = row
            if len(rows) == total:
                return list(rows.values())
        raise ValueError("Lehigh opinion search exceeded the page bound")
