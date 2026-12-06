"""Published trial decisions from the Carbon County law journal."""
import asyncio
import re
import unicodedata
from datetime import datetime, timedelta
from time import monotonic
from urllib.parse import quote, unquote, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from juriscraper.AbstractSite import logger
from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.string_utils import normalize_dashes
from juriscraper.OpinionSiteLinear import OpinionSiteLinear

ORIGIN = "https://www.carboncourts.com"
CATALOGUE = f"{ORIGIN}/lawjournal.html"
AGENT = "Litigus Library public opinion collection"
JUDGES = {
    "jmatika": "Joseph J. Matika",
    "jnanovic": "Roger N. Nanovic",
    "jserfass": "Steven R. Serfass",
}
PDF_PATH = re.compile(r"Opinions/(jmatika|jnanovic|jserfass)/[^/?#]+[.]pdf\Z")
LISTED_DATE = re.compile(
    r"[-\s](?P<date>\d{1,2}[/-]\d{1,2}[/-]20\d{2})"
    r"(?:\s+\(Case No[.] (?P<docket>[A-Z]{2,4}-\d{1,7}-20\d{2})\))?\s*[.]?\s*$"
)
MONTH = r"January|February|March|April|May|June|July|August|September|October|November|December"
ISSUED = re.compile(rf"({MONTH})\s+(\d{{1,2}})(?:st|nd|rd|th)?\s*,?\s+(20\d{{2}})", re.I)
FILED = re.compile(rf"\bFILED\s*[:\-]?\s*({ISSUED.pattern})", re.I)
DOCKET_MARK = re.compile(r"\bNo(?P<plural>s)?\s*[.:]?\s*(?=(?:[A-Z]{2,4}\s*[-–]?\s*)?\d)", re.I)
DOCKET = re.compile(
    r"(?:[A-Z]{2,4}[ \t]*-?[ \t]*\d{1,7}(?:[ \t]*-[ \t]*|[ \t]+)20\d{2}"
    r"|\d{1,7}\s*[-]?\s*[A-Z]{2,4}\s*-?\s*\d{1,7}"
    r"|\d{2}\s*-\s*\d{3,7})(?!\w)",
    re.I,
)
BOUNDARY = re.compile(
    r"^\s*[:\- ]*(?:(?:SUPPLEMENTAL|AMENDED)\s+)?"
    r"(?:MEMORANDUM\s+)?(?:OPINION|ORDER|STATEMENT OF REASONS)"
    r"(?:\s+AND\s+ORDER)?\s*$",
    re.I | re.M,
)
CAPTION_TAG = re.compile(r"\s+\([A-Za-z][A-Za-z0-9 ./&'-]{0,60}[)}]\s*\Z")
POLICY = re.compile(r"\b(?:sealed|impounded|confidential)\s+(?:original|document|record|under|report|information)\b", re.I)


def marked_date(parts):
    month, day, year = parts
    return datetime.strptime(f"{month} {day} {year}", "%B %d %Y").date()


def document_identifiers(text, listed, judge):
    """Read the issuing line and the caption docket fields from a public original."""
    cover = unicodedata.normalize("NFKC", text[:8000]).translate(
        str.maketrans({"—": "-", "–": "-", "−": "-"})
    )
    heading = re.sub(r"[^A-Z]", "", cover[:800].upper())
    if "COURTOFCOMMONPLEASOFCARBONCOUNTY" not in heading:
        raise InvalidDocumentError("Carbon trial court heading is indeterminate")
    if POLICY.search(cover[:1700]):
        raise InvalidDocumentError("Carbon original needs access review")

    surname = re.escape(judge.rsplit(" ", 1)[-1])
    author = re.search(
        rf"^[ \t]*{surname}[ \t]*,[ \t]*(?:P[ \t]*[.]?[ \t]*)?J[ \t]*[.]?[ \t]*[-:]?[ \t]*([^\n]+)",
        cover, re.I | re.M,
    )
    boundary = BOUNDARY.search(cover)
    if not author or not boundary or boundary.start() > author.start():
        raise InvalidDocumentError("Carbon issuing line or caption boundary is indeterminate")
    signed_match = ISSUED.fullmatch(author[1].strip().rstrip("."))
    if not signed_match:
        raise InvalidDocumentError("Carbon original needs a verified signed date")
    try:
        signed = marked_date(signed_match.groups())
        filed = any(marked_date(stamp.groups()[1:]) == listed for stamp in FILED.finditer(cover[:2200]))
    except ValueError as exc:
        raise InvalidDocumentError("Carbon original has an invalid date") from exc
    if signed > listed or listed - signed > timedelta(days=3):
        raise InvalidDocumentError("Carbon register and signed date disagree")

    docket = caption_dockets(cover[:boundary.start()])
    return docket, listed if filed else signed


