"""Appellate opinions published by the Seventeenth Judicial Circuit in Broward."""

import asyncio
import json
import logging
import os
import re
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path
from stat import S_ISREG
from time import monotonic

from httpx import AsyncClient
from lxml.html import fromstring

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.microservices_utils import MICROSERVICE_URLS
from juriscraper.lib.utils import read_catalogue_correction_packet
from juriscraper.PublisherOriginalSite import AGENT, PublisherOriginalSite

logger = logging.getLogger(__name__)

ORIGIN = "https://www.17th.flcourts.org"
FOLDER_ENDPOINT = f"{ORIGIN}/wp-admin/admin-ajax.php"
MAX_REDACTED_PDF_BYTES = 25_000_000
COLUMNS = (
    "Case Number", "Case Style", "Panel Session", "Topic",
    "Date Published", "Link", "hf:doc_tags",
)
CACE = r"CACE[ -]?(\d{2})[-O]?(\d{5,7})"
AC = r"(\d{2})-?(\d{1,7})AC\s*(\d{1,2})([A-Z])"
DOCKET = re.compile(rf"\b(?:{CACE}|{AC})\b", re.I)
FILED = re.compile(r"\bE-Filed\s+(\d(?: *\d)? */ *\d(?: *\d)? */ *20\d{2})\b", re.I)
PRIVATE = re.compile(
    r"\b[A-Z]\d{3}\s*-\s*\d{3}\s*-\s*\d{2}\s*-\s*\d{3}\s*-?\s*\d\b"
    r"|\b\d{3}-\d{2}-\d{4}\b"
    r"|\b(?:under seal|sealed record|social security number|minor child|juvenile)\b",
    re.I,
)
COURT = re.compile(
    r"(?:SEVENTEENTH|17TH)\s*JUDICIAL\s+CIRCU[\s-]*IT\s+IN\s+AND\s+FOR\s+BROWARD\s+COUNTY",
    re.I,
)


def docket_number(match):
    if match[1]:
        return f"CACE{match[1]}-{int(match[2]):06d}"
    return f"{match[3]}-{int(match[4])}AC{match[5]}{match[6].upper()}"


def docket_numbers(label):
    names = re.split(r"\s+(?:consolidated\s+with|and)\s+", label, flags=re.I)
    matches = [DOCKET.fullmatch(name) for name in names]
    if not all(matches):
        raise InvalidDocumentError("Broward listing docket format needs review")
    return ", ".join(dict.fromkeys(docket_number(match) for match in matches))


