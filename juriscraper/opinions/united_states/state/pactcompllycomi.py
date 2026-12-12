"""Court-issued Lycoming County opinions distributed by the local legal journal."""

import asyncio
import re
from datetime import date, datetime, timedelta
from importlib.resources import files

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.string_utils import normalize_dashes
from juriscraper.lib.utils import read_catalogue_correction_packet
from juriscraper.PublisherOriginalSite import PublisherOriginalSite

STATE_LINE = r"(?:PENNSYLVANIA|PA)[ \t]*\.?[ \t]*"
COURT_HEADER = re.compile(
    r"^[ \t]*(?:IN\s+THE\s+)?COURT\s+OF\s+COMMON\s+PLEAS"
    r"(?:\s+(?:OF|FOR)\s+|[ \t]*,\s*|[ \t]*\n[ \t]*)LYCOMING\s+COUNTY"
    rf"(?:[ \t]*,\s*|\s+){STATE_LINE}$",
    re.I | re.M,
)
CAPTION_COLUMN = r"^[ \t]*(?:[^\n:]{1,80}[ \t]+)?:[ \t]+"
CAPTION_GAP = r"(?:[ \t]*\n){0,2}"
COURT_COLUMN_HEADER = re.compile(
    rf"{CAPTION_COLUMN}(?:IN[ \t]+THE[ \t]+)?COURT[ \t]+OF[ \t]+COMMON[ \t]+PLEAS"
    rf"(?:[ \t]+(?:OF|FOR))?[ \t]*\n{CAPTION_GAP}"
    rf"{CAPTION_COLUMN}LYCOMING[ \t]+COUNTY[ \t]*,?"
    rf"(?:[ \t]+|[ \t]*\n{CAPTION_GAP}{CAPTION_COLUMN}){STATE_LINE}$",
    re.I | re.M,
)
STATE_CRIMINAL = r"CP[ \t-]+\d{2}[ \t-]+CR[ \t-]+\d{1,7}[ \t-]+20\d{2}"
ORPHANS_NUMBER = r"OC[ \t-]+\d{2}[ \t-]+\d{2}[ \t-]+\d{1,7}"
NUMBER = (rf"(?:{STATE_CRIMINAL}|(?:CR|SA)[ \t-]*\d{{1,6}}[ \t-]+20\d{{2}}"
          r"|CV[ \t-]*(?:20\d{2}|\d{2})[ \t-]+\d{1,6}(?:,\d{3})?"
          rf"|{ORPHANS_NUMBER}|20\d{{2}}[ \t]*-[ \t]*\d{{3,6}})")
