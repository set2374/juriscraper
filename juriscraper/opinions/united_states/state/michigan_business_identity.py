"""Qualify a Michigan Business Court original against its catalogue entry."""

import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import unquote, urlsplit

from juriscraper.lib.exceptions import InvalidDocumentError

# Michigan Supreme Court, ADM File No. 2025-01. The circuit number in a
# catalogue filename is only a candidate until the original confirms it.
CIRCUITS = {
    2: "Berrien", 3: "Wayne", 4: "Jackson", 6: "Oakland", 7: "Genesee",
    9: "Kalamazoo", 10: "Saginaw", 14: "Muskegon", 16: "Macomb", 17: "Kent",
    20: "Ottawa", 22: "Washtenaw", 30: "Ingham", 31: "St. Clair",
    37: "Calhoun", 38: "Monroe", 44: "Livingston", 48: "Allegan",
}
SPELLED_CIRCUITS = {
    "second": 2, "third": 3, "fourth": 4, "sixth": 6, "seventh": 7,
    "ninth": 9, "tenth": 10, "fourteenth": 14, "sixteenth": 16,
    "seventeenth": 17, "twentieth": 20, "twenty-second": 22,
    "thirtieth": 30, "thirty-first": 31, "thirty-seventh": 37,
    "thirty-eighth": 38, "forty-fourth": 44, "forty-eighth": 48,
}
FILENAME_CIRCUIT = re.compile(r"c-?([0o]?[1-9]|[1-5][0-9])[-_]", re.I)
DOCKET_YEAR = r"(?<![0-9A-Z])((?:19|20)?[0-9]{2})"
DOCKET_SEPARATOR = r"\s*[-_–—]\s*"
DOCKET_NUMBER_AND_CLASS = (
    r"([0-9](?:[ \t]*[0-9]){1,7})"
    rf"{DOCKET_SEPARATOR}([A-Z]{{2,4}})(-[A-Z](?![A-Z0-9]))?(?![A-Z0-9])"
)
DOCKET = re.compile(DOCKET_YEAR + DOCKET_SEPARATOR + DOCKET_NUMBER_AND_CLASS, re.I)
# Some original captions use a blank between the year and sequence. Treat a
# blank as a delimiter only when the caller checks a first-page docket label.
PRINTED_DOCKET = re.compile(
    DOCKET_YEAR + rf"(?:{DOCKET_SEPARATOR}|[ \t]{{1,2}})" + DOCKET_NUMBER_AND_CLASS, re.I
)
DECISION_HEADING = re.compile(
    r"(?:^[ \t]*(?i:opinion|decision|order|judgment|ruling)\b|(?:[ \t]{3,}|\b(?:BENCH|FINAL)\s+)"
    r"(?:OPINION|DECISION|ORDER|JUDGMENT|RULING)\b)",
    re.M,
)
DOCKET_LABEL = re.compile(
    r"\b(?:case[ \t]+no\.1(?=[ \t])"
    r"|(?:case|file|docket|civil action)\s*(?:n[o0]s?\.?|number|#)"
    r"|county\s+no\.?|no\.)\s*[:.#]?\s*(?P<prefix>[A-Z]-)?\s*$",
    re.I,
)
CIRCUIT_HEADING = re.compile(
    r"(?:\b([0-9]{1,2})(?:st|nd|rd|th)\s+|\b(" + "|".join(SPELLED_CIRCUITS) + r")\s+)"
    r"(?:judicial\s+)?circuit\s+(?:court\b|for\s+(?:the\s+)?(?:county\b|[A-Z]))",
    re.I,
)
WAYNE_CLERK = "WAYNE COUNTY CLERK"
WAYNE_CLERK_PREFIX = re.compile(r"^WAYNE COUNTY CLERK[ \t=_—-]+", re.I)
WAYNE_STAMP_TIME = re.compile(
    r"^(?P<month>[0-9]{1,2})/(?P<day>[0-9]{1,2})/(?P<year>[0-9]{4})[ \t]+"
    r"(?:[1-9]|1[0-2]):[0-5][0-9][ \t]*(?:AM|PM)\b",
    re.I,
)
WAYNE_STAMP_FILED = re.compile(r"[ \t]+FILED[ \t]+IN[ \t]*MY[ \t]+OFFICE\b", re.I)


