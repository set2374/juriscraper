"""Court-posted Lehigh trial decisions matched by the public keyword search."""

import json
import logging
import os
import re
from datetime import date, datetime, timedelta
from hashlib import sha256
from stat import S_ISREG
from zoneinfo import ZoneInfo

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.lehigh_publications import LehighPublications, MAX_WINDOW_DAYS
from juriscraper.lib.string_utils import normalize_dashes

COUNTY = "COURTOFCOMMONPLEASOFLEHIGHCOUNTYPENNSYLVANIA"
CAPTION_END = re.compile(
    r"^[ \t]*(?:(?:AMENDED|MEMORANDUM|SUPPLEMENTAL)[ \t]+)*(?:OPINION|ORDER)[ \t]*$",
    re.I | re.M,
)
CIVIL = r"20[0-9]{2}-C-[0-9]{1,7}"
CRIMINAL = r"(?:CP-[0-9]{2}-)?(?:CR|MD|SA)-[0-9]{1,7}-20[0-9]{2}"
DOCKET_LABEL = re.compile(
    rf"(?:\bNos?[. \t:]*|\bConsolidated[ \t]+with[ \t]+)({CIVIL}|{CRIMINAL})(?![0-9-])",
    re.I,
)
DOCKET_NUMBER = re.compile(rf"\b({CIVIL}|{CRIMINAL})\b", re.I)
SHORT_SERIAL = re.compile(r"(?<![\w-])([0-9]{1,7})[/-](20[0-9]{2})(?![\w-])")
MONTH = (
    r"January|February|March|April|May|June|July|August|"
    r"September|October|November|December"
)
ORDER_DATE = re.compile(
    rf"^[ \t]*(?:AND[ \t]+)?NOW,?[ \t]+this[ \t]+"
    rf"(?:(?P<day>[0-9]{{1,2}})(?:st|nd|rd|th)?|_{{2,}})"
    rf"\s+day[ \t]+of\s+(?P<month>{MONTH}),?\s+(?P<year>20[0-9]{{2}})\b",
    re.I | re.M,
)
SIGNATURE = re.compile(r"^[ \t]*BY[ \t]+THE[ \t]+COURT[ \t]*:", re.I | re.M)
POLICY = re.compile(
    r"\b(?:under\s+seal|impounded|sealed|juvenile\s+(?:court|division|record|proceedings?)"
    r"|confidential\s+(?:record|report|reporter|case|party|proceedings?)|minor\s+child"
    r"|expunged|limited\s+access|redacted)\b",
    re.I,
)
VEHICLE_IMPOUNDMENT = re.compile(
    r"\b(?:the|a|an|his|her)\s+(?:vehicle|car|truck|van|automobile|suv)"
    r"(?:\s+(?:driven|operated|owned)\s+by\s+[^.!?:;]{1,65}?)?"
    r"\s+(?:was|were|had\s+been)\s+"
    r"(?:(?:later|then|subsequently)\s+)?"
    r"(?:(?:found|located|towed|seized)\s+by\s+(?:the\s+)?police\s+and\s+)?"
    r"(impounded)\b",
    re.I,
)
SEALED_APPELLATE_EXHIBITS = re.compile(
    r"^[ \t]*[0-9]+\.\s+A\s+copy\s+of\s+(?:the\s+)?appellant['’]s\s+"
    r"pre[- ]?sentence\s+investigation\s+report"
    r"(?:\s+and\s+sexually\s+violent\s+predator\s+assessment)?,?\s+"
    r"(?:submitted\s+)?for\s+review\s+by\s+the\s+superior\s+court,\s+"
    r"and\s+(?:that\s+)?said\s+reports?\s+shall\s+be\s+sealed\s+to\s+"
    r"preserve\s+(?:its|their)\s+confidentiality\s+pursuant\s+to\s+"
    r"Pa\.\s*R\.\s*Crim\.\s*P\.\s*703\.[ \t]*$",
    re.I | re.M,
)
APPELLATE_EXHIBIT_HEADING = re.compile(
    r"^[ \t]*(?:pre[- ]?sentence[ \t]+investigation[ \t]+report"
    r"|sexually[ \t]+violent[ \t]+predator[ \t]+assessment)\b",
    re.I | re.M,
)
MAX_SIGNING_LEAD_DAYS = 3
RECEIPTS_ENV = "LITIGUS_NATIVE_LEHIGH_EDITION_RECEIPTS"
MAX_RECEIPT_BYTES = 1024 * 1024
logger = logging.getLogger(__name__)
RESTRICTED_CAPTION = re.compile(
    r"\b(?:juvenile|custody|dependency|adoption|protection\s+from\s+abuse)\b",
    re.I,
)


