"""Shared parser for the six venues in the Eighth Circuit appellate archive."""

import re
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.utils import read_catalogue_correction_packet
from juriscraper.PublisherOriginalSite import (
    PublisherOriginalSite,
    RESTRICTED_ORIGINAL_TEXT,
)

COUNTIES = {
    "Alachua": ("ala", "01"),
    "Baker": ("bak", "02"),
    "Bradford": ("bra", "04"),
    "Gilchrist": ("gil", "21"),
    "Levy": ("lev", "38"),
    "Union": ("uni", "63"),
}
DOCKET = r"(\d{2})-(20\d{2})-AP-(\d{1,6})"
CASE_NUMBER = re.compile(rf"\bCase\s+(?:No\.?|Number)\s*:?\s*{DOCKET}\b", re.I)
FILED = re.compile(r"\bE-Filed\s+(\d{1,2}/\d{1,2}/20\d{2})\b", re.I)
COLUMNS = ("Case Style", "Case Number", "County")
DATE_BASES = {"electronic_filing_stamp", "clerk_stamp", "signed_order"}


def docket_number(match):
    county, year, serial = match.groups()
    return f"{county}-{year}-AP-{int(serial):06d}"


def normalized(value):
    return " ".join(value.split())


class EighthCircuitArchive(PublisherOriginalSite):
    archive_name = "Florida Eighth Circuit appellate archive"
    origin = "https://circuit8.org"
    catalogue = f"{origin}/departments-services/appellate-opinions/"
    pdf_path = re.compile(r"wp-content/uploads/[^?#]+\.pdf", re.I)
    publication_scope = "selected_appellate_archive"
    audit_checkpoint_originals = True
    county: str

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.status = "Unknown"
        self.request_delay = 2
        self.reviewed = {}
        self.discovered = {}
        self.downloaded = {}

    def read_reviewed_originals(self):
        path = Path(__file__).with_name("flacirct8_reviewed_originals.json")
        try:
            rows = read_catalogue_correction_packet(str(path))
            for url, row in rows.items():
                _, prefix = COUNTIES[row["county"]]
                COUNTIES[row["listed_county"]]
                listed = re.fullmatch(DOCKET, row["listed_docket"])
                docket = re.fullmatch(DOCKET, row["docket"])
                month = datetime.strptime(row["listed_month"], "%Y-%m")
                issued = date.fromisoformat(row["date"])
                if (
                    not self.archive_contains_url(url)
                    or not docket or docket[1] != prefix or docket_number(docket) != row["docket"]
                    or not listed or docket_number(listed) != row["listed_docket"]
                    or month.strftime("%Y-%m") != row["listed_month"]
                    or issued.isoformat() != row["date"] or issued > date.today()
                    or row["date_basis"] not in DATE_BASES
                    or not re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
                ):
                    raise ValueError("Invalid reviewed docket or original")
            if not rows:
                raise ValueError("No reviewed archive originals")
            return rows
        except (KeyError, OSError, TypeError, ValueError) as error:
            raise InvalidDocumentError("Eighth Circuit archive receipts failed validation") from error

    def catalogue_rows(self):
        tables = self.html.xpath("//table[.//tbody/tr/td/a]")
        if not tables:
            raise InvalidDocumentError("Eighth Circuit archive catalogue is empty")
        seen = set()
        for table in tables:
            columns = tuple(normalized(th.text_content()) for th in table.xpath("./thead/tr/th"))
            if columns != COLUMNS:
                raise InvalidDocumentError("Eighth Circuit archive columns have changed")
            month = datetime.strptime(normalized(table.xpath("string(./caption)")), "%B %Y")
            for tr in table.xpath("./tbody/tr"):
                cells = tr.xpath("./td")
                if len(cells) != len(COLUMNS):
                    raise InvalidDocumentError("Eighth Circuit archive row has changed")
                caption, docket, county = (normalized(td.text_content()) for td in cells)
                urls = cells[0].xpath("./a/@href")
                if (
                    county not in COUNTIES or not caption or len(urls) != 1
                    or not self.archive_contains_url(urls[0]) or urls[0] in seen
                ):
                    raise InvalidDocumentError("Eighth Circuit archive has an invalid publication row")
                url, = urls
                seen.add(url)
                yield url, caption, docket, county, month.strftime("%Y-%m")

    async def _process_html(self):
        self.reviewed = self.read_reviewed_originals()
        remaining = {url for url, row in self.reviewed.items() if row["county"] == self.county}
        for url, caption, docket, county, month in self.catalogue_rows():
            match = re.fullmatch(DOCKET, docket)
            if receipt := self.reviewed.get(url):
                if receipt["county"] != self.county:
                    continue
                remaining.discard(url)
                accepted = (
                    (receipt["listed_county"], receipt["listed_docket"]),
                    (receipt["county"], receipt["docket"]),
                )
                if not match or (county, docket_number(match)) not in accepted or month != receipt["listed_month"]:
                    self.publisher_original_hold_count += 1
                    continue
                docket = receipt["docket"]
                issued = date.fromisoformat(receipt["date"])
                approximate = receipt["date_basis"] == "signed_order"
            elif county == self.county:
                if not match or match[1] != COUNTIES[county][1]:
                    self.publisher_original_hold_count += 1
                    continue
                docket = docket_number(match)
                try:
                    issued = await self.discover_original(url, docket, month)
                except InvalidDocumentError:
                    self.publisher_original_hold_count += 1
                    continue
                approximate = False
            else:
                continue
            self.cases.append(dict(name=caption, url=url, docket=docket, date=issued,
                                   date_filed_is_approximate=approximate))
        self.publisher_original_hold_count += len(remaining)

    async def discover_original(self, url, docket, month):
        original = await self.download_content(url)
        text = await self.extract_publisher_text(original)
        issued = self.verify_new_original(text, docket, month)
        self.discovered[url] = (sha256(original).hexdigest(), docket, issued)
        self.downloaded[url] = original
        return issued

    def verify_new_original(self, text, docket, month):
        face = normalized(text.split("\f", 1)[0])
        court = rf"EIGHTH JUDICIAL CIRCUIT(?: COURT)? IN AND FOR {self.county} COUNTY,? FLORIDA APPELLATE DIVISION"
        observed_dockets = {docket_number(match) for match in CASE_NUMBER.finditer(face[:1000])}
        stamps = set(FILED.findall(face[:235]))
        if (
            RESTRICTED_ORIGINAL_TEXT.search(text)
            or not re.search(court, face[:450], re.I)
            or observed_dockets != {docket}
            or len(stamps) != 1
        ):
            raise InvalidDocumentError("Eighth Circuit original lacks matching public identity")
        try:
            issued = datetime.strptime(stamps.pop(), "%m/%d/%Y").date()
        except ValueError as error:
            raise InvalidDocumentError("Eighth Circuit original has an invalid e-file stamp") from error
        if issued > date.today() or issued.strftime("%Y-%m") > month:
            raise InvalidDocumentError("Eighth Circuit original filing date conflicts with its register")
        return issued

    async def download_content(self, download_url, doctor_is_available=True, media_root=""):
        if download_url in self.downloaded:
            return self.downloaded.pop(download_url)
        original = await super().download_content(download_url, doctor_is_available, media_root)
        if receipt := self.reviewed.get(download_url):
            if sha256(original).hexdigest() != receipt["sha256"]:
                raise InvalidDocumentError("Eighth Circuit reviewed original has changed")
        return original

    @staticmethod
    def publisher_original_aliases(url):
        return ()

    async def qualify_publisher_original(self, item, original):
        url = item["download_urls"]
        if receipt := self.reviewed.get(url):
            expected = (receipt["sha256"], receipt["docket"], date.fromisoformat(receipt["date"]))
        else:
            expected = self.discovered.get(url)
        actual = sha256(original).hexdigest(), item["docket_numbers"], item["case_dates"]
        if actual != expected:
            raise InvalidDocumentError("Eighth Circuit original no longer matches its verified identity")