DOCKET_FIELD = re.compile(
    rf"\bNos?[ \t]*\.*[ \t]*:?[ \t]*({NUMBER})(?![\w,-])"
    rf"|^[ \t]*(?:(?:v(?:s)?\.[ \t]*|[^\n:]+[ \t]{{3,}}):)?[ \t:|]*({NUMBER})[ \t:|]*$",
    re.I | re.M,
)
CIVIL_CAPTION = re.compile(
    r"(?:^[ \t]*|[:|][ \t]*|[ \t]{3,})CIVIL[ \t]+ACTION"
    r"(?:[ \t-]+(?:LAW|(?:IN[ \t]+)?EQUITY|MANDAMUS))?[ \t:|]*$",
    re.I | re.M,
)
CRIMINAL_CAPTION = re.compile(
    r"(?:^[ \t]*|[:|][ \t]*|[ \t]{3,})CRIMINAL[ \t]+(?:DIVISION|ACTION)[ \t:|]*$",
    re.I | re.M,
)
COMMONWEALTH_CAPTION = re.compile(
    r"^[ \t]*COMMONWEALTH(?:[ \t]+OF[ \t]+(?:PENNSYLVANIA|PA\.?))?[ \t]*,?"
    r"[ \t]*(?::|$)",
    re.I | re.M,
)
LEGACY_CRIMINAL_NUMBER = r"(\d{1,6})[ \t-]+(20\d{2})(?![\w-])"
LEGACY_CRIMINAL_FIELD = re.compile(
    rf"\bNos?[ \t]*\.*[ \t]*:?[ \t]*{LEGACY_CRIMINAL_NUMBER}", re.I
)
LEGACY_CRIMINAL_DISPOSITION = re.compile(
    rf"\b(?:under|with\s+respect\s+to|as\s+to)\s+(?:the\s+)?docket\s+nos?\.?"
    rf"(?:[ \t]*:\s*|\s+){LEGACY_CRIMINAL_NUMBER}",
    re.I,
)
SHORT_CIVIL_NUMBER = r"([0-9]{2})[ \t]*-[ \t]*([0-9]{1,3},[0-9]{3}|[0-9]{2,6})(?![\w,-])"
SHORT_CIVIL_FIELD = re.compile(rf"\bNos?[ \t]*\.*[ \t]*:?[ \t]*{SHORT_CIVIL_NUMBER}", re.I)
SHORT_CIVIL_DISPOSITION = re.compile(
    rf"\b(?:under|with\s+respect\s+to|as\s+to)\s+(?:the\s+)?docket\s+nos?\.?"
    rf"(?:[ \t]*:\s*|\s+){SHORT_CIVIL_NUMBER}",
    re.I,
)
CIVIL_KEY = re.compile(r"(?:CV-)?(?:19|20)?([0-9]{2})-([0-9]{1,6})")
ORPHANS_KEY = re.compile(r"OC-([0-9]{2})-([0-9]{2})-([0-9]{1,7})")
ORPHANS_DIVISION = re.compile(r"\borphan['’]s[ \t]+court[ \t]+division\b", re.I)
ESTATE_CAPTION = re.compile(r"^[ \t]*in[ \t]+re[ \t]*:[ \t]*(?:the[ \t]+)?estate[ \t]+of\b", re.I | re.M)
ESTATE_POLICY_HOLD = re.compile(
    r"\b(?:adoption|guardianship\s+of\s+(?:a\s+)?minor|incapacitated\s+person"
    r"|minor\s+(?:child|beneficiary)|under\s+seal)\b",
    re.I,
)
ORDER_HEADING = re.compile(
    r"^[ \t:]*(?:AMENDED |SUPPLEMENTAL )?(?:MEMORANDUM[ \t]+)?"
    r"(?:OPINION|ORDER|FINDINGS OF FACT)\b",
    re.I | re.M,
)
ORDER_DATE = re.compile(
    r"^[ \t]*(?:AND NOW,?[ \t]+(?:this[ \t]+)?|ACCORDINGLY,[ \t]+this[ \t]+)"
    r"(\d{1,2})(?:st|nd|rd|th)?"
    r"[ \t]+day[ \t]+of[ \t]+([A-Z]+),?[ \t]+(20\d{2})\b",
    re.I | re.M,
)
SIGNED_DATE = r"\d{1,2}/\d{1,2}/(?:19|20)?\d{2}|[A-Z]+[ \t]+\d{1,2},[ \t]+(?:19|20)\d{2}"
SIGNATURE = re.compile(
    rf"^[ \t]*(?:DATE:[ \t]*(?P<date>{SIGNED_DATE})[ \t]{{2,}})?BY THE COURT\b[,:]?",
    re.I | re.M,
)
SIGNATURE_DATE_LABEL = re.compile(rf"DATE:[ \t]*(?P<date>{SIGNED_DATE})", re.I)
DISPOSITION_DOCKETS = re.compile(
    rf"\b(?:under|with\s+respect\s+to|as\s+to)\s+(?:the\s+)?docket\s+nos?\.?"
    rf"(?:[ \t]*:\s*|\s+)"
    rf"({NUMBER}(?:[ \t]*,[ \t\n]*(?:and\s+)?{NUMBER}|\s+and\s+{NUMBER})*)(?![\w-])",
    re.I,
)
DOCKET_NUMBER = re.compile(NUMBER, re.I)
CRIMINAL_KEY = re.compile(r"(?:CP-41-)?CR-(\d{1,7})-(20\d{2})")
SHORT_DISPOSITION_CASE = re.compile(
    r"\bin\s+case\s+(?:no\.[ \t]*)?(\d{1,7})[ \t-]+(20\d{2})(?![\w-])", re.I
)
POLICY_HOLD = re.compile(
    r"\b(?:sealed|confidential)\s+(?:record|case|document|proceeding)\b"
    r"|\b(?:juvenile\s+(?:case|court|record)|dependency proceedings)\b",
    re.I,
)
POSTED = re.compile(r"\(Posted: ([A-Za-z]+ \d{1,2})(?:st|nd|rd|th) (20\d{2})\)")


