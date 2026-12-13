"""Qualify a Michigan Business Court original against its catalogue entry."""

import re
from dataclasses import dataclass
from datetime import date, timedelta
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
MAX_CATALOGUE_LAG_DAYS = 7

SPELLED_CIRCUITS = {
    "second": 2, "third": 3, "fourth": 4, "sixth": 6, "seventh": 7,
    "ninth": 9, "tenth": 10, "fourteenth": 14, "sixteenth": 16,
    "seventeenth": 17, "twentieth": 20, "twenty-second": 22,
    "thirtieth": 30, "thirty-first": 31, "thirty-seventh": 37,
    "thirty-eighth": 38, "forty-fourth": 44, "forty-eighth": 48,
}
FILENAME_CIRCUIT = re.compile(r"c-?([0o]?[1-9]|[1-5][0-9])[-_]", re.I)
_FILENAME_DOCKET_TAIL = r"[-_–][0-9]{1,8}[-_–][A-Z]{2,4}(?![A-Z0-9])"
_FULL_FILENAME_DOCKET = rf"(?:19|20)[0-9]{{2}}{_FILENAME_DOCKET_TAIL}"
_ARCHIVE_FILENAME_CIRCUIT = re.compile(
    r"(?:(?:corrected[-_])?opinion[-_])?c-?([0o]?[1-9]|[1-5][0-9])"
    rf"(?:[-_]|[.,][-_]?(?=(?:[0-9]{{2}}|(?:19|20)[0-9]{{2}}){_FILENAME_DOCKET_TAIL})"
    rf"|(?={_FULL_FILENAME_DOCKET}))",
    re.I,
)
_UNMARKED_FILENAME_CIRCUIT = re.compile(
    rf"(0[1-9]|[1-5][0-9])[-_](?={_FULL_FILENAME_DOCKET})", re.I
)
DOCKET = re.compile(
    r"(?<![0-9A-Z])((?:19|20)?[0-9]{2})\s*[-_–]\s*([0-9](?:[ \t]*[0-9]){1,7})"
    r"\s*[-_–]\s*([A-Z]{2,4})(-[A-Z](?![A-Z0-9]))?(?![A-Z0-9])",
    re.I,
)
PACKED_FILENAME_YEAR = re.compile(r"^((?:19|20)[0-9]{2})(?=[0-9]{6,7}[-_–][A-Z]{2,4}(?![A-Z0-9]))", re.I)
DECISION_HEADING = re.compile(
    r"(?:^[ \t]*(?i:opinion|decision|order|judgment|ruling)\b|(?:[ \t]{3,}|\b(?:BENCH|FINAL)\s+)"
    r"(?:OPINION|DECISION|ORDER|JUDGMENT|RULING)\b|"
    r"^[ \t]*(?i:findings of fact,?[ \t]+conclusions of law[ \t]+and[ \t]+verdict)\b|"
    r"(?P<consent>^[ \t]*(?i:consent[ \t]+judgment)\b|[ \t]{3,}CONSENT[ \t]+JUDGMENT\b))",
    re.M,
)
DRAFT_HEADING = re.compile(
    r"(?m)^[ \t]*(?i:proposed|draft)\s+(?i:order|opinion|judgment|findings|consent[ \t]+judgment)\b"
    r"|[ \t]{3,}(?:PROPOSED|DRAFT)[ \t]+CONSENT[ \t]+JUDGMENT\b"
)
DRAFT_LABEL = re.compile(
    r"(?im)^[ \t]*(?:proposed|draft)\s+(?:order|opinion|judgment|findings|consent[ \t]+judgment)[ \t]*$"
)
DOCKET_LABEL = re.compile(
    r"\b(?:(?:case|file|docket|civil action)\s*(?:n[o0]s?\.?|number|#)"
    r"|county\s+no\.?|no\.)\s*[:.#]?\s*(?P<prefix>[A-Z]-)?\s*$",
    re.I,
)
CIRCUIT_HEADING = re.compile(
    r"(?:\b([0-9]{1,2})[ \t]*(?:st|nd|rd|th)\s+|\b(" + "|".join(SPELLED_CIRCUITS) + r")\s+)"
    r"(?:judicial\s+)?circuit\s+(?:court\b|for\s+(?:the\s+)?(?:county\b|[A-Z]))",
    re.I,
)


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
    prefix = (
        FILENAME_CIRCUIT.match(filename)
        or _ARCHIVE_FILENAME_CIRCUIT.match(filename)
        or _UNMARKED_FILENAME_CIRCUIT.match(filename)
    )
    if not prefix:
        return None, None
    circuit = int(prefix[1].lower().replace("o", "0"))
    docket_part = filename[prefix.end():]
    # Some archive names omit the separator after the four-digit case year.
    docket = DOCKET.match(docket_part)
    if docket is None:
        docket = DOCKET.match(PACKED_FILENAME_YEAR.sub(r"\1-", docket_part, count=1))
    return (circuit if 1 <= circuit <= 57 else None), docket