class MissingMichiganPublisherDate(InvalidDocumentError):
    """The original had bound court and docket evidence but no verified date."""


@dataclass(frozen=True)
class Identity:
    court_id: str
    docket: str
    filed: date


def filename_identity(path):
    """Read circuit and docket candidates from the publisher's filename."""
    if not isinstance(path, str):
        return None, None
    filename = unquote(urlsplit(path).path).rsplit("/", 1)[-1]
    prefix = FILENAME_CIRCUIT.match(filename)
    if not prefix:
        return None, None
    circuit = int(prefix[1].lower().replace("o", "0"))
    return (circuit if 1 <= circuit <= 57 else None), DOCKET.match(filename, prefix.end())


def docket_key(match):
    return match[1][-2:], int("".join(match[2].split())), match[3].upper()


def docket_keys(value):
    """Read all tokens of a native Michigan docket, including a local prefix."""
    keys = set()
    for number in (value or "").split(","):
        part = re.sub(r"^[A-Z]-", "", number.strip(), flags=re.I)
        match = DOCKET.fullmatch(part)
        if match is None:
            return set()
        keys.add(docket_key(match))
    return keys


def expected_docket_keys(listed, file_docket):
    expected = {docket_key(match) for match in DOCKET.finditer(listed or "")}
    if file_docket:
        key = docket_key(file_docket)
        if expected and key not in expected:
            raise InvalidDocumentError("Michigan docket listing and publisher filename disagree")
        expected.add(key)
    return expected


def printed_dockets(header, county):
    verified = {}
    lines = header.splitlines()
    for index, line in enumerate(lines):
        for match in PRINTED_DOCKET.finditer(line):
            prefix = line[:match.start()]
            label = DOCKET_LABEL.search(prefix)
            if label is None and not prefix.strip() and index:
                label = DOCKET_LABEL.search(lines[index - 1])
            if label is None:
                continue
            if label and label[0].lower().startswith("county") and not re.search(
                rf"\b{re.escape(county)}\s+county\b", prefix, re.I
            ):
                continue
            key = docket_key(match)
            spelling = "-".join((match[1], "".join(match[2].split()), match[3].upper())) + (match[4] or "").upper()
            spelling = (label["prefix"] or "").upper() + spelling
            verified.setdefault(key, set()).add(spelling)
    return verified


def court_from_header(header):
    # Use the issuing-court caption above the parties. References to another
    # court later in the decision do not supply the issuing jurisdiction.
    top = "\n".join(line.strip() for line in header.splitlines() if line.strip())
    top_lines = top.splitlines()[:12]
    top = "\n".join(top_lines)
    has_state_caption = re.search(r"\bstate of michigan\b", header, re.I) or any(
        re.sub(r"[ \t]", "", line).casefold() == "stateofmichigan" for line in top_lines
    )
    # A stamped Macomb original can have an OCR error in the state line.
    # The clerk stamp and the separate numbered heading must both identify it.
    has_macomb_filing_heading = re.search(
        r"(?im)^FILED by Macomb County Circuit Court\b", top
    ) and re.search(r"(?im)^SIXTEENTH JUDICIAL CIRCUIT COURT[ \t]*$", top)
    if not (has_state_caption or has_macomb_filing_heading):
        return None
    courts = set()
    for circuit, county in CIRCUITS.items():
        name = re.escape(county).replace(r"\.", r"\.?")
        if re.search(
            rf"(?:\bcircuit court\b[^.\n]{{0,100}}\bcounty of\s+{name}\b"
            rf"|\bcircuit court\b[^.\n]{{0,100}}\b{name}\s+county\b"
            rf"|\b{name}\s+county\s+(?:circuit|trial)\s+court\b)",
            top, re.I,
        ):
            courts.add(circuit)
    for match in CIRCUIT_HEADING.finditer(top):
        courts.add(int(match[1]) if match[1] else SPELLED_CIRCUITS[match[2].lower()])
    if len(courts) != 1:
        return None
    circuit, = courts
    return circuit if circuit in CIRCUITS else None