def canonical_docket(value):
    docket = re.sub(r"[ \t-]+", "-", value.upper().replace(",", ""))
    return re.sub(r"^(CR|CV|SA)(?=\d)", r"\1-", docket)


def signature_block_date(text, signer):
    """Read an adjacent Date field tied to the issuing judge's printed signature."""
    lines = [line.strip() for line in text[:500].splitlines()[:12]
             if line.strip(" \t_")]
    if not lines:
        return None
    labelled = SIGNATURE_DATE_LABEL.match(lines[0])
    if labelled:
        suffix = lines[0][labelled.end():]
        if re.match(r"_*(?:[ \t]{2,}|\t)", suffix) and signer.fullmatch(suffix.strip(" \t_")):
            return labelled["date"]
    if len(lines) >= 2 and signer.fullmatch(lines[0]):
        labelled = SIGNATURE_DATE_LABEL.fullmatch(lines[1].rstrip(" \t_"))
        if labelled:
            return labelled["date"]
    return None


def document_identifiers(text, listed, judge):
    text = normalize_dashes(text).replace("\f", "\n")
    cover = text[:2400]
    if POLICY_HOLD.search(text):
        raise InvalidDocumentError("Lycoming original has a policy review marker")
    boundary = ORDER_HEADING.search(cover)
    if not boundary:
        raise InvalidDocumentError("Lycoming document caption is indeterminate")
    caption = cover[:boundary.start()]
    heading = caption[:1200]
    if not (COURT_HEADER.search(heading) or COURT_COLUMN_HEADER.search(heading)):
        raise InvalidDocumentError("Lycoming original has an indeterminate court heading")

    numbers = {}
    for marked, unmarked in DOCKET_FIELD.findall(caption):
        numbers.setdefault(canonical_docket(marked or unmarked), None)
    legacy_criminal = (
        LEGACY_CRIMINAL_FIELD.findall(caption)
        if CRIMINAL_CAPTION.search(caption) and COMMONWEALTH_CAPTION.search(caption)
        else ()
    )
    if legacy_criminal:
        if CIVIL_CAPTION.search(caption) or any(
            number.startswith(("CV-", "SA-", "OC-")) for number in numbers
        ):
            raise InvalidDocumentError("Lycoming caption mixes civil and criminal docket identities")
        existing_criminal = {
            (int(match[1]), match[2]) for number in numbers
            if (match := CRIMINAL_KEY.fullmatch(number))
        }
        for serial, year in legacy_criminal:
            if int(serial) == 0:
                raise InvalidDocumentError("Lycoming caption has an invalid criminal docket serial")
            if (int(serial), year) not in existing_criminal and f"{serial}-{year}" not in numbers:
                numbers[f"CR-{int(serial)}-{year}"] = None
                existing_criminal.add((int(serial), year))
    if not numbers and listed.year <= 2006 and (
        CRIMINAL_CAPTION.search(caption) and COMMONWEALTH_CAPTION.search(caption) and CIVIL_CAPTION.search(caption)
    ):
        raise InvalidDocumentError("Lycoming caption mixes civil and criminal docket identities")
    short_civil = SHORT_CIVIL_FIELD.findall(caption) if CIVIL_CAPTION.search(caption) else ()
    if short_civil:
        if any(number.startswith(("CP-", "CR-", "SA-")) for number in numbers):
            raise InvalidDocumentError("Lycoming caption mixes civil and criminal docket identities")
        existing_civil = {
            (match[1], int(match[2])) for number in numbers
            if (match := CIVIL_KEY.fullmatch(number))
        }
        for year, raw_serial in short_civil:
            serial = raw_serial.replace(",", "")
            identity = (year, int(serial))
            if identity[1] == 0:
                raise InvalidDocumentError("Lycoming caption has an invalid civil docket serial")
            if identity not in existing_civil:
                numbers[f"CV-{year}-{serial}"] = None
                existing_civil.add(identity)
    short_criminal = None
    if not numbers and listed.year <= 2006 and (
        CRIMINAL_CAPTION.search(caption) and COMMONWEALTH_CAPTION.search(caption)
    ):
        printed = {
            (year, int(serial.replace(",", "")))
            for year, serial in SHORT_CIVIL_FIELD.findall(caption)
        }
        if len(printed) == 1:
            year, serial = printed.pop()
            if serial:
                short_criminal = (year, serial)
                numbers[f"CR-{year}-{serial}"] = None
    if not 1 <= len(numbers) <= 8:
        raise InvalidDocumentError("Lycoming caption lacks a bounded docket identity")
    if any(number.startswith("CP-") and not number.startswith("CP-41-") for number in numbers):
        raise InvalidDocumentError("Lycoming caption names another county's criminal docket")
    estate_numbers = [ORPHANS_KEY.fullmatch(number) for number in numbers if number.startswith("OC-")]
    if estate_numbers:
        if any(not match or match[1] != "41" or int(match[3]) == 0 for match in estate_numbers):
            raise InvalidDocumentError("Lycoming caption has an invalid Orphans' Court docket")
        if len(estate_numbers) != len(numbers) or not (
            ORPHANS_DIVISION.search(caption) and ESTATE_CAPTION.search(caption)
        ):
            raise InvalidDocumentError("Lycoming Orphans' Court docket lacks an estate caption")
        if ESTATE_POLICY_HOLD.search(text):
            raise InvalidDocumentError("Lycoming estate original has a policy review marker")

    dated_orders = list(ORDER_DATE.finditer(text))
    signatures = list(SIGNATURE.finditer(text))
    if not signatures:
        raise InvalidDocumentError("Lycoming original lacks a court signature block")
    signer_name = r"[ \t]+".join(re.escape(part) for part in judge.split())
    printed_signer = re.compile(
        rf"(?:HON\.[ \t]+)?{signer_name}[ \t]*,?[ \t]+(?:JUDGE|(?:P\.)?J\.)", re.I
    )
    signature_dates = [signature["date"] for signature in signatures]
    signature_dates.extend(
        signature_block_date(text[signature.end():signature.end() + 500], printed_signer)
        for signature in signatures
    )
    try:
        dates = {
            datetime.strptime(f"{day} {month} {year}", "%d %B %Y").date()
            for day, month, year in (order.groups() for order in dated_orders)
        }
        for value in signature_dates:
            if value is None:
                continue
            value = " ".join(value.split())
            if "/" in value:
                # The independently listed date fixes the century for a two-digit year.
                month, day, year = value.split("/")
                if len(year) == 2:
                    year = f"{listed.year // 100:02d}{year}"
                dates.add(date(int(year), int(month), int(day)))
            else:
                dates.add(datetime.strptime(value, "%B %d, %Y").date())
    except ValueError as error:
        raise InvalidDocumentError("Lycoming original has an invalid signed date") from error
    if dates != {listed}:
        raise InvalidDocumentError("Lycoming register and written order date need review")
    issuer = re.escape(judge.split()[-1])
    disposition_start = dated_orders[-1].end() if dated_orders else boundary.end()
    disposition_end = signatures[-1].start()
    if disposition_start > disposition_end:
        raise InvalidDocumentError("Lycoming order date follows the signature block")
    disposition = text[disposition_start:disposition_end]
    for reference in DISPOSITION_DOCKETS.findall(disposition):
        order_dockets = {canonical_docket(number) for number in DOCKET_NUMBER.findall(reference)}
        unmatched = order_dockets - numbers.keys()
        if short_civil:
            unmatched = {
                number for number in unmatched
                if not (match := CIVIL_KEY.fullmatch(number))
                or (match[1], int(match[2])) not in existing_civil
            }
        if legacy_criminal:
            unmatched = {
                number for number in unmatched
                if not (match := CRIMINAL_KEY.fullmatch(number))
                or (int(match[1]), match[2]) not in existing_criminal
            }
        if unmatched:
            raise InvalidDocumentError("Lycoming disposition names a docket outside its caption")
    if short_civil and any(
        (year, int(serial.replace(",", ""))) not in existing_civil
        for year, serial in SHORT_CIVIL_DISPOSITION.findall(disposition)
    ):
        raise InvalidDocumentError("Lycoming disposition names a docket outside its caption")
    if short_criminal and any(
        (year, int(serial.replace(",", ""))) != short_criminal
        for year, serial in SHORT_CIVIL_DISPOSITION.findall(disposition)
    ):
        raise InvalidDocumentError("Lycoming disposition names a docket outside its caption")
    criminal_keys = {
        (int(match[1]), match[2])
        for number in numbers
        if (match := CRIMINAL_KEY.fullmatch(number))
    }
    if criminal_keys and any(
        (int(serial), year) not in criminal_keys
        for serial, year in SHORT_DISPOSITION_CASE.findall(disposition)
    ):
        raise InvalidDocumentError("Lycoming disposition names a docket outside its caption")
    if legacy_criminal and any(
        (int(serial), year) not in criminal_keys and f"{serial}-{year}" not in numbers
        for serial, year in LEGACY_CRIMINAL_DISPOSITION.findall(disposition)
    ):
        raise InvalidDocumentError("Lycoming disposition names a docket outside its caption")
    signature_start = signatures[-1].end()
    signer = re.split(r"(?im)^[ \t]*(?:cc|copy)\s*:", text[signature_start:signature_start + 190], maxsplit=1)[0]
    if not re.search(rf"\b{issuer}\b[ \t]*,?[ \t]+(?:(?:Senior|President)[ \t]+)?Judge\b", signer, re.I):
        # Earlier orders print the judge's full name and title in a separate
        # signature column, sometimes opposite a blank Date field.
        signature_lines = "\n".join(text[signature_start:].split("\n", 10)[:10])
        signature_block = re.split(r"(?im)^[ \t]*(?:cc|copy)\s*:", signature_lines, maxsplit=1)[0]
        full_name = r"[ \t]+".join(re.escape(part) for part in judge.split())
        if not re.search(
            rf"^[ \t]*(?:Date[ \t]{{2,}})?(?:Hon\.[ \t]+)?{full_name},[ \t]*(?:P\.[ \t]*)?J\.[ \t]*$",
            signature_block,
            re.I | re.M,
        ):
            raise InvalidDocumentError("Lycoming register judge is not corroborated by the order")
    return ", ".join(numbers), listed