def docket_identity(number):
    parts = number.upper().split("-")
    if len(parts) == 5:
        if parts[:2] != ["CP", "39"]:
            raise InvalidDocumentError("Lehigh original identifies another county's docket")
        parts = parts[2:]
    first, second, third = parts
    if second == "C":
        return first, second, int(third)
    return first, int(second), third


def listed_dockets(value, original_ids=()):
    ids = {docket_identity(match) for match in DOCKET_NUMBER.findall(value)}
    for serial, year in SHORT_SERIAL.findall(value):
        matches = {identity for identity in original_ids if identity[1:] == (int(serial), year)}
        if len(matches) != 1:
            raise InvalidDocumentError("Lehigh register's short docket is indeterminate")
        ids.update(matches)
    if not ids:
        raise InvalidDocumentError("Lehigh register does not identify a docket")
    return ids


def document_identifiers(item, text):
    """Bind the register filing date to a public order with a matching caption."""
    text = normalize_dashes(text).replace("\f", "\n")
    cover = text[:3200]
    if COUNTY not in re.sub(r"[^A-Z]", "", cover[:1100].upper()):
        raise InvalidDocumentError("Lehigh original has an indeterminate court heading")
    boundary = CAPTION_END.search(cover)
    if boundary is None:
        raise InvalidDocumentError("Lehigh original has an indeterminate caption boundary")
    caption = cover[:boundary.start()]
    policy_text = re.sub(r"(?m)^[ \t]*[0-9]{1,4}[ \t]*$", "", text)
    # Impounded property in a case narrative differs from an impounded record.
    policy_text = VEHICLE_IMPOUNDMENT.sub(lambda match: match[0][:-len(match[1])], policy_text)
    signature = SIGNATURE.search(policy_text)
    if signature is not None and not APPELLATE_EXHIBIT_HEADING.search(policy_text):
        # The transmission item seals its attachments. Check the signed opinion separately.
        order_end = signature.start()
        policy_text = (
            SEALED_APPELLATE_EXHIBITS.sub("\n", policy_text[:order_end])
            + policy_text[order_end:]
        )
    if POLICY.search(policy_text) or RESTRICTED_CAPTION.search(caption):
        raise InvalidDocumentError("Lehigh original has an access review marker")

    printed = {}
    for number in DOCKET_LABEL.findall(caption):
        if number.upper().startswith("CP-39-"):
            number = number[6:]
        printed[docket_identity(number)] = number.upper()
    if not 1 <= len(printed) <= 8:
        raise InvalidDocumentError("Lehigh caption has no bounded docket identity")
    declared = listed_dockets(item["docket_numbers"], printed)
    signature = SIGNATURE.search(text, boundary.end())
    order = text[:signature.start()] if signature else cover
    is_combined = re.search(r"\b(?:consolidated|joinder|joined)\b", order, re.I)
    if not declared <= printed.keys() or (declared != printed.keys() and not is_combined):
        raise InvalidDocumentError("Lehigh register and caption docket identities disagree")

    judge = item["judges"]
    surname = judge.split(",", 1)[0].strip() if "," in judge else judge.rsplit(" ", 1)[-1]
    if not surname:
        raise InvalidDocumentError("Lehigh register does not identify the judge")
    signed = re.compile(rf"\b{re.escape(surname)}[ \t]*,?[ \t]+(?:Judge\b|J[.])", re.I)
    if not any(signed.search(text[match.end():match.end() + 240]) for match in SIGNATURE.finditer(text)):
        raise InvalidDocumentError("Lehigh original lacks a matching court signature block")

    filed = item["case_dates"]
    dates = []
    for order in ORDER_DATE.finditer(text):
        day = order["day"]
        try:
            stamp = datetime.strptime(
                f"{order['month']} {day or '01'} {order['year']}", "%B %d %Y"
            ).date()
        except ValueError as error:
            raise InvalidDocumentError("Lehigh original contains an invalid order date") from error
        dates.append((stamp, day is not None))
    if not dates or any(
        not 0 <= (filed - printed_date).days <= MAX_SIGNING_LEAD_DAYS
        if explicit_day
        else (printed_date.year, printed_date.month) != (filed.year, filed.month)
        for printed_date, explicit_day in dates
    ):
        raise InvalidDocumentError("Lehigh register filing date conflicts with the original order")
    return ", ".join(printed.values()), filed


