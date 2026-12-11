"""The Florida Nineteenth Circuit's shared appellate opinion register."""

import asyncio
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path
from time import monotonic
from urllib.parse import unquote, urlsplit

from httpx import Headers
from lxml.html import fromstring

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.utils import read_catalogue_correction_packet
from juriscraper.PublisherOriginalSite import (
    AGENT,
    RESTRICTED_ORIGINAL_TEXT,
    PublisherOriginalSite,
)

COUNTIES = {
    "indian river": ("ind", "31"),
    "martin": ("mar", "43"),
    "okeechobee": ("oke", "47"),
    "saint lucie": ("stl", "56"),
    "st. lucie": ("stl", "56"),
    "st lucie": ("stl", "56"),
}
HEADER = re.compile(
    r"\bNINETEENTH JUDICIAL CIRCUIT(?: COURT)?[, ]+IN AND FOR "
    r"(INDIAN RIVER|MARTIN|OKEECHOBEE|(?:SAINT|ST\.?) LUCIE)[, ]+(?:COUNTY\b|FLORIDA\b)",
    re.I,
)
DOCKET = r"(20\d{2}|\d{2})[\s-]*(AP|PA|CA)[\s-]*(\d{1,6})([A-Z]?)"
LONG_DOCKET = r"(31|43|47|56)(20\d{2})[\s-]*AP[\s-]*(\d{5,6})"
DOCKET_LABEL = (
    r"(?<!County )(?<!Lower Court )\b(?:Circuit(?: Court)? )?"
    r"(?:Case (?:No\.?|Number|#)|Appeal No\.?)\s*[:.]?\s*"
)
FILED_DATE = re.compile(r"\b(?:Decision|Opinion) filed(?: on)? ([A-Za-z]+ \d{1,2}, 20\d{2})\b", re.I)
CLERK_DATE = re.compile(r"\b(?:E-Filed|Clerk File Date:)\s*(\d{1,2}/\d{1,2}/20\d{2})\b", re.I)
RETIRED = re.compile(r"\b(?:withdrawn|superseded) (?:opinion|decision)\b|\b(?:opinion|decision) (?:is |was )withdrawn\b", re.I)
WORD = re.compile(r"[a-z]{3,}")
GENERIC_CAPTION_WORDS = {
    "authority", "board", "city", "corporation", "county", "court", "department",
    "district", "florida", "inc", "llc", "state", "town", "versus", "the", "and",
    "river", "indian", "lucie", "saint", "fort", "port", "public",
}


@dataclass(frozen=True)
class ArchiveRow:
    post_id: int
    caption: str
    docket: str
    year: str
    url: str


def normalize_docket(value):
    match = re.fullmatch(DOCKET, value, re.I)
    if not match:
        return None
    year, kind, serial, suffix = match.groups()
    return year[-2:], kind.upper().replace("PA", "AP"), int(serial), suffix.upper()


