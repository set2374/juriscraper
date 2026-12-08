"""Published trial decisions from the Carbon County law journal."""
import os
import re
import unicodedata
from datetime import date, datetime, timedelta
from hashlib import sha256
from urllib.parse import quote, unquote, urljoin

from juriscraper.AbstractSite import logger
from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.string_utils import normalize_dashes
from juriscraper.lib.utils import read_catalogue_correction_packet
from juriscraper.PublisherOriginalSite import PublisherOriginalSite

ORIGIN = "https://www.carboncourts.com"
CATALOGUE = f"{ORIGIN}/lawjournal.html"
JUDGES = {
    "jmatika": "Joseph J. Matika",
    "jnanovic": "Roger N. Nanovic",
    "jserfass": "Steven R. Serfass",
}
PDF_PATH = re.compile(r"Opinions/(jmatika|jnanovic|jserfass)/[^/?#]+[.]pdf\Z")
LISTED_DATE = re.compile(
    r"[-\s](?P<date>\d{1,2}[/-]\d{1,2}[/-]20\d{2})"
    r"(?:\s+\(Case No[.] (?P<docket>[A-Z]{2,4}-\d{1,7}-20\d{2})\))?"
    r"(?:\s+(?P<edition>(?i:AMENDED)))?\s*[.]?\s*$"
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
    r"(?:(?:MEMORANDUM\s+)?(?:OPINION|ORDER|STATEMENT OF REASONS)"
    r"(?:\s+AND\s+ORDER)?|DECISION\s+AND\s+ORDER\s+OF\s+COURT)\s*$",
    re.I | re.M,
)
SYLLABUS_TOPIC = re.compile(r"^[ \t]*(?:CIVIL|CRIMINAL)[ \t]+LAW[ \t]*-[ \t]*\S", re.I | re.M)
PREFIXED_DOCKET = re.compile(r"([A-Z]{2,4})-(\d{1,7})-(20\d{2})\Z")
CAPTION_TAG = re.compile(r"\s+\([A-Za-z][A-Za-z0-9 ./&'-]{0,60}[)}]\s*\Z")
POLICY = re.compile(r"\b(?:sealed|impounded|confidential)\s+(?:original|document|record|under|report|information)\b", re.I)
COURT_HEADING = "COURTOFCOMMONPLEASOFCARBONCOUNTY"
CAPTION_CHARS = 8_000
LEADING_PAGES = 6


def marked_date(parts):
    month, day, year = parts
    return datetime.strptime(f"{month} {day} {year}", "%B %d %Y").date()


def has_court_heading(text):
    return COURT_HEADING in re.sub(r"[^A-Z]", "", text[:800].upper())


def docket_keys(dockets):
    """Compare type-first and serial-first printings of the same docket."""
    return {PREFIXED_DOCKET.sub(r"\2-\1-\3", docket) for docket in dockets.split(", ")}


def opinion_after_syllabus(text, issuing_line):
    """Require a repeated court docket on the syllabus and the signed page."""
    pages = text.split("\f", LEADING_PAGES)[:LEADING_PAGES]
    candidates = []
    for page in pages[1:]:
        page = page[:CAPTION_CHARS]
        boundary = BOUNDARY.search(page)
        author = issuing_line.search(page)
        if has_court_heading(page) and boundary and author and boundary.start() < author.start():
            candidates.append((page, boundary, author))
    if len(candidates) != 1:
        raise InvalidDocumentError("Carbon issuing line or caption boundary is indeterminate")
    opinion, boundary, author = candidates[0]
    if POLICY.search(opinion[:1700]):
        raise InvalidDocumentError("Carbon original needs access review")
    docket = caption_dockets(opinion[:boundary.start()])
    syllabus = pages[0][:CAPTION_CHARS]
    topic = SYLLABUS_TOPIC.search(syllabus)
    if topic:
        syllabus = syllabus[:topic.start()]
    if docket_keys(caption_dockets(syllabus)) != docket_keys(docket):
        raise InvalidDocumentError("Carbon syllabus and signed caption dockets disagree")
    return opinion, author, docket


def document_identifiers(text, listed, judge):
    """Read the issuing line and the caption docket fields from a public original."""
    normalized = unicodedata.normalize("NFKC", text[:CAPTION_CHARS * LEADING_PAGES]).translate(
        str.maketrans({"—": "-", "–": "-", "−": "-"})
    )
    cover = normalized[:CAPTION_CHARS]
    if not has_court_heading(cover):
        raise InvalidDocumentError("Carbon trial court heading is indeterminate")
    if POLICY.search(cover[:1700]):
        raise InvalidDocumentError("Carbon original needs access review")

    surname = r"[ \t]*".join(map(re.escape, judge.rsplit(" ", 1)[-1]))
    issuing_line = re.compile(
        rf"^[ \t]*{surname}[ \t]*,[ \t]*(?:P[ \t]*[.]?[ \t]*)?J[ \t]*[.]?[ \t]*[-:,]?[ \t]*([^\n]+)",
        re.I | re.M,
    )
    author = issuing_line.search(cover)
    boundary = BOUNDARY.search(cover)
    topic = SYLLABUS_TOPIC.search(cover.split("\f", 1)[0])
    if (
        not author or not boundary or boundary.start() > author.start()
        or (topic and topic.start() < boundary.start())
    ):
        cover, author, docket = opinion_after_syllabus(normalized, issuing_line)
    else:
        docket = caption_dockets(cover[:boundary.start()])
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