def form_fields(name, value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield from form_fields(f"{name}[{key}]", child)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from form_fields(f"{name}[{index}]", child)
    else:
        if value is None:
            value = ""
        elif isinstance(value, bool):
            value = str(value).lower()
        yield name, str(value)


class Site(PublisherOriginalSite):
    archive_name = "Broward appellate opinions"
    origin = ORIGIN
    catalogue = f"{ORIGIN}/appellate-opinions-by-year/"
    pdf_path = re.compile(r"wp-content/uploads/[^?#]+\.pdf", re.I)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.status = "Unknown"
        self.reviewed_corrections = {}
        self.withdrawal_candidates = set()
        self.verified_withdrawals = set()

    def read_reviewed_corrections(self):
        path = Path(__file__).with_name("flacirct17bro_corrections.json")
        try:
            corrections = read_catalogue_correction_packet(str(path))
            for url, row in corrections.items():
                docket = row["docket"]
                redacted_digest = row.get("redacted_sha256", "")
                if (
                    not self.archive_contains_url(url)
                    or docket_numbers(docket.replace(", ", " and ")) != docket
                    or not re.fullmatch(r"[0-9a-f]{64}", row["pdf_sha256"])
                    or any(
                        date.fromisoformat(row[key]).isoformat() != row[key]
                        for key in ("catalogue_date", "filed_date")
                    )
                    or type(row["withdrawn"]) is not bool
                    or ("redacted_sha256" in row and (
                        not re.fullmatch(r"[0-9a-f]{64}", redacted_digest)
                        or redacted_digest == row["pdf_sha256"]
                        or row["withdrawn"]
                    ))
                ):
                    raise ValueError("Invalid reviewed original")
            return corrections
        except (AttributeError, KeyError, OSError, TypeError, ValueError) as error:
            raise InvalidDocumentError("Broward docket and date corrections could not be verified") from error

    async def _process_html(self):
        self.reviewed_corrections = self.read_reviewed_corrections()
        script, = self.html.xpath('//script[@id="dlp-folders-js-before"]/text()')
        prefix = "var dlp_folders_params ="
        declaration = next((line for line in script.splitlines() if line.lstrip().startswith(prefix)), None)
        if declaration is None:
            raise ValueError("Broward folder action is unavailable")
        params, _ = json.JSONDecoder().raw_decode(declaration.lstrip()[len(prefix):].lstrip())
        if (
            params["ajax_url"] != FOLDER_ENDPOINT
            or params["ajax_action"] != "dlp_fetch_table"
            or not self.rules.can_fetch(AGENT, FOLDER_ENDPOINT)
        ):
            raise ValueError("Broward publisher does not allow the expected folder request")

        folders = {}
        for folder in self.html.xpath("//li[@data-category-id][../@data-shortcode-atts][span]"):
            title = " ".join(folder.xpath("string(./span)").split())
            year = re.fullmatch(r"Year (20\d{2})", title)
            if not year:
                continue
            group = int(year[1])
            parent = folder.getparent()
            attributes = json.loads(parent.get("data-shortcode-atts"))
            category = folder.get("data-category-id")
            if (
                group in folders or not category.isdigit()
                or parent.get("data-data-frontend") == "dataviews"
                or attributes.get("doc_category") != f"y{group % 100:02d}"
                or attributes.get("layout") != "table"
            ):
                raise ValueError("Unexpected Broward folder identity")
            folders[group] = (category, attributes)
        if not folders or set(folders) != set(range(2021, max(folders) + 1)):
            raise ValueError("Broward catalogue does not contain the continuous archive")

        originals = {}
        for year, (category, attributes) in sorted(folders.items(), reverse=True):
            await asyncio.sleep(max(0, self.next_request - monotonic()))
            form = {
                "category_id": category,
                "action": params["ajax_action"],
                "_ajax_nonce": params["ajax_nonce"],
                **dict(form_fields("shortcode_atts", attributes)),
            }
            headers = {"User-Agent": AGENT, "Referer": self.catalogue, "Origin": ORIGIN,
                       "X-Requested-With": "XMLHttpRequest"}
            async with self.request["session"].stream(
                "POST", FOLDER_ENDPOINT, data=form, headers=headers, timeout=20,
            ) as response:
                self.require_publisher_response(response)
                response.raise_for_status()
                if "application/json" not in response.headers.get("content-type", ""):
                    raise ValueError("Broward folder did not return catalogue JSON")
                body = bytearray()
                async for block in response.aiter_bytes(65536):
                    body.extend(block)
                    if len(body) > 2_000_000:
                        raise ValueError("Broward folder exceeded its catalogue size limit")
            self.next_request = monotonic() + self.request_delay
            for row in self.folder_rows(json.loads(body), year):
                if row["url"] in originals and originals[row["url"]] != row:
                    raise ValueError("Broward original has conflicting catalogue identities")
                originals[row["url"]] = row
        await self.verify_withdrawals()
        self.cases.extend(originals.values())

    async def verify_withdrawals(self):
        for url in sorted(self.withdrawal_candidates):
            try:
                await self.download_content(url)
            except InvalidDocumentError:
                self.publisher_original_hold_count += 1
            else:
                self.verified_withdrawals.add(url)
        if self.verified_withdrawals:
            logger.info(
                "Reconciled %d verified Broward withdrawn editions",
                len(self.verified_withdrawals),
            )

    def folder_rows(self, packet, year):
        table, = fromstring(packet["html"]).xpath("//table")
        header = tuple(" ".join(th.text_content().split()) for th in table.xpath("./thead/tr/th"))
        if header != COLUMNS or json.loads(table.get("data-config"))["serverSide"] is not False:
            raise ValueError("Broward folder did not return the full opinion table")
        rows = table.xpath("./tbody/tr")
        if not rows:
            raise ValueError("Broward publication folder unexpectedly empty")
        for row in rows:
            cells = row.xpath("./td")
            if len(cells) != len(COLUMNS):
                raise ValueError("Broward publisher changed the opinion columns")
            docket, name, group, _, released = (" ".join(cell.text_content().split()) for cell in cells[:5])
            urls = set(cells[5].xpath('.//a[starts-with(@href,"https://")]/@href'))
            published = datetime.strptime(released, "%B %d, %Y").date()
            if not name or group != f"Year {year}" or published.year != year or published > date.today():
                raise ValueError("Invalid Broward publication metadata")
            if len(urls) != 1 or not self.archive_contains_url(next(iter(urls))):
                self.publisher_original_hold_count += 1
                continue
            try:
                docket = docket_numbers(docket)
            except InvalidDocumentError:
                self.publisher_original_hold_count += 1
                continue
            url, = urls
            if correction := self.reviewed_corrections.get(url):
                if (
                    correction["docket"] != docket
                    or published.isoformat() not in {correction["catalogue_date"], correction["filed_date"]}
                ):
                    self.publisher_original_hold_count += 1
                    continue
                if correction["withdrawn"]:
                    self.withdrawal_candidates.add(url)
                    continue
                published = date.fromisoformat(correction["filed_date"])
            yield {"name": name, "docket": docket, "date": published, "url": url}

    @staticmethod
    def publisher_original_aliases(url):
        return ()

    async def download_content(self, download_url, doctor_is_available=True, media_root=""):
        original = await super().download_content(download_url, doctor_is_available, media_root)
        correction = self.reviewed_corrections.get(download_url)
        if not correction:
            return original
        if sha256(original).hexdigest() != correction["pdf_sha256"]:
            raise InvalidDocumentError("Broward reviewed original has changed")
        if redacted_digest := correction.get("redacted_sha256"):
            return self.read_redacted_pdf(redacted_digest)
        return original

    @staticmethod
    def read_redacted_pdf(digest):
        path = Path(__file__).with_name("flacirct17bro_redacted") / f"{digest}.pdf"
        try:
            with open(
                path, "rb",
                opener=lambda name, flags: os.open(
                    name, flags | os.O_NOFOLLOW | os.O_NONBLOCK,
                ),
            ) as source:
                details = os.fstat(source.fileno())
                if (
                    not S_ISREG(details.st_mode) or details.st_uid != 0
                    or details.st_mode & 0o022
                ):
                    raise ValueError("Unsafe reviewed redaction")
                payload = source.read(MAX_REDACTED_PDF_BYTES + 1)
            if (
                len(payload) > MAX_REDACTED_PDF_BYTES
                or not payload.startswith(b"%PDF-")
                or sha256(payload).hexdigest() != digest
            ):
                raise ValueError("Reviewed redaction failed integrity verification")
            return payload
        except (OSError, ValueError) as error:
            # A missing or changed copy must never fall back to the unredacted bytes.
            raise InvalidDocumentError("Broward reviewed redaction could not be verified") from error

    async def qualify_publisher_original(self, item, original):
        host = os.environ.get("DOCTOR_HOST", "http://cl-doctor:5050")
        endpoint = MICROSERVICE_URLS["document-extract"].format(host.rstrip("/"))
        files = {"file": ("opinion.pdf", original, "application/pdf")}
        async with AsyncClient(trust_env=False, timeout=120) as doctor:
            response = await doctor.post(
                endpoint, files=files, params={"ocr_available": True},
            )
            response.raise_for_status()
        extraction = response.json()
        text = extraction.get("content")
        if not isinstance(text, str) or not text.strip():
            raise InvalidDocumentError("Broward original has no verified extraction")
        pages = text.split("\f")
        if not pages[-1].strip():
            pages.pop()
        if len(pages) != extraction.get("page_count") or any(not page.strip() for page in pages):
            raise InvalidDocumentError("Broward original has an incomplete page extraction")
        self.verify_original(item, text)

    @staticmethod
    def verify_original(item, text):
        if not isinstance(text, str) or PRIVATE.search(text):
            raise InvalidDocumentError("Broward original requires privacy or extraction review")
        face = " ".join(text.split("\f", 1)[0].split())[:1300]
        stamps = {stamp.replace(" ", "") for stamp in FILED.findall(face[:230])}
        try:
            filed_dates = {datetime.strptime(stamp, "%m/%d/%Y").date() for stamp in stamps}
        except ValueError as error:
            raise InvalidDocumentError("Broward original has an invalid e-file stamp") from error
        observed = {docket_number(match) for match in DOCKET.finditer(face[:870])}
        expected = set(item["docket_numbers"].split(", "))
        if (
            not COURT.search(face[:470]) or filed_dates != {item["case_dates"]}
            or not expected <= observed
        ):
            raise InvalidDocumentError("Broward original lacks matching court, docket and filing date")