def docket_key(match):
    return match[1][-2:], int("".join(match[2].split())), match[3].upper()


def docket_spelling(match):
    number = "-".join((match[1], "".join(match[2].split()), match[3].upper()))
    return number + (match[4] or "").upper()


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
        for match in DOCKET.finditer(line):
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
            spelling = (label["prefix"] or "").upper() + docket_spelling(match)
            verified.setdefault(key, set()).add(spelling)
    return verified


def wayne_scan_dockets(row, caption, file_docket):
    """Read a single scanned Wayne label only with full filename corroboration."""
    if (
        not file_docket or file_docket[4] or file_docket[3].upper() != "CB"
        or not re.fullmatch(r"20[0-9]{2}", file_docket[1])
        or not re.fullmatch(r"[0-9]{6}", file_docket[2])
        or not int(file_docket[2])
        or re.search(r"\bconsolidat\w*", caption, re.I)
        or len(re.findall(r"\b[0-9]{2,4}[-–—][0-9O]+[-–—][A-Z]{2,4}\b", caption, re.I)) != 1
        or len(re.findall(r"\b(?:case|file|docket)\s*(?:no\b|number\b|#)", caption, re.I)) != 1
    ):
        return {}
    if row.get("docket"):
        listed = DOCKET.fullmatch(row["docket"].strip())
        if (
            not listed or listed[4] or listed[1] not in (file_docket[1], file_docket[1][-2:])
            or listed[2] != file_docket[2] or listed[3].upper() != "CB"
        ):
            return {}
    label = re.search(
        r"(?m)\bCase No[.:][ \t]+([0-9]{2})[-–—](O{0,5}[0-9]{1,6})[-–—]CB[ \t]*$",
        caption,
    )
    if not label or label[1] != file_docket[1][-2:] or label[2].replace("O", "0") != file_docket[2]:
        return {}
    # A second column can share a row with a party or the rotated filing time.
    left = caption[:label.start()].rsplit("\n", 1)[-1]
    if left.strip() and not re.search(r"(?:,|\b[AP]M|\blimited liability company)[ \t]{12,}$", left):
        return {}
    # Only the docket label is normalized. The original text remains untouched.
    return printed_dockets(f"Case No. {label[1]}-{file_docket[2]}-CB", CIRCUITS[3])


def consolidated_caption_dockets(caption, expected):
    """Read number-only rows in an explicitly labelled consolidation column."""
    lines = [line for line in caption.splitlines() if line.strip()]
    verified = {}

    def number_at_column(line, column):
        if line[column - 4 : column] != "    ":
            return None
        return DOCKET.fullmatch(line[column:].rstrip().removesuffix(",").rstrip())

    for index, line in enumerate(lines[1:], start=1):
        marker = re.search(r"(?i)(?<= {4})consolidated[ \t]+with:?[ \t]*$", line)
        if marker is None:
            continue
        column = marker.start()
        lead = number_at_column(lines[index - 1], column)
        if lead is None:
            continue
        following = lines[index + 1 : index + 19]
        linked = [match for line in following if (match := number_at_column(line, column))]
        if len(linked) != 1:
            continue
        second, = linked
        keys = {docket_key(lead), docket_key(second)}
        if len(keys) == 2 and keys & expected:
            for match in (lead, second):
                verified.setdefault(docket_key(match), set()).add(docket_spelling(match))
    return verified


def clerk_stamp(header):
    """Read only an explicit issuing court and complete number on the first line."""
    first = " ".join(header.lstrip().partition("\n")[0].split())
    label = re.fullmatch(r"FILED by (.+?) County (Circuit|Trial) Court (.+)", first, re.I)
    if label and (stamp := DOCKET.fullmatch(label[3])):
        return label[1].casefold(), label[2].casefold(), docket_key(stamp)
    return None