def docket_field(value):
    value = value.strip()
    match = DOCKET.match(value)
    if match is None:
        return None
    suffix = value[match.end():]
    if not suffix or CAPTION_TAG.fullmatch(suffix) and not DOCKET.search(suffix):
        return match[0]
    return None


def caption_dockets(caption):
    """Read each numbered group and its adjacent docket-only caption fields."""
    groups = []
    group = None
    for line in caption.splitlines():
        if marker := DOCKET_MARK.search(line):
            number = docket_field(line[marker.end():])
            if number is None:
                raise InvalidDocumentError("Carbon caption has an incomplete docket")
            group = [marker["plural"], [number]]
            groups.append(group)
            continue
        if group is None or not line.strip():
            continue

        # A continuation can be aligned with a party name and colon, or occupy
        # the far-right column by itself. Only a whole field is docket evidence.
        field = re.split(r"[ \t]{3,}", line.rsplit(":", 1)[-1].strip())[-1]
        if continuation := docket_field(field):
            group[1].append(continuation)
        elif re.match(r"(?i)^(?:[A-Z]{2,4}[ \-]*[\d?]|[\d?]{2}[ \-])", field):
            raise InvalidDocumentError("Carbon docket continuation is unreadable")
        else:
            group = None

    numbers = []
    for plural, members in groups:
        tokens = [re.sub(r"\s*-\s*|\s+", "-", value.upper()) for value in members]
        if plural and len(set(tokens)) < 2:
            raise InvalidDocumentError("Carbon plural docket label is incomplete")
        numbers.extend(tokens)
    if not numbers or len(set(numbers)) > 12:
        raise InvalidDocumentError("Carbon caption has no bounded docket identity")
    return ", ".join(dict.fromkeys(numbers))