class Site(PublisherOriginalSite):
    archive_name = "Lycoming"
    origin = "https://www.lycolaw.org"
    catalogue = f"{origin}/lycoming-county-court-opinions"
    pdf_path = re.compile(r"uploads/opinions/[^/?#]+\.pdf", re.I)
    page_limit = 12

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.reviewed = {}
        self.matched = set()

    def filing_receipts(self):
        path = files(__package__).joinpath("lycoming-filing-dates.json")
        try:
            receipts = read_catalogue_correction_packet(str(path))
        except FileNotFoundError:
            return {}
        for url, row in receipts.items():
            if (
                not self.archive_contains_url(url)
                or not re.fullmatch(r"[0-9a-f]{64}", row["pdf_sha256"])
                or not re.fullmatch(r"(?:CV|CR)-[0-9]{2,6}-[0-9]{2,6}", row["docket"])
                or date.fromisoformat(row["filed"]) > date.today()
                or row["category"] == "Custody:"
                or not all(row[key].strip() for key in ("name", "judge", "category"))
                or date.fromisoformat(row["listed"]) > date.fromisoformat(row["posted"])
            ):
                raise InvalidDocumentError("Invalid Lycoming filing receipt")
        return receipts

    def publisher_checkpoint_sha256(self, url):
        return self.reviewed[url]["pdf_sha256"] if url in self.reviewed else None

    def publisher_checkpoint_matches(self, url, docket, filed):
        if url not in self.reviewed:
            return True
        row = self.reviewed[url]
        return url in self.matched and (docket, filed.isoformat()) == (row["docket"], row["filed"])

    async def download_content(self, download_url, doctor_is_available=True, media_root=""):
        if download_url in self.reviewed:
            # These receipts only attest stored originals. Never reuse one for new intake.
            raise InvalidDocumentError("Lycoming original requires renewed verification")
        return await super().download_content(download_url, doctor_is_available, media_root)

    def parse_register_page(self, html):
        candidates = []
        for item in html.xpath("//div[@class='opinion']"):
            def contents(selector):
                return " ".join(item.xpath(f"string({selector})").split())

            link = contents(".//span[@class='title']/a/@href")
            name = contents(".//span[@class='title']/a")
            judge = contents(".//span[@class='judge']")
            category = contents(".//span[@class='category']")
            posted = POSTED.fullmatch(contents(".//span[@class='posted']"))
            if not posted or not self.archive_contains_url(link):
                raise ValueError("Invalid decision identity in Lycoming register")
            try:
                release = datetime.strptime(" ".join(posted.groups()), "%B %d %Y").date()
                listed = datetime.strptime(contents(".//span[@class='date']"), "%m.%d.%Y").date()
            except ValueError as error:
                raise ValueError("Invalid date in Lycoming register") from error
            if release > date.today():
                raise ValueError("Future posting date in Lycoming register")

            self.matched.discard(link)
            if not name or not judge or listed > release or category == "Custody:":
                self.publisher_original_hold_count += 1
                candidate = None
            else:
                candidate = dict(name=name, date=listed, url=link, judge=judge, docket="")
                if link in self.reviewed:
                    row = self.reviewed[link]
                    if (name, judge, category, listed.isoformat(), release.isoformat()) == (
                        row["name"], row["judge"], row["category"], row["listed"], row["posted"]
                    ):
                        self.matched.add(link)
                        candidate.update(date=date.fromisoformat(row["filed"]), docket=row["docket"])
            candidates.append((release, link, candidate))
        if not candidates or any(old[0] < new[0] for old, new in zip(candidates, candidates[1:])):
            raise ValueError("Lycoming register is empty or unordered")
        return candidates

    async def _process_html(self):
        self.reviewed = self.filing_receipts()
        self.matched.clear()
        cutoff = date.today() - timedelta(days=14)
        seen = set()
        previous_posted = date.today()
        html = self.html
        initial_url = self.url
        try:
            for page in range(1, self.page_limit + 1):
                records = self.parse_register_page(html)
                if records[0][0] > previous_posted or seen.intersection(row[1] for row in records):
                    raise ValueError("Lycoming register changed during pagination")
                for posted, url, candidate in records:
                    if url in seen:
                        raise ValueError("Lycoming register repeats an original URL")
                    seen.add(url)
                    if candidate is not None:
                        self.cases.append(candidate)
                previous_posted = records[-1][0]
                if previous_posted < cutoff:
                    break
                next_url = f"{self.catalogue}?page={page + 1}"
                next_links = html.xpath("//a[contains(concat(' ',normalize-space(@class),' '),' next ')]/@href")
                if next_url not in next_links:
                    if next_links or len(records) >= 100:
                        raise ValueError("Lycoming register next-page link is inconsistent")
                    break
                await asyncio.sleep(self.request_delay)
                self.url = next_url
                html = await self._download()
            else:
                raise ValueError("Lycoming register exceeded its bounded recent window")
        finally:
            self.url = initial_url

    @staticmethod
    def publisher_docket_family(docket):
        exact = PublisherOriginalSite.publisher_docket_family(docket)
        alternatives = []
        for part in docket.split(", "):
            match = re.fullmatch(r"CV-([0-9]{2})-([0-9]{1,6})", part)
            if match:
                year, serial = match.groups()
                alternatives.append(
                    rf"(?:CV[[:space:]-]*)?(?:19|20)?{year}[[:space:]-]+0*{int(serial)}"
                )
            elif match := ORPHANS_KEY.fullmatch(part):
                county, year, serial = match.groups()
                alternatives.append(
                    rf"OC[[:space:]-]+{county}[[:space:]-]+{year}[[:space:]-]+0*{int(serial)}"
                )
            elif match := re.fullmatch(r"CR-([0-9]{2})-([0-9]{1,6})", part):
                year, serial = match.groups()
                grouped = f"{int(serial):,}".replace(",", "[[:space:]]*,[[:space:]]*")
                alternatives.append(
                    rf"(?:NO[.]?[[:space:]]*:?[[:space:]]*)?{year}[[:space:]-]+"
                    rf"(?:0*{int(serial)}|0*{grouped})"
                )
                # A later docket may label the same printed number with a
                # full year. Match it as a claimant without inferring a
                # century for the short archival docket.
                alternatives.append(
                    rf"(?:(?:CP[[:space:]-]*41[[:space:]-]*)?CR[[:space:]-]*"
                    rf"|NO[.]?[[:space:]]*:?[[:space:]]*)0*{int(serial)}"
                    rf"[[:space:]-]+(?:19|20){year}"
                )
            elif match := CRIMINAL_KEY.fullmatch(part):
                serial, year = match.groups()
                alternatives.append(
                    rf"(?:CP[[:space:]-]*41[[:space:]-]*)?CR[[:space:]-]*"
                    rf"0*{int(serial)}[[:space:]-]+{year}"
                )
        if not alternatives:
            return exact
        return rf"(?:{exact}|(^|,[[:space:]]*)({'|'.join(alternatives)})([[:space:]]*,|$))"

    @staticmethod
    def identify_publisher_document(item, text):
        return document_identifiers(text, item["case_dates"], item["judges"])
