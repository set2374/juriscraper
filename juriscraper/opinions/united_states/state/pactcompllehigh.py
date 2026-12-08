"""Court-posted Lehigh trial decisions matched by the public keyword search."""

import re
from datetime import datetime, timedelta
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
MAX_SIGNING_LEAD_DAYS = 3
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
        self.cases = [
            {key: row[key] for key in ("name", "url", "date", "docket", "judge")}
            for row in rows
        ]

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
