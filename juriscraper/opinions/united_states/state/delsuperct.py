"""Official Superior Court of Delaware decisions, including late revisions."""

import asyncio
import json
import os
import re
from datetime import date, datetime
from hashlib import sha256
from stat import S_ISREG
from time import monotonic
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from httpx import AsyncClient
from typing_extensions import override

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.log_tools import make_default_logger
from juriscraper.lib.microservices_utils import MICROSERVICE_URLS
from juriscraper.opinions.united_states.state import delpublicregister

logger = make_default_logger()
ORIGIN = "https://courts.delaware.gov"
USER_AGENT = "CourtListener"
MAX_ORIGINAL_BYTES = 16 * 1024 * 1024
COURT = re.compile(r"SUPERIOR COURT (?:OF THE|OF) STATE OF DELAWARE")
ALTERNATE_COURT_HEADING = re.compile(
    r"(?m)^[ \t]*(?:IN (?:AND FOR )?THE )?SUPERIOR\s+COURT\s+"
    r"(?:OF\s+|FOR\s+THE\s+STATE\s+OF\s+)DELAWARE[ \t]*$"
)
CASE_NUMBER = re.compile(
    r"(?<![A-Z0-9/])(?:[A-Z]?[0-9]{2}[A-Z]-[0-9]{2}-[0-9]{3}|"
    r"(?:[A-Z][0-9]{2}J|[0-9]{2}I)-[0-9]{5}|[0-9]{8}DI|"
    r"[A-Z]?[0-9]{10}(?:[A-Z](?:/[A-Z])?)?)(?![A-Z0-9/])"
)
RESTRICTED = re.compile(
    r"^\s*(?:FILED UNDER SEAL|SEALED COPY|SEALED VERSION|CONFIDENTIAL VERSION|"
    r"RESTRICTED DISTRIBUTION|UNREDACTED SEALED VERSION)\s*$",
    re.I | re.M,
)

ORDER_CLOSING = r"(?m)^[ \t]*IT IS SO ORDERED\.[ \t]*\r?\n(?:[ \t]*\r?\n)*"
JUDICIAL_SIGNATURE = r"^[ \t]*/S/[ \t]*[A-Z][^\r\n]*$"

# Some public redactions omit "Court" in the fixed caption heading. Require
# the public-edition legend in its caption column as corroboration.
REDACTED_SUPERIOR_HEADING = re.compile(
    r"\A[ \t\r\n]*IN THE SUPERIOR OF THE STATE OF DELAWARE[ \t]*\r?\n"
)
PUBLIC_CAPTION_LEGEND = re.compile(
    r"(?m)\)[ \t]+REDACTED PUBLIC(?:[ \t]+VERSION|[ \t]*\r?\n[^\r\n]*\)[ \t]+VERSION)[ \t]*$"
)
CONTINUED_CAPTION_COURT = re.compile(
    r"IN THE SUPERIOR COURT (?:OF THE|FOR THE) STATE OF DELAWARE"
)
CAPTION_COLUMN = re.compile(r"(?:^|[ \t]{2,})\)(?:[ \t]+(?:C\.A\. NO\..+|[A-Z]{2,5}(?: CCLD)?))?$")
CONSOLIDATED_CAPTIONS = re.compile(
    r"(?:[^:\n]{1,150}\nPLAINTIFFS?,[ \t]+C\.A\. NO\. "
    r"[A-Z][0-9]{2}C-[0-9]{2}-[0-9]{3}(?: [A-Z]{2,5})*\nV\.\n[^:\n]{1,150}"
    r"\nDEFENDANTS?\.(?:\n|$))+"
)


def normalize(text):
    return " ".join(text.upper().replace("–", "-").replace("—", "-").split())


def is_caption_page(text, *, first=False):
    lines = [line.strip() for line in text.upper().splitlines() if line.strip()]
    if first:
        if not lines or not CONTINUED_CAPTION_COURT.fullmatch(lines[0]):
            return False
        lines.pop(0)
    if lines and re.fullmatch(r"(?:II|III)", lines[-1]):
        lines.pop()
    return bool(lines) and (
        all(CAPTION_COLUMN.search(line) for line in lines)
        or CONSOLIDATED_CAPTIONS.fullmatch("\n".join(lines)) is not None
    )