def has_publisher_date(front, first_page, tail_pages, when, circuit):
    month = when.strftime("%B")
    abbreviated = when.strftime("%b")
    word = rf"(?:{month}|{abbreviated}\.?)"
    day, month_number, year = when.day, when.month, when.year
    # Whitespace is common between digits and slashes in signed PDF layers.
    numeral = rf"\b0?{month_number}\s*[/.-]\s*0?{day}\s*[/.-]\s*(?:{year}|{year % 100:02})\b"
    name = rf"\b(?:{word}\s+0?{day},?\s+{year}|0?{day}(?:st|nd|rd|th)?\s+day\s+(?:of\s+)?{word},?\s+{year})\b"
    exact = rf"(?:{numeral}|{name})"
    stamp = rf"(?m)^[ \t]*(?:FILED|ENTERED)\b[^\n]{{0,120}}(?i:{exact})"
    stamped = "\n".join(front.splitlines()[:38])
    split_stamp = (
        rf"(?m)^[ \t]*FILED by [A-Z][^\n]{{0,55}} County (?:Circuit|Trial) Court[^\n]{{0,90}}\n"
        rf"(?:[ \t]{{12,}}[^\n]{{1,140}}\n)?[ \t]*(?i:{numeral})[ \t]+"
        rf"[0-9]{{1,2}}:[0-9]{{2}}(?::[0-9]{{2}})?[ \t]+(?:AM|PM)\b"
    )
    county_stamp = (
        rf"(?m)^[ \t]*RECEIVED AND FILED [A-Z][A-Z \t.']{{2,35}}\n"
        rf"[ \t]*COUNTY CIRCUIT COURT[ -]*\n[ \t]*(?i:{numeral})[ \t]*$"
    )
    county = re.escape(CIRCUITS[circuit].upper())
    wrapped_county_stamp = (
        rf"(?m)^[ \t]*RECEIVED\s+AND\s+FILED\s+{county}\s+COUNTY\s+CIRCUIT\s+"
        rf"COURT[ \t-]*\n[ \t]*(?i:{numeral})[ \t]*$"
    )
    official_stamp = any(
        re.search(pattern, stamped)
        for pattern in (stamp, split_stamp, county_stamp, wrapped_county_stamp)
    )
    recital = rf"(?is)\bat\s+a\s+session\b(?:(?!\bpresent\b|\bwhereas\b).){{0,430}}{exact}"
    header_date = rf"(?im)^\s*(?:dated\b|date\s*:)[^\n]{{0,40}}{exact}"
    signature = re.compile(r"(?:/s/|\b(?:circuit|business)\s+(?:court\s+)?judge\b)", re.I)
    standalone = re.compile(rf"^\s*(?:(?:dated|date|signed)\s*:?\s*)?{exact}[\s._;]*$", re.I)
    kent_dated_line = re.compile(rf"[ \t]*Dated:[ \t]*{exact}[ \t]*", re.I)
    kent_signature = re.compile(
        r"^[ \t]*at Grand Rapids, Michigan\.[ \t]+Hon(?:orable)?\.?[ \t]+[A-Z][a-z]",
        re.I,
    )
    signed_day = False
    for page in tail_pages:
        lines = [line for line in page[-4200:].splitlines() if line.strip()]
        for index, line in enumerate(lines):
            if (
                circuit == 17
                and kent_dated_line.fullmatch(line)
                and index + 1 < len(lines)
                and kent_signature.search(lines[index + 1])
            ):
                signed_day = True
            if signature.search(line) and re.search(exact, line, re.I):
                signed_day = True
            if re.search(header_date, line) and re.search(r"\bHon(?:orable)?\.?[ \t]+[A-Z]", line):
                signed_day = True
            if standalone.fullmatch(line) or re.search(header_date, line):
                neighbours = lines[max(0, index - 2):index + 3]
                if any(signature.search(neighbour) for neighbour in neighbours):
                    signed_day = True
    return bool(
        official_stamp
        or re.search(recital, front)
        or re.search(header_date, "\n".join(first_page.splitlines()[:24]))
        or signed_day
    )