def stamped_caption(row, header, circuit, file_docket, stamp):
    """Corroborate a damaged scan using the clerk stamp and court caption."""
    if not stamp or circuit not in CIRCUITS or circuit != row.get("circuit") or not file_docket:
        return False
    county = CIRCUITS[circuit]
    lines = [" ".join(line.split()) for line in header.splitlines() if line.strip()][:12]
    if stamp != (county.casefold(), "circuit", docket_key(file_docket)):
        return False
    key = stamp[2]
    if docket_keys(row.get("docket")) != {key} or set(printed_dockets("\n".join(lines), county)) != {key}:
        return False
    for state, venue in zip(lines, lines[1:]):
        if not re.fullmatch(r"STATE OF MIC[HIL1D-]{1,4}GAN|STA[TI1][EB] OF MICHIGAN", state, re.I):
            continue
        match = CIRCUIT_HEADING.fullmatch(venue)
        if match:
            return (int(match[1]) if match[1] else SPELLED_CIRCUITS[match[2].lower()]) == circuit
    return False


def court_from_header(header, *, stamped=False):
    # Use the issuing-court caption above the parties. References to another
    # court later in the decision do not supply the issuing jurisdiction.
    lines = [" ".join(line.split()) for line in header.splitlines() if line.strip()]
    caption = lines[:12]
    # Some PDFs split the letters of the standalone state line during extraction.
    spaced_state = any(line.replace(" ", "").casefold() == "stateofmichigan" for line in caption)
    if not stamped and not spaced_state and not re.search(r"\bstate[ \t]*of[ \t]*michigan\b", header, re.I):
        return None
    top = "\n".join(caption)
    courts = set()
    for circuit, county in CIRCUITS.items():
        name = re.escape(county).replace(r"\.", r"\.?")
        if re.search(
            rf"(?:\bcircuit court\b[^.\n]{{0,100}}\bcounty of\s+{name}\b"
            rf"|\bcircuit court\b[^.\n]{{0,100}}\b{name}\s+county\b"
            rf"|\b{name}\s+county\s+(?:circuit|trial)\s+court\b)",
            top, re.I,
        ) or re.search(
            rf"^(?:in the )?(?:business court |circuit(?: court(?:[.,;:] ?| )| ))"
            rf"for (?:the )?county of {name}\b",
            top, re.I | re.M,
        ):
            courts.add(circuit)
    for match in CIRCUIT_HEADING.finditer(top):
        courts.add(int(match[1]) if match[1] else SPELLED_CIRCUITS[match[2].lower()])
    if len(courts) != 1:
        return None
    circuit, = courts
    return circuit if circuit in CIRCUITS else None


def signed_consent_date(tail_pages, cover_judges, exact):
    """Bind a consent judgment date to an electronic signature of its caption judge."""
    if not cover_judges:
        return False
    judges = "|".join(r"[ \t]+".join(map(re.escape, name.split())) for name in sorted(cover_judges))
    signer = re.compile(rf"(?i)/s/[ \t]*(?:{judges})(?=[ \t]{{2,}}|[ \t]*$)")
    disposition = re.compile(r"(?im)^[ \t]*(?:it is )?so ordered(?: and adjudged)?[. \t]*$")
    dated = re.compile(rf"(?i)(?:^\s*|\bdated[ \t]*:[ \t]*){exact}")
    for page in tail_pages:
        ruling = disposition.search(page)
        if not ruling:
            continue
        # Limit the check to the disposition's signature block, before counsel's consent.
        block = re.split(r"(?im)^[ \t]*(?:we stipulate|approved as to|consented to by)\b",
                         page[ruling.end():], maxsplit=1)[0][:500]
        lines = [line for line in block.splitlines() if line.strip()]
        for index, line in enumerate(lines):
            if signer.search(line) and any(dated.search(part) for part in lines[max(0, index - 1):index + 2]):
                return True
    return False