def continued_caption_date(pages, calendar):
    if len(pages) < 2:
        return False
    date_and_title = re.compile(
        rf"(?m)^[ \t]*SUBMITTED:[ \t]+[A-Z]+[ \t]+[0-9]{{1,2}},?[ \t]+[0-9]{{4}}[ \t]*\r?\n"
        rf"(?:[ \t]*\r?\n)*[ \t]*DECIDED:[ \t]+{calendar}[ \t]*\r?\n"
        r"(?:[ \t]*\r?\n)*[ \t]*(?:MEMORANDUM OPINION(?: AND ORDER)?[ \t]*$|"
        r"ORDER (?:GRANTING|DENYING|ON) [A-Z])"
    )
    for index, page in enumerate(pages[1:4], 1):
        if not is_caption_page(pages[index - 1], first=index == 1):
            return False
        header = page[:3000].upper()
        match = date_and_title.search(header)
        if match and is_caption_page(header[:match.start()]):
            return True
    return False


def original_matches(text, docket, filed):
    pages = text.rstrip("\f").split("\f")
    header = pages[0]
    top = "\n".join(header.upper().splitlines()[:22])
    docket_numbers = set(CASE_NUMBER.findall(normalize(docket)))
    caption, submitted, _ = header[:2600].upper().partition("SUBMITTED:")
    if (
        not docket_numbers
        or not docket_numbers.issubset(CASE_NUMBER.findall(normalize(header[:2600])))
        or RESTRICTED.search(header)
    ):
        return False

    month = filed.strftime("%B").upper()
    day = f"0?{filed.day}"
    calendar = rf"{month}\s+{day},?\s+{filed.year}(?!\d)"
    ordinal = rf"{day}(?:ST|ND|RD|TH)\s+DAY OF\s+{month},?\s+{filed.year}(?!\d)"
    suffix = normalize(" ".join(pages[-2:]))
    final_page = pages[-1].upper()
    if not (
        COURT.search(normalize(header[:3500])) or ALTERNATE_COURT_HEADING.search(top)
        or (submitted and REDACTED_SUPERIOR_HEADING.search(caption) and PUBLIC_CAPTION_LEGEND.search(caption))
    ):
        # The published heading misspells Delaware. Corroborate the exact
        # layout with its dated caption and the named judicial closing.
        return bool(
            re.match(r"\A[ \t\r\n]*IN THE SUPERIOR COURT OF THE STATE OF DELWARE[ \t]*$", top, re.M)
            and re.search(
                r"(?m)^[ \t]*DATE SUBMITTED:[ \t]+[A-Z]+[ \t]+\d{1,2},[ \t]+\d{4}[ \t]*\r?\n"
                rf"(?:[ \t]*\r?\n)*[ \t]*DATE DECIDED:[ \t]+{calendar}[ \t]*$",
                top,
            )
            and re.search(
                rf"{ORDER_CLOSING}[ \t]*[A-Z][A-Z. '-]*,[ \t]+JUDGE[ \t]*$",
                final_page,
            )
        )
    return bool(
        re.search(rf"(?m)^[ \t]*{calendar}[ \t]*$", top)
        or re.search(
            rf"\b(?:DECIDED|DATED|FILED|ENTERED|ISSUED)\s*:\s*{calendar}", header.upper()
        )
        or re.search(
            rf"(?m)^[ \t]*ORDER[ \t]*\n\s*ON THIS\s+{ordinal},?\s+UPON CONSIDERATION OF\b",
            top,
        )
        or re.search(
            rf"(?m)^[ \t]*THIS\s+{ordinal},?\s+THE COURT ENTER(?:S|ED) THE FOLLOWING ORDER\b",
            top,
        )
        or re.search(rf"(?m)^[ \t]*ISSUED ON[ \t]+{calendar}[ \t]*$", top)
        or re.search(
            rf"{ORDER_CLOSING}[ \t]*{calendar}\.?[ \t]*\r?\n(?:[ \t]*\r?\n)*{JUDICIAL_SIGNATURE}",
            final_page,
        )
        or (
            (
                re.search(
                    rf"(?m)^[ \t]*ORDER REGARDING[^\r\n]+[ \t]*\r?\n[ \t\r\n]*"
                    rf"THIS[ \t]+{ordinal},?[ \t]+AT THE REQUEST OF (?:PLAINTIFF|DEFENDANT)\b",
                    header.upper()[:2600],
                )
                or re.search(
                    rf"(?m)^[ \t]*THIS[ \t]+{ordinal},?[ \t]+IT APPEARS TO THE COURT THAT:[ \t]*$",
                    top,
                )
            )
            and re.search(rf"{ORDER_CLOSING}{JUDICIAL_SIGNATURE}", final_page)
        )
        or re.search(
            rf"\b(?:IT IS SO ORDERED|DATED|ENTERED)\s+THIS\s+{ordinal}",
            suffix,
        )
        or re.search(rf"\b(?:DATED|ENTERED)\s*:\s*{calendar}", suffix)
        or continued_caption_date(pages, calendar)
    )