class NineteenthCircuitArchive(PublisherOriginalSite):
    archive_name = "Florida Nineteenth Circuit appellate opinion register"
    origin = "https://www.circuit19.org"
    catalogue = f"{origin}/appellate-opinions/"
    rest_url = f"{origin}/wp-json/wpgb/v2/filter/?action=refresh"
    pdf_path = re.compile(r"wp-content/uploads/[^?#]+\.pdf", re.I)
    publication_scope = "selected_appellate_archive"
    audit_checkpoint_originals = True
    county: str

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.status = "Unknown"
        self.request_delay = 2
        self.verified = {}
        self.originals = {}
        self.aliases = {}
        self.reviewed_index_private_originals = {}

    def archive_contains_url(self, url):
        path = unquote(urlsplit(url).path)
        return "\\" not in path and ".." not in path.split("/") and super().archive_contains_url(url)

    def pagination_request(self):
        settings, = self.html.xpath("//script[@id='wpgb-js-extra']/text()")
        prefix = "var wpgb_settings = "
        if not settings.lstrip().startswith(prefix):
            raise ValueError("Unexpected public pagination settings")
        config, _ = json.JSONDecoder().raw_decode(settings.lstrip()[len(prefix):])
        if (
            config["restUrl"] != self.rest_url.replace("action=refresh", "action=action")
            or config["permalink"] != self.catalogue
            or config["endpoint"] != "rest_api"
            or config.get("restNonce")
            or config.get("mainQuery") != []
        ):
            raise ValueError("The public catalogue pagination contract changed")
        options, = self.html.xpath(
            "//*[@data-widget_type='loop-grid.post' and .//*[@data-elementor-type='loop-item']]/@data-options"
        )
        grid = json.loads(options)
        if grid["isMainQuery"] is not False or grid["isTemplate"] != "Elementor" or type(grid["postId"]) is not int:
            raise ValueError("Unexpected public catalogue grid")
        facets = self.html.xpath("//*[@data-grid=$grid and @data-facet]/@data-facet", grid=grid["id"])
        if not facets or len(set(facets)) != len(facets) or not all(value.isdecimal() for value in facets):
            raise ValueError("Unexpected public catalogue facets")
        return {
            "is_main_query": False, "main_query": [], "permalink": self.catalogue,
            "facets": [int(value) for value in facets], "lang": config["lang"],
            "id": grid["id"], "is_template": "Elementor", "post_id": grid["postId"],
        }

    def page_rows(self, document):
        rows = []
        for card in document.xpath(
            "//*[@data-elementor-type='loop-item' and "
            "contains(concat(' ',normalize-space(@class),' '),' type-appellate-opinion ')]"
        ):
            post = re.search(r"\bpost-(\d+)\b", card.get("class", ""))
            links = card.xpath(".//a[normalize-space(.)='PDF' and @href]/@href")
            values = [
                " ".join(card.xpath("string(.//*[@data-id=$widget]//h6)", widget=widget).split())
                for widget in ("87767ad", "3091dae", "38561a8")
            ]
            caption, docket, year = values
            if not post or not caption or (year and not re.fullmatch(r"20\d{2}", year)):
                raise ValueError("Unrecognized public appellate opinion card")
            if len(links) > 1 or (links and not self.archive_contains_url(links[0])):
                raise ValueError("Unexpected URL in the court's public opinion catalogue")
            rows.append(ArchiveRow(int(post[1]), caption, docket, year, links[0] if links else ""))
        return rows

    async def fetch_page(self, params, page):
        if not self.rules or not self.rules.can_fetch(AGENT, self.rest_url):
            raise ValueError("The publisher excludes the public catalogue endpoint")
        headers = Headers(self.request["headers"])
        headers["Accept"] = "application/json"
        await asyncio.sleep(max(0, self.next_request - monotonic()))
        try:
            async with self.request["session"].stream(
                "POST", self.rest_url, headers=headers, json={**params, "paged": str(page)}, timeout=40,
            ) as response:
                self.require_publisher_response(response)
                response.raise_for_status()
                if "application/json" not in response.headers.get("content-type", "").lower():
                    raise ValueError("Expected the public catalogue JSON response")
                body = bytearray()
                async for block in response.aiter_bytes(65536):
                    body.extend(block)
                    if len(body) > 2_000_000:
                        raise ValueError("The public catalogue response exceeds its size bound")
        finally:
            self.next_request = monotonic() + self.request_delay
        packet = json.loads(body)
        if type(packet["total"]) is not int or not isinstance(packet["posts"], str) or not isinstance(packet["facets"], dict):
            raise ValueError("Unrecognized public catalogue page response")
        return packet["total"], self.page_rows(fromstring(packet["posts"]))

    async def collect_catalogue(self):
        params = self.pagination_request()
        first = self.page_rows(self.html)
        total, first_json = await self.fetch_page(params, 1)
        if not first or first != first_json or total < len(first):
            raise ValueError("The public HTML and JSON catalogue disagree")
        pages = (total + len(first) - 1) // len(first)
        if pages > 100:
            raise ValueError("Publisher catalogue page count exceeded its configured bound")
        records = list(first)
        for page in range(2, pages + 1):
            current_total, rows = await self.fetch_page(params, page)
            if current_total != total or len(rows) != min(len(first), total - len(records)):
                raise ValueError("Publisher catalogue changed during pagination")
            records.extend(rows)
        if len({row.post_id for row in records}) != total:
            raise ValueError("Publisher repeated or omitted a catalogue entry")
        if pages > 1 and (total, first) != await self.fetch_page(params, 1):
            raise ValueError("Publisher changed the first catalogue page during pagination")
        return records

    def reviewed_archive(self):
        path = Path(__file__).with_name("flacirct19_reviewed_archive.json")
        packet = read_catalogue_correction_packet(str(path))
        originals, aliases, holds = (packet[key] for key in ("originals", "aliases", "holds"))
        if (
            packet["catalogue"] != self.catalogue
            or not originals
            or len(set(originals) | set(aliases) | set(holds)) != len(originals) + len(aliases) + len(holds)
            or not all(self.archive_contains_url(url) for url in set(originals) | set(aliases) | set(holds))
        ):
            raise ValueError("Invalid verified Nineteenth Circuit archive receipts")
        for receipt in originals.values():
            filed = date.fromisoformat(receipt["date"])
            if (
                receipt["county"] not in {"ind", "mar", "oke", "stl"}
                or filed > date.today()
                or not receipt["post_ids"] or not receipt["caption"] or not receipt["docket"]
                or not re.fullmatch(r"[0-9a-f]{64}", receipt["sha256"])
            ):
                raise ValueError("Invalid verified original identity")
            if private := receipt.get("index_private_checkpoint"):
                if (
                    type(private["opinion_id"]) is not int or private["opinion_id"] <= 0
                    or not re.fullmatch(r"[0-9a-f]{40}", private["sha1"])
                ):
                    raise ValueError("Invalid reviewed index-private checkpoint")
        if not all(
            receipt["canonical"] in originals
            and receipt["post_ids"] and re.fullmatch(r"[0-9a-f]{64}", receipt["sha256"])
            for receipt in aliases.values()
        ):
            raise ValueError("Invalid alternate edition receipt")
        return packet

    def qualify_new_publication(self, original_text, rows):
        face = " ".join(original_text.split("\f", 1)[0].split())
        if RESTRICTED_ORIGINAL_TEXT.search(original_text) or RETIRED.search(face[:1150]):
            raise InvalidDocumentError("Nineteenth Circuit original requires privacy or edition review")
        county = HEADER.search(face[:700])
        if not county:
            raise InvalidDocumentError("Nineteenth Circuit original lacks a verified issuing court")
        court, county_prefix = COUNTIES[county[1].casefold()]
        candidates = set(re.findall(DOCKET_LABEL + DOCKET + r"\b", face[:950], re.I))
        long_dockets = set(re.findall(DOCKET_LABEL + LONG_DOCKET + r"\b", face[:950], re.I))
        if len(candidates) + len(long_dockets) != 1:
            raise InvalidDocumentError("Nineteenth Circuit original lacks an unambiguous appellate docket")
        if long_dockets:
            prefix, year, serial = long_dockets.pop()
            if prefix != county_prefix:
                raise InvalidDocumentError("Nineteenth Circuit original has a conflicting county prefix")
            docket = f"{prefix}{year}AP{int(serial):05d}"
            compared = year[-2:], "AP", int(serial), ""
        else:
            year, kind, serial, suffix = candidates.pop()
            compared = normalize_docket(f"{year}-{kind}-{serial}{suffix}")
            year, kind, serial, suffix = compared
            if kind == "CA" and not re.search(r"APPELLATE DIVISION|PETITION FOR WRIT OF CERTIORARI", face[:1150], re.I):
                raise InvalidDocumentError("Nineteenth Circuit civil docket lacks verified appellate scope")
            docket = f"{year}-{kind}-{serial:02d}{suffix}"
        try:
            dates = {datetime.strptime(value, "%B %d, %Y").date() for value in FILED_DATE.findall(face[:1750])}
            dates.update(datetime.strptime(value, "%m/%d/%Y").date() for value in CLERK_DATE.findall(face[:500]))
        except ValueError as error:
            raise InvalidDocumentError("Nineteenth Circuit original has an invalid filing date") from error
        if len(dates) != 1:
            raise InvalidDocumentError("Nineteenth Circuit original lacks an unambiguous filing date")
        filed, = dates
        face_words = set(WORD.findall(face[:1050].casefold()))
        for row in rows:
            name_words = set(WORD.findall(row.caption.casefold())) - GENERIC_CAPTION_WORDS
            if (
                normalize_docket(row.docket) == compared and row.year == str(filed.year)
                and filed <= date.today() and name_words & face_words
            ):
                return court, docket, filed, row.caption
        raise InvalidDocumentError("Nineteenth Circuit original conflicts with its catalogue identity")

    async def _process_html(self):
        rows = await self.collect_catalogue()
        packet = self.reviewed_archive()
        expected = packet["originals"]
        self.aliases = packet["aliases"]
        holds = packet["holds"]
        by_url = defaultdict(list)
        for row in rows:
            if row.url:
                by_url[row.url].append(row)
            elif self.county == "stl":
                self.publisher_original_hold_count += 1
        for url, entries in by_url.items():
            if url in self.aliases or url in holds:
                if self.county == "stl":
                    await self.audit_excluded_publication(url, entries, holds)
                continue
            if receipt := expected.get(url):
                if receipt["county"] != self.county:
                    continue
                if not set(receipt["post_ids"]).issubset({row.post_id for row in entries}):
                    self.publisher_original_hold_count += 1
                    continue
                identity = receipt["docket"], date.fromisoformat(receipt["date"])
                if private := receipt.get("index_private_checkpoint"):
                    self.reviewed_index_private_originals[url] = private["opinion_id"], private["sha1"]
                caption, digest = receipt["caption"], receipt["sha256"]
            else:
                try:
                    original = await self.download_content(url)
                    extracted = await self.extract_publisher_text(original)
                    county, docket, filed, caption = self.qualify_new_publication(extracted, entries)
                except InvalidDocumentError:
                    if self.county == "stl":
                        self.publisher_original_hold_count += 1
                    continue
                if county != self.county:
                    continue
                self.originals[url] = original
                identity, digest = (docket, filed), sha256(original).hexdigest()
            self.verified[url] = (digest, *identity)
            self.cases.append({"name": caption, "url": url, "docket": identity[0], "date": identity[1]})
        self.publisher_original_hold_count += sum(
            receipt["county"] == self.county and url not in by_url
            for url, receipt in expected.items()
        )
        if self.county == "stl":
            mislinked_posts = packet["mislinked_posts"]
            self.publisher_original_hold_count += sum(
                row.url == mislinked_posts.get(str(row.post_id)) for row in rows
            )

    async def audit_excluded_publication(self, url, entries, holds):
        if url in holds:
            self.publisher_original_hold_count += 1
            return
        receipt = self.aliases[url]
        try:
            original = await self.download_content(url)
            if sha256(original).hexdigest() != receipt["sha256"] or not set(receipt["post_ids"]).issubset({row.post_id for row in entries}):
                self.publisher_original_hold_count += 1
        except InvalidDocumentError:
            self.publisher_original_hold_count += 1

    async def download_content(self, download_url, doctor_is_available=True, media_root=""):
        if download_url in self.originals:
            return self.originals.pop(download_url)
        original = await super().download_content(download_url, doctor_is_available, media_root)
        expected = self.verified.get(download_url)
        if expected and sha256(original).hexdigest() != expected[0]:
            raise InvalidDocumentError("The original changed after its identity was verified")
        return original

    def publisher_original_aliases(self, url):
        return tuple(alias for alias, receipt in self.aliases.items() if receipt["canonical"] == url)

    async def qualify_publisher_original(self, item, original):
        observed = sha256(original).hexdigest(), item["docket_numbers"], item["case_dates"]
        if observed != self.verified.get(item["download_urls"]):
            raise InvalidDocumentError("The original no longer matches the verified appellate decision")