def has_publisher_date(front, header, tail_pages, when, county, *, archive_layouts=False, require_issued=False):
    month = when.strftime("%B")
    abbreviated = when.strftime("%b")
    word = rf"(?:{month}|{abbreviated}\.?)"
    day, month_number, year = when.day, when.month, when.year
    # Whitespace is common between digits and slashes in signed PDF layers.
    numeral = rf"\b0?{month_number}\s*[/.-]\s*0?{day}\s*[/.-]\s*(?:{year}|{year % 100:02})\b"
    date_comma = r"(?:[ \t]*,)?"
    name = (
        rf"\b(?:{word}\s+0?{day}{date_comma}\s+{year}|"
        rf"0?{day}(?:st|nd|rd|th)?\s+day\s+(?:of\s+)?{word}"
        rf"{date_comma if archive_layouts else ',?'}\s+{year})\b"
    )
    parenthetical = rf"\({word}[ \t]+0?{day}\)[ \t]*,[ \t]*{year}\b"
    exact = rf"(?:{numeral}|{name}|{parenthetical})" if archive_layouts else rf"(?:{numeral}|{name})"
    stamp = rf"(?m)^[ \t]*(?:FILED|ENTERED)\b[^\n]{{0,120}}(?i:{exact})"
    stamped = "\n".join(header.splitlines()[:38])
    electronic_time = r"[ \t]+[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?[ \t]+(?:AM|PM)"
    split_stamp = (
        rf"(?mi)^[ \t]*FILED by {re.escape(county)} County (?:Circuit|Trial) Court[^\n]{{0,90}}\n"
        rf"(?:[ \t]{{12,}}[^\n]{{1,140}}\n)?[ \t]*{numeral}"
        rf"(?:{electronic_time}){'?' if archive_layouts else ''}[ \t]*$"
    )
    county_stamp = (
        rf"(?m)^[ \t]*RECEIVED AND FILED [A-Z][A-Z \t.']{{2,35}}\n"
        rf"[ \t]*COUNTY CIRCUIT COURT[ -]*\n[ \t]*(?i:{numeral})[ \t]*$"
    )
    circuit = next(number for number, name in CIRCUITS.items() if name == county)
    spaced_day = r"[ \t]*".join(str(day))
    # The received-filing stamp occupies its own column on stamped captions.
    # The date may share a line with a caption fragment on its left.
    received_stamp = (
        rf"(?mi)^[ \t]{{12,}}RE(?:CEIVED|[CD]['’]?D)[ \t]*(?:AND|&)[ \t]*FILED[ \t]*\n"
        rf"(?:[^\n]{{0,180}}\n){{0,3}}?"
        rf"^[^\n]{{0,150}}[ \t]{{8,}}{word}[ \t]+0?{spaced_day}[ \t]+{year}[ \t]*\n"
        rf"[ \t]{{12,}}HON\.[ \t]+[^\n]{{3,75}}\n"
        rf"^[^\n]{{0,130}}[ \t]{{8,}}{circuit}(?:st|nd|rd|th)[ \t]+CIRCUIT[ \t]+COURT[ \t]*$"
    )
    signed_clerk_stamp = (
        rf"(?mi)^[ \t]*F[ \t]*[IL][ \t]*LED[ \t]+{numeral}[ \t]*\n"
        rf"[ \t]*[A-Z][A-Z.'’\-]+(?:[ \t]+[A-Z][A-Z.'’\-]+){{1,4}}[ \t]*\n"
        rf"[ \t]*{circuit}[ \t]*(?:st|nd|rd|th)[ \t]+CIRCUIT[ \t]+COURT[ \t]*$"
    )
    official_stamp = any(re.search(pattern, stamped) for pattern in (stamp, split_stamp, county_stamp))
    if archive_layouts:
        official_stamp = official_stamp or any(
            re.search(pattern, stamped) for pattern in (received_stamp, signed_clerk_stamp)
        )
    separator = r"\s*" if archive_layouts else r"\s+"
    recital = rf"(?is)\bat{separator}a\s+session\b(?:(?!\bpresent\b|\bwhereas\b).){{0,430}}{exact}"
    # The Trial Court session template can contain broken word spacing and
    # misread superscripts in its OCR layer. Keep its county and date exact.
    split_county = r"[ \t]*".join(map(re.escape, county))
    trial_court_recital = (
        rf"(?im)^[ \t]*(?:at[ \t]+|/\\t[ \t]*)a[ \t]+sess[ \t]*ion[ \t]+of[ \t]+th[ \t]*e[ \t]+"
        rf"{split_county}[ \t]+County[ \t]+Trial[ \t]+Court[,.;]?[ \t]+he[ \t]*ld[ \t]*\n"
        rf"[ \t]*on[ \t]+the[ \t]+0?{day}(?:st|nd|rd|th|[ \t]*['’](?:\"|[ \t]+1))?"
        rf"[ \t]+(?:day|clay)[ \t]+of[ \t]+{word}{date_comma if archive_layouts else ',?'}[ \t]+{year}\b"
    )
    header_date = rf"(?im)^\s*(?:dated\b|date\s*:)[^\n]{{0,40}}{exact}"
    signature = re.compile(r"(?:/s/|\b(?:circuit|business)\s+(?:court\s+)?judge\b)", re.I)
    standalone = re.compile(rf"^\s*(?:(?:dated|date|signed)\s*:?\s*)?{exact}[\s._;]*$", re.I)
    titled_signature = re.compile(
        rf"(?im)^[ \t]*(?:(?:date|dated)[ \t]*:[ \t]*)?{exact}[ \t_]*\n"
        rf"[ \t]*(?:date[ \t]{{3,}})?[A-Z][^\n]{{0,85}}\(P[0-9]{{4,6}}\)[ \t]*\n"
        rf"[ \t]*{re.escape(county)}[ \t]+County[ \t]+(?:Trial|Business)[ \t]+Court\b"
    )
    judge_name = r"[a-z][a-z.'’-]*(?:[ \t]+[a-z][a-z.'’-]*){1,3}"
    titled_judge = re.compile(rf"\b(?:h?onorable|hon\.)[ \t]+({judge_name})", re.I)
    cover_judges = {" ".join(name.casefold().split()) for name in titled_judge.findall(stamped)}
    if require_issued:
        return official_stamp or signed_consent_date(tail_pages, cover_judges, exact)
    if archive_layouts:
        # The signature block must close the disposition on the final page.
        # Do not treat a signature date in the body as an issue date.
        footer = tail_pages[-1][-1600:]
        if re.search(r"(?im)^[ \t]*IT IS SO ORDERED\.?[ \t]*$", footer) and re.search(
            r"""(?im)^[ \t"'.]*signed by ([a-z'-]+) ([a-z'-]+)[ \t]+"""
            rf"{numeral}[ \t]+(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d"
            r"[ \t]+[a-z0-9]{6,20}[ \t]*\n"
            r"[ \t-]*Hon\.[ \t]+\1[ \t]+(?:[a-z]\.[ \t]+)?\2,[ \t]+Circuit Court Judge"
            r"\s*(?:\d{1,4}\s*)?\Z", footer,
        ):
            return True
    labelled_date = re.compile(
        rf"^[ \t]*date(?:d)?[ \t]*:[ \t]*(?:{exact}|"
        rf"{word}[ \t]+0?{spaced_day}{date_comma}[ \t]+{year})[ \t]*$",
        re.I,
    )
    venue_line = re.compile(r"^[ \t]*at [A-Z][A-Z .'-]{1,60},[ \t]+Michigan\.[ \t]*", re.I)
    numbered_signer = re.compile(rf"^[ \t]*({judge_name})[ \t]+\(?P[0-9]{{4,6}}\)?[ \t]*$", re.I)
    judge_title = re.compile(
        rf"^[ \t]*(?:(?:{circuit}(?:st|nd|rd|th)|chief)[ \t]+)?"
        r"(?:circuit(?:[ \t]+business)?|business)(?:[ \t]+court)?[ \t]+judge[ \t]*$",
        re.I,
    )
    signed_day = False
    for page in tail_pages:
        if titled_signature.search(page[-4200:]):
            signed_day = True
        lines = [line for line in page[-4200:].splitlines() if line.strip()]
        for index, line in enumerate(lines):
            if signature.search(line) and re.search(exact, line, re.I):
                signed_day = True
            if re.search(header_date, line) and re.search(r"\bHon(?:orable)?\.?[ \t]+[A-Z]", line):
                signed_day = True
            if archive_layouts and re.search(header_date, line):
                closing_judges = {
                    " ".join(name.casefold().split())
                    for name in titled_judge.findall("\n".join(lines[index : index + 3]))
                }
                if closing_judges & cover_judges:
                    signed_day = True
            if archive_layouts and cover_judges and labelled_date.fullmatch(line):
                # The signature image can leave punctuation-only lines between
                # the dated venue line and the judge's printed name or title.
                closing = [venue_line.sub("", line) for line in lines[index + 1 : index + 6]]
                closing = [line.strip() for line in closing if any(ch.isalnum() for ch in line)]
                if closing:
                    signer = titled_judge.fullmatch(closing[0])
                    if signer is None and len(closing) > 1 and judge_title.fullmatch(closing[1]):
                        signer = numbered_signer.fullmatch(closing[0])
                    if signer and " ".join(signer[1].casefold().split()) in cover_judges:
                        signed_day = True
            if standalone.fullmatch(line) or re.search(header_date, line):
                neighbours = lines[max(0, index - 2):index + 3]
                if any(signature.search(neighbour) for neighbour in neighbours):
                    signed_day = True
    return bool(
        official_stamp
        or re.search(recital, front)
        or re.search(trial_court_recital, "\n".join(front.splitlines()[:65]))
        or re.search(header_date, "\n".join(header.splitlines()[:24]))
        or signed_day
    )