def has_extra_listed_digit(listed, decision):
    """Recognize an exact extra-digit typo in a reviewed criminal register entry."""
    return (
        re.fullmatch(r"[0-9]{11}", listed)
        and re.fullmatch(r"[0-9]{10}", decision)
        and any(listed[:offset] + listed[offset + 1:] == decision for offset in range(len(listed)))
    )


def read_catalogue_corrections():
    """Read exact, reviewed corrections to the publisher's catalogue metadata."""
    path = os.environ.get("LITIGUS_NATIVE_DE_SUPERIOR_CATALOGUE_CORRECTIONS")
    if not path:
        return {}
    try:
        with open(
            path, encoding="utf-8",
            opener=lambda name, flags: os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK),
        ) as source:
            details = os.fstat(source.fileno())
            if (
                details.st_uid != 0 or details.st_mode & 0o022
                or not S_ISREG(details.st_mode) or details.st_size > 1024 * 1024
            ):
                raise ValueError("Invalid Delaware correction file ownership or type")
            packet = json.load(source)
        if packet["schema_version"] != 1 or not isinstance(packet["corrections"], dict):
            raise ValueError("Unrecognized Delaware correction format")
        for url, correction in packet["corrections"].items():
            if (
                not delpublicregister.Site.official_pdf.fullmatch(url)
                or urlsplit(url).netloc != "courts.delaware.gov"
                or not re.fullmatch(r"[0-9a-f]{64}", correction["pdf_sha256"])
                or not isinstance(correction["caption"], str) or not correction["caption"].strip()
            ):
                raise ValueError("Invalid Delaware correction identity")
            decision_docket = normalize(correction["decision"]["docket"])
            for key in ("listed", "decision"):
                identity = correction[key]
                docket = normalize(identity["docket"])
                if not CASE_NUMBER.search(docket) and not (
                    key == "listed" and has_extra_listed_digit(docket, decision_docket)
                ):
                    raise ValueError("Invalid Delaware correction docket")
                if date.fromisoformat(identity["date"]).isoformat() != identity["date"]:
                    raise ValueError("Invalid Delaware correction date")
        return packet["corrections"]
    except (AttributeError, KeyError, OSError, TypeError, ValueError) as exc:
        raise InvalidDocumentError("Could not verify Delaware catalogue corrections") from exc


def corrected_catalogue_case(case, correction):
    catalogue = {
        "docket": case["docket"],
        "date": datetime.strptime(case["date"], "%m/%d/%Y").date().isoformat(),
    }
    if (
        " ".join(case["name"].split()) != correction["caption"]
        or catalogue not in (correction["listed"], correction["decision"])
    ):
        raise InvalidDocumentError("Delaware catalogue correction no longer matches the publisher row")
    return {**case, **correction["decision"]}