class Site(LehighPublications):
    publication_scope = "keyword_filtered"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.listed = {}

    async def _process_html(self):
        end = datetime.now(ZoneInfo("America/New_York")).date()
        rows = await self.discover_pages(end - timedelta(days=MAX_WINDOW_DAYS - 1), end)
        self.listed = {row["url"]: row for row in rows}
        duplicates = await self.reviewed_duplicates()
        if duplicates:
            logger.info("Lehigh reconciled %d reviewed duplicate copies across %d publication links",
                        len(duplicates), len(rows))
        self.cases = [
            {key: row[key] for key in ("name", "url", "date", "docket", "judge")}
            for row in rows
            if row["url"] not in duplicates
        ]

    def duplicate_receipts(self):
        path = os.environ.get(RECEIPTS_ENV)
        if not path:
            return ()
        try:
            with open(path, "rb", opener=lambda name, flags: os.open(
                name, flags | os.O_NOFOLLOW | os.O_NONBLOCK,
            )) as source:
                details = os.fstat(source.fileno())
                if not S_ISREG(details.st_mode) or details.st_uid != 0 or details.st_mode & 0o022:
                    raise ValueError("Unsafe Lehigh receipt file")
                payload = source.read(MAX_RECEIPT_BYTES + 1)
            if len(payload) > MAX_RECEIPT_BYTES:
                raise ValueError("Lehigh receipt file exceeds limit")
            packet = json.loads(payload)
            aliases = packet.get("aliases", [])
            if packet["schema_version"] != 1 or not isinstance(aliases, list) or len(aliases) > 8:
                raise ValueError("Unrecognized Lehigh receipt format")
            seen = set()
            for entry in aliases:
                if entry["court_id"] != "pactcompllehigh" or not listed_dockets(entry["docket"]):
                    raise ValueError("Invalid Lehigh receipt court or docket")
                if date.fromisoformat(entry["filed"]).isoformat() != entry["filed"]:
                    raise ValueError("Invalid Lehigh receipt filing date")
                for kind in ("canonical", "alternate"):
                    original = entry[kind]
                    url = original["url"]
                    if (
                        url in seen or not self.archive_contains_url(url)
                        or not re.fullmatch(r"[0-9a-f]{64}", original["sha256"])
                    ):
                        raise ValueError("Invalid or overlapping Lehigh receipt original")
                    seen.add(url)
            return aliases
        except (AttributeError, KeyError, OSError, TypeError, ValueError) as exc:
            raise InvalidDocumentError("Could not verify Lehigh duplicate receipts") from exc

    async def reviewed_duplicates(self):
        duplicates = set()
        for entry in self.duplicate_receipts():
            canonical, alternate = entry["canonical"], entry["alternate"]
            if any(original["url"] not in self.listed for original in (canonical, alternate)):
                continue
            filed = date.fromisoformat(entry["filed"])
            docket = entry["docket"]
            if not all(self.publisher_checkpoint_matches(original["url"], docket, filed)
                       for original in (canonical, alternate)):
                continue
            try:
                for original in (canonical, alternate):
                    body = await self.download_content(original["url"])
                    if sha256(body).hexdigest() != original["sha256"]:
                        break
                else:
                    duplicates.add(alternate["url"])
                    continue
            except InvalidDocumentError:
                # Leave both listings to the ordinary linked-original privacy and availability checks.
                pass
            logger.warning("Lehigh reviewed duplicate bytes were not verified, retaining both listings")
        return duplicates

    def publisher_checkpoint_matches(self, url, docket, filed):
        listing = self.listed.get(url)
        if listing is None or listing["date"] != filed:
            return False
        try:
            stored = listed_dockets(docket)
            return listed_dockets(listing["docket"], stored) <= stored
        except InvalidDocumentError:
            return False

    identify_publisher_document = staticmethod(document_identifiers)