class Site(PublisherOriginalSite):
    archive_name = "Carbon"
    origin = ORIGIN
    catalogue = CATALOGUE
    pdf_path = PDF_PATH

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.reviewed_originals = {}

    def read_catalogue_corrections(self):
        path = os.environ.get("LITIGUS_NATIVE_PA_CARBON_CATALOGUE_CORRECTIONS")
        if not path:
            return {}
        try:
            corrections = read_catalogue_correction_packet(path)
            for url, reviewed in corrections.items():
                if (
                    not self.archive_contains_url(url)
                    or not re.fullmatch(r"[0-9a-f]{64}", reviewed["pdf_sha256"])
                    or not all(
                        isinstance(reviewed[key], str) and reviewed[key].strip()
                        for key in ("label", "caption")
                    )
                    or date.fromisoformat(reviewed["date"]).isoformat() != reviewed["date"]
                    or caption_dockets("\n".join(f"No. {part}" for part in reviewed["docket"].split(", ")))
                    != reviewed["docket"]
                ):
                    raise ValueError("Invalid reviewed Carbon original identity")
            return corrections
        except (AttributeError, KeyError, OSError, TypeError, ValueError) as exc:
            raise InvalidDocumentError("Could not verify Carbon catalogue corrections") from exc

    def publisher_checkpoint_sha256(self, url):
        reviewed = self.reviewed_originals.get(url)
        return reviewed["pdf_sha256"] if reviewed else None

    def publisher_checkpoint_matches(self, url, docket, filed):
        reviewed = self.reviewed_originals.get(url)
        return not reviewed or (docket, filed.isoformat()) == (reviewed["docket"], reviewed["date"])

    async def download_content(self, download_url, doctor_is_available=True, media_root=""):
        content = await super().download_content(download_url, doctor_is_available, media_root)
        digest = self.publisher_checkpoint_sha256(download_url)
        if digest and sha256(content).hexdigest() != digest:
            raise InvalidDocumentError("Reviewed Carbon original has changed")
        return content

    async def _process_html(self):
        archive = {}
        self.reviewed_originals = {}
        corrections = self.read_catalogue_corrections()
        stale_corrections = set()
        for option in self.html.xpath("//select/option[@value]"):
            path = option.attrib["value"].strip()
            if not path.startswith("Opinions/") or path.startswith("Opinions/appellate/"):
                continue
            match = PDF_PATH.fullmatch(unquote(path))
            label = option.get("title") or "".join(option.itertext()).removesuffix(" (PDF)")
            if not match:
                self.publisher_original_hold_count += 1
                continue
            url = urljoin(ORIGIN, quote(path, safe="/%"))
            reviewed = corrections.get(url)
            if reviewed:
                if " ".join(label.split()) != reviewed["label"]:
                    stale_corrections.add(url)
                    continue
                row = {"name": reviewed["caption"], "url": url,
                       "date": date.fromisoformat(reviewed["date"]),
                       "judge": JUDGES[match[1]], "docket": reviewed["docket"]}
                archive.setdefault(url, []).append((row, "reviewed"))
                continue
            date_match = LISTED_DATE.search(normalize_dashes(label))
            if not date_match:
                self.publisher_original_hold_count += 1
                continue
            try:
                listed = datetime.strptime(date_match["date"].replace("-", "/"), "%m/%d/%Y").date()
            except ValueError:
                self.publisher_original_hold_count += 1
                continue
            row = {"name": label[:date_match.start()].strip(), "url": url, "date": listed,
                   "judge": JUDGES[match[1]], "docket": date_match["docket"] or ""}
            edition = (date_match["edition"] or "").upper()
            archive.setdefault(url, []).append((row, edition))
        self.publisher_original_hold_count += len(stale_corrections - archive.keys())
        for url, rows in archive.items():
            if url in stale_corrections or any(row != rows[0] for row in rows[1:]):
                self.publisher_original_hold_count += 1
                logger.warning("Carbon register repeats a URL with conflicting labels: %s", url)
            else:
                self.cases.append(rows[0][0])
                if url in corrections:
                    self.reviewed_originals[url] = corrections[url]
        if not self.cases:
            raise ValueError("Carbon register returned no recognizable trial records")

    def identify_publisher_document(self, item, text):
        url = item["download_urls"]
        if reviewed := self.reviewed_originals.get(url):
            if (
                not self.publisher_checkpoint_matches(url, item["docket_numbers"], item["case_dates"])
                or not has_court_heading(text)
                or POLICY.search(text[:1700])
            ):
                raise InvalidDocumentError("Reviewed Carbon original has conflicting metadata")
            return reviewed["docket"], item["case_dates"]
        docket, filed = document_identifiers(text, item["case_dates"], item["judges"])
        listed_docket = item["docket_numbers"]
        if listed_docket and docket != listed_docket:
            raise InvalidDocumentError("Carbon register and original docket disagree")
        return docket, filed