def filing_date(front, header, tail_pages, listed, county, *, require_issued=False):
    """Bind a verified original date to a later public catalogue entry."""
    if not isinstance(listed, date):
        raise InvalidDocumentError("Michigan original has no catalogue date to verify")
    candidates = [listed - timedelta(days=delay) for delay in range(1, MAX_CATALOGUE_LAG_DAYS + 1)]
    # Preserve the date already supported by the standard court templates.
    # An additional clerk stamp can reflect later filing of a signed decision.
    for archive_layouts in (False, True):
        options = {"archive_layouts": archive_layouts, "require_issued": require_issued}
        if has_publisher_date(front, header, tail_pages, listed, county, **options):
            return listed
        verified = [
            day for day in candidates
            if has_publisher_date(front, header, tail_pages, day, county, **options)
        ]
        if len(verified) == 1:
            return verified[0]
        if len(verified) > 1:
            break
    raise InvalidDocumentError("Michigan original lacks a unique matching issue or filing date")


def identify_original(row, text):
    """Return the verified identity of an original or give a bounded hold."""
    if not isinstance(text, str) or not text.strip():
        raise InvalidDocumentError("Michigan original has no verified text")
    pages = [page for page in text.split("\f") if page.strip()]
    front = "\n".join(pages[:2])[:12000]
    header = pages[0][:6500]
    file_circuit, file_docket = filename_identity(row.get("publisher_path"))
    stamp = clerk_stamp(header)
    stamped = stamped_caption(row, header, file_circuit, file_docket, stamp)
    heading = DECISION_HEADING.search(front)
    consent = bool(heading and heading.group("consent"))
    if not heading and stamped and not re.search(r"(?im)^[ \t]*(?:draft|proposed)\b", header):
        heading = re.search(
            r"(?m)^[ \t]*(?:[O0][ \t]*P[ \t]*I[ \t]*N[ \t]*I[ \t]*O[ \t]*N AND ORDER"
            r"|AMENDED OPINION AND ORDER(?: CORRECTING [A-Z]+ \d{1,2}[.,] \d{4} ORDER)?)[ \t]*$",
            header,
        )
    if not heading or DRAFT_HEADING.search(front, 0, heading.end()) or DRAFT_LABEL.search(front):
        raise InvalidDocumentError("Michigan original has no qualifying decision heading")

    circuit = court_from_header(header, stamped=stamped)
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
    if decision := DECISION_HEADING.search(header):
        if not document and circuit == 3 and row.get("circuit") == file_circuit == 3:
            document = wayne_scan_dockets(row, header[:decision.start()], file_docket)
        for key, spellings in consolidated_caption_dockets(header[:decision.start()], expected).items():
            document.setdefault(key, set()).update(spellings)
    if not expected or not expected <= document.keys() or any(len(document[k]) != 1 for k in expected):
        raise InvalidDocumentError("Michigan original lacks matching labelled case numbers")
    if len(document) > len(expected) and re.search(r"\bconsolidated (?:with|cases?)\b", header, re.I):
        expected.update(document)

    if stamp:
        if stamp[0] != CIRCUITS[circuit].casefold() or stamp[2] not in expected:
            raise InvalidDocumentError("Michigan clerk stamp conflicts with the verified caption")
        # The right column on line two can contain a truncated party name.
        # Keep the left column for the existing date and posting-window checks.
        if file_docket and stamp[2] == docket_key(file_docket):
            header = re.sub(
                r"\A(\s*[^\n]+\n[ \t]*\d{1,2}/\d{1,2}/\d{4}"
                r"(?:[ \t]+\d{1,2}:\d{2}(?::\d{2})?[ \t]+[AP]M)?)"
                r"[ \t]{12,}[A-Z][A-Z &.,'’-]{2,99}(?=\n|\Z)",
                r"\1", header, count=1,
            )
    when = filing_date(front, header, pages[-2:], row.get("catalogue_date"), CIRCUITS[circuit],
                       require_issued=consent)
    if any(len(document[k]) != 1 for k in expected):
        raise InvalidDocumentError("Michigan original has inconsistent case-number spellings")
    docket = ", ".join(next(iter(spellings)) for key, spellings in document.items() if key in expected)
    return Identity(f"micirct{circuit}", docket, when)