class Site(delpublicregister.Site):
    agency = "Superior Court"
    request_delay = 1.25

    def __init__(self, *args, **kwargs):
        kwargs["follow_redirects"] = False
        super().__init__(*args, **kwargs)
        self.status = "Published"
        self.should_have_results = True
        self.request["headers"]["User-Agent"] = USER_AGENT
        self.rules = None
        self.next_document_request = 0
        self.publisher_original_hold_count = 0
        self.catalogue_corrections = {}

    @staticmethod
    def publisher_original_aliases(url):
        # Only the three URL forms seen in the Superior register and its
        # existing holdings are equivalent. The document ID is unchanged.
        identifier = urlsplit(url).query.split("=")[1]
        return (
            f"{ORIGIN}/opinions/download.aspx?id={identifier}",
            f"{ORIGIN}/Opinions/Download.aspx?id={identifier}",
            f"http://courts.delaware.gov/Opinions/Download.aspx?id={identifier}",
        )

    @staticmethod
    def publisher_docket_family(docket):
        tokens = CASE_NUMBER.findall(normalize(docket))
        if not tokens:
            raise InvalidDocumentError("Delaware publisher docket family is indeterminate")
        pattern = "|".join(re.escape(token) for token in tokens)
        return rf"(^|[^[:alnum:]/])({pattern})([^[:alnum:]/]|$)"

    @override
    async def _download(self, request_dict=None):
        if self.rules is None:
            # The publisher's ASP.NET paths and id parameter are
            # case-insensitive. Apply restrictions across those same variants.
            response = await self.request["session"].get(
                ORIGIN + "/robots.txt", headers={"User-Agent": USER_AGENT},
                timeout=20, follow_redirects=False,
            )
            response.raise_for_status()
            rules = response.text.lower()
            if len(response.content) > 100_000 or not re.search(
                r"(?m)^\s*user-agent:", rules
            ):
                raise ValueError("Delaware Judiciary robots policy is unavailable")
            self.rules = RobotFileParser()
            self.rules.parse(rules.splitlines())
            delay = self.rules.crawl_delay(USER_AGENT) or 0
            self.request_delay = max(self.request_delay, delay)
            if self.request_delay > 10:
                raise ValueError("Delaware Judiciary requires a longer crawl interval")
            await asyncio.sleep(self.request_delay)
        if not self.rules.can_fetch(USER_AGENT, self.url.lower()):
            raise ValueError("Delaware Judiciary disallows the Superior register")
        return await super()._download(request_dict)

    @override
    async def _process_html(self):
        await super()._process_html()
        self.catalogue_corrections = read_catalogue_corrections()
        allowed = []
        for case in self.cases:
            try:
                allowed.append(await self.qualify_catalogue_case(case))
            except InvalidDocumentError as exc:
                self.publisher_original_hold_count += 1
                logger.warning("Delaware publisher row held: %s (%s)", case["url"], exc)
        self.cases = allowed

    async def qualify_catalogue_case(self, case):
        url = case["url"]
        if not self.rules.can_fetch(USER_AGENT, url.lower()):
            raise InvalidDocumentError("Publisher restricts Delaware original")
        correction = self.catalogue_corrections.get(url)
        if not correction:
            return case
        corrected = corrected_catalogue_case(case, correction)
        # Correct identifiers before the native checkpoint sees the row, and
        # revalidate the scoped publisher bytes even for a stored opinion.
        await self.download_content(url)
        return corrected

    @override
    async def download_content(
        self, download_url: str, doctor_is_available: bool = True, media_root: str = ""
    ) -> bytes:
        if (
            not self.official_pdf.fullmatch(download_url)
            or urlsplit(download_url).netloc != "courts.delaware.gov"
            or self.rules is None
            or not self.rules.can_fetch(USER_AGENT, download_url.lower())
        ):
            raise InvalidDocumentError("Delaware original violates publisher access rules")
        await asyncio.sleep(max(0, self.next_document_request - monotonic()))
        async with self.request["session"].stream(
            "GET", download_url, headers={"User-Agent": USER_AGENT},
            timeout=35, follow_redirects=False,
        ) as response:
            self.next_document_request = monotonic() + self.request_delay
            if response.status_code in (404, 410) and "retry-after" not in response.headers:
                raise InvalidDocumentError("Delaware publisher original is unavailable")
            response.raise_for_status()
            if (
                response.headers.get("x-amzn-waf-action")
                or response.headers.get("cf-mitigated")
                or "retry-after" in response.headers
                or "text/html" in response.headers.get("content-type", "").lower()
            ):
                raise ValueError("Delaware original request received a publisher refusal")
            if re.search(r"\b(?:noindex|none)\b", response.headers.get("x-robots-tag", ""), re.I):
                raise InvalidDocumentError("Delaware publisher restricts indexing of this original")
            body = bytearray()
            async for block in response.aiter_bytes(chunk_size=65536):
                body.extend(block)
                if len(body) > MAX_ORIGINAL_BYTES:
                    raise InvalidDocumentError("Delaware publisher original exceeds the intake bound")
            self.next_document_request = monotonic() + self.request_delay
        original = self.cleanup_content(bytes(body))
        if correction := self.catalogue_corrections.get(download_url):
            if sha256(original).hexdigest() != correction["pdf_sha256"]:
                raise InvalidDocumentError("Delaware catalogue correction PDF has changed")
        return original

    async def qualify_publisher_original(self, item, original):
        host = os.environ.get("DOCTOR_HOST", "http://cl-doctor:5050")
        endpoint = MICROSERVICE_URLS["document-extract"].format(host.rstrip("/"))
        files = {"file": ("order.pdf", original, "application/pdf")}
        async with AsyncClient(trust_env=False, timeout=25) as doctor:
            output = await doctor.post(endpoint, files=files)
            output.raise_for_status()
            text = output.json().get("content")
            if isinstance(text, str) and not text.strip():
                # Request the same native OCR used later by the opinion worker.
                output = await doctor.post(
                    endpoint, files=files, params={"ocr_available": True}, timeout=120
                )
                output.raise_for_status()
                extraction = output.json()
                if extraction.get("extracted_by_ocr") is not True:
                    raise InvalidDocumentError("Delaware scan has no verified OCR extraction")
                text = extraction.get("content")
        if not isinstance(text, str) or not original_matches(
            text, item["docket_numbers"], item["case_dates"]
        ):
            raise InvalidDocumentError("Delaware original lacks matching court, docket or issue date")