def wayne_clerk_stamp_matches(first_page, when, expected):
    """Match the OCR-rendered vertical clerk stamp at the top of page one."""
    if not isinstance(first_page, str):
        return False
    lines = [line.strip() for line in first_page.splitlines() if line.strip()][:3]
    if len(lines) < 2:
        return False

    if clerk := WAYNE_CLERK_PREFIX.match(lines[0]):
        timestamp, filing = lines[0][clerk.end():], lines[1]
    elif len(lines) == 3 and lines[1].upper() == WAYNE_CLERK:
        timestamp, filing = lines[0], lines[2]
    else:
        return False

    time_match = WAYNE_STAMP_TIME.match(timestamp)
    filed_match = WAYNE_STAMP_FILED.search(filing)
    return bool(
        time_match
        and filed_match
        and tuple(int(time_match[field]) for field in ("year", "month", "day"))
        == (when.year, when.month, when.day)
        and docket_keys(filing[:filed_match.start()]) == expected
    )


def identify_original(row, text, *, first_page_ocr=None):
    """Return the verified identity of an original or give a bounded hold."""
    if not isinstance(text, str) or not text.strip():
        raise InvalidDocumentError("Michigan original has no verified text")
    pages = [page for page in text.split("\f") if page.strip()]
    front = "\n".join(pages[:2])[:12000]
    header = pages[0][:6500]
    if not DECISION_HEADING.search(front) or re.search(
        r"(?im)^\s*(?:proposed|draft)\s+(?:order|opinion|judgment)\b", front
    ):
        raise InvalidDocumentError("Michigan original has no qualifying decision heading")

    circuit = court_from_header(header)
    file_circuit, file_docket = filename_identity(row.get("publisher_path"))
    hints = {value for value in (row.get("circuit"), file_circuit) if value is not None}
    session_circuits = set()
    for recital in re.finditer(r"(?is)\bat a session of\b.{0,110}", front):
        session_circuits.update(
            int(match[1]) if match[1] else SPELLED_CIRCUITS[match[2].lower()]
            for match in CIRCUIT_HEADING.finditer(recital[0])
        )
    if circuit is None or hints != {circuit} or session_circuits - hints:
        raise InvalidDocumentError("Michigan original court does not agree with its publisher identity")

    expected = expected_docket_keys(row.get("docket"), file_docket)
    document = printed_dockets(header, CIRCUITS[circuit])
    if not expected or not expected <= document.keys() or any(len(document[k]) != 1 for k in expected):
        raise InvalidDocumentError("Michigan original lacks matching labelled case numbers")
    if len(document) > len(expected) and re.search(r"\bconsolidated (?:with|cases?)\b", header, re.I):
        expected.update(document)

    when = row.get("catalogue_date")
    if not isinstance(when, date):
        raise InvalidDocumentError("Michigan original lacks a matching issue or filing date")
    if not has_publisher_date(front, header, pages[-2:], when, circuit) and not (
        circuit == 3 and wayne_clerk_stamp_matches(first_page_ocr, when, expected)
    ):
        raise MissingMichiganPublisherDate("Michigan original lacks a matching issue or filing date")
    if any(len(document[k]) != 1 for k in expected):
        raise InvalidDocumentError("Michigan original has inconsistent case-number spellings")
    docket = ", ".join(next(iter(spellings)) for key, spellings in document.items() if key in expected)
    return Identity(f"micirct{circuit}", docket, when)