class Site(OpinionSiteLinear):
    checkpoint_published_originals = True
    recheck_all_published_documents = True
    publisher_metadata_authoritative = True
    assess_pdf_text_density = True

    def __init__(self, *args, **kwargs):
        kwargs.update(trust_env=False, follow_redirects=False)
        kwargs.setdefault("user_agent", AGENT)
        super().__init__(*args, **kwargs)
        self.court_id = self.__module__
        self.url = CATALOGUE
        self.status = "Unpublished"
        self.publisher_original_hold_count = 0
        self.rules = None
        self.request_delay = 1.25
        self.next_request = 0.0

    @staticmethod
    def require_publisher_response(response):
        if (
            response.status_code in (401, 403, 429)
            or any(name in response.headers for name in ("retry-after", "cf-mitigated", "x-amzn-waf-action"))
        ):
            # Deliberately avoid the controller's transient transport retry.
            raise ValueError("Carbon publisher declined the request")

    async def _download(self, request_dict=None):
        if self.test_mode_enabled():
            return await super()._download(request_dict)
        if self.rules is None:
            robots_url = f"{ORIGIN}/robots.txt"
            response = await self.request["session"].get(
                robots_url, headers=self.request["headers"], timeout=15,
            )
            self.require_publisher_response(response)
            if response.status_code not in (200, 404, 410):
                response.raise_for_status()
                raise ValueError("Carbon robots policy is unavailable")
            rules = RobotFileParser(robots_url)
            if response.status_code == 200:
                if len(response.content) > 100_000 or not re.search(r"(?im)^\s*user-agent:", response.text):
                    raise ValueError("Carbon robots policy is indeterminate")
                rules.parse(response.text.splitlines())
                self.request_delay = max(self.request_delay, rules.crawl_delay(AGENT) or 0)
            else:
                if re.search(r"captcha|access denied", response.text, re.I):
                    raise ValueError("Carbon robots response is an access challenge")
                rules.parse([])
            self.rules = rules
            await asyncio.sleep(self.request_delay)
        if not self.rules.can_fetch(AGENT, self.url):
            raise ValueError("Carbon publisher excludes the register")
        payload = await super()._download(request_dict)
        self.next_request = monotonic() + self.request_delay
        return payload

    def _post_process_response(self):
        if not self.test_mode_enabled():
            self.require_publisher_response(self.request["response"])
        super()._post_process_response()

    def _get_case_dates(self):
        return [case["date"] for case in self.cases]

    async def _process_html(self):
        archive = {}
        for option in self.html.xpath("//select/option[@value]"):
            path = option.attrib["value"].strip()
            if not path.startswith("Opinions/") or path.startswith("Opinions/appellate/"):
                continue
            match = PDF_PATH.fullmatch(unquote(path))
            label = option.get("title") or "".join(option.itertext()).removesuffix(" (PDF)")
            date_match = LISTED_DATE.search(normalize_dashes(label))
            if not match or not date_match:
                self.publisher_original_hold_count += 1
                continue
            try:
                listed = datetime.strptime(date_match["date"].replace("-", "/"), "%m/%d/%Y").date()
            except ValueError:
                self.publisher_original_hold_count += 1
                continue
            url = urljoin(ORIGIN, quote(path, safe="/%"))
            row = {"name": label[:date_match.start()].strip(), "url": url, "date": listed,
                   "judge": JUDGES[match[1]], "docket": date_match["docket"] or ""}
            archive.setdefault(url, []).append(row)
        for url, rows in archive.items():
            if any(row != rows[0] for row in rows[1:]):
                self.publisher_original_hold_count += 1
                logger.warning("Carbon register repeats a URL with conflicting labels: %s", url)
            else:
                self.cases.append(rows[0])
        if not self.cases:
            raise ValueError("Carbon register returned no recognizable trial records")

    async def download_content(self, download_url, doctor_is_available=True, media_root=""):
        if self.test_mode_enabled():
            return await super().download_content(download_url, doctor_is_available, media_root)
        parts = urlsplit(download_url)
        if (
            (parts.scheme, parts.netloc, parts.query, parts.fragment) != ("https", urlsplit(ORIGIN).netloc, "", "")
            or not PDF_PATH.fullmatch(unquote(parts.path).lstrip("/"))
            or self.rules is None
            or not self.rules.can_fetch(AGENT, download_url)
        ):
            raise InvalidDocumentError("Carbon original is outside the permitted archive")
        await asyncio.sleep(max(0, self.next_request - monotonic()))
        try:
            async with self.request["session"].stream(
                "GET", download_url, headers=self.request["headers"], timeout=40,
            ) as response:
                self.require_publisher_response(response)
                if response.status_code in (404, 410):
                    raise InvalidDocumentError("Carbon original is unavailable")
                response.raise_for_status()
                if re.search(r"\b(?:noindex|none)\b", response.headers.get("x-robots-tag", ""), re.I):
                    raise InvalidDocumentError("Carbon publisher restricts indexing of this original")
                if "application/pdf" not in response.headers.get("content-type", "").lower():
                    raise ValueError("Carbon publisher returned unexpected document content")
                body = bytearray()
                async for block in response.aiter_bytes(65536):
                    body.extend(block)
                    if len(body) > 25_000_000:
                        raise InvalidDocumentError("Carbon original exceeds the document size bound")
        finally:
            self.next_request = monotonic() + self.request_delay
        original = bytes(body)
        if not original.startswith(b"%PDF-"):
            raise InvalidDocumentError("Carbon original is not a PDF")
        return original

    @staticmethod
    def publisher_docket_family(docket):
        alternatives = ["[[:space:]-]*".join(map(re.escape, part.strip().split("-")))
                        for part in docket.split(",")]
        return rf"(^|,[[:space:]]*)({'|'.join(alternatives)})([[:space:]]*,|$)"

    @staticmethod
    def identify_publisher_document(item, text):
        docket, filed = document_identifiers(text, item["case_dates"], item["judges"])
        listed_docket = item["docket_numbers"]
        if listed_docket and docket != listed_docket:
            raise InvalidDocumentError("Carbon register and original docket disagree")
        return docket, filed
