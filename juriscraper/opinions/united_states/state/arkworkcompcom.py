"""Public ALJ decisions of the Arkansas Workers' Compensation Commission."""

import asyncio
import re
from datetime import datetime
from urllib.parse import unquote, urlsplit, urlunsplit

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.PublisherOriginalSite import PublisherOriginalSite


ORIGIN = "https://labor.arkansas.gov"
CATALOGUE = f"{ORIGIN}/workers-comp/awcc-opinions"
MONTHS = (
    "January|February|March|April|May|June|July|August|September|October|November|December"
)
MONTH_FIRST = rf"(?:{MONTHS})\s*\d{{1,2}}"
DAY_FIRST = rf"\d{{1,2}}\s*(?:{MONTHS})\s+\d{{4}}"
DATE = rf"(?:{MONTH_FIRST},?\s+\d{{4}}|{DAY_FIRST})"
COVER_FILING_DATE = (
    r"(?:[A-Za-z]{3,10}\s*\d{1,2}(?:,?\s+|,-\s*)\d{4}|"
    r"\d{1,2}\s*[A-Za-z]{3,10}\s+\d{4})"
)
LISTED_DATE = re.compile(rf"({DATE})$", re.I)
COVER_DATE = re.compile(
    r"\b(?:(?:OPINION(?: (?:AND|&) ORDER| TO DISMISS WITHOUT PREJUDICE)?|ORDER)"
    rf" FILED|NUNC PRO TUNC ORDER ENTERED)\b(?:\s+({COVER_FILING_DATE})\b)?", re.I,
)
CLAIM = r"[A-Z]\d{6}"
SEPARATOR = r"(?:,\s*(?:&|and)?|&|and)"
CLAIMS = rf"{CLAIM}(?:\s*{SEPARATOR}\s*{CLAIM})*"
CLAIM_LABEL = r"(?:(?:CLAIM|A?WCC|FILE) NOS?\.?|CLAIM №S?|AWCC(?: FILE)? №)"
DOCUMENT_CLAIMS = rf"{CLAIM}(?:\s*(?:{SEPARATOR}|/)\s*{CLAIM})*"
COVER_CLAIMS = re.compile(rf"\b{CLAIM_LABEL}\s*:?\s*({DOCUMENT_CLAIMS})\b", re.I)
# Running headings may repeat just one claim or contain a mistyped number.
HEADER_NUMBER = r"[A-Z]\d{6,7}"
PAGE_HEADER = re.compile(
    rf"(?:[A-Z][A-Z.'’ -]{{0,65}}? *[-–—,] *)?(?:{CLAIM_LABEL} *:? *)?"
    rf"({HEADER_NUMBER}(?: *(?:, *(?:&|AND)?|/|&|AND) *{HEADER_NUMBER})*)(?: \d{{1,3}})?"
)
ALJ_HEARING = re.compile(r"\bHEARING BEFORE ADMINISTRATIVE LAW JUDGE ([A-Z][A-Z.' -]{2,75}?), ON\b")
ALJ_SIGNATURE = re.compile(r"\bIT IS SO ORDERED\. _+ ([A-Z][A-Z.' -]{2,75}?) ADMINISTRATIVE LAW JUDGE(?: \d+)?$")
HEARING_OFFICER = re.compile(r"\bHEARING BEFORE CHIEF ADMINISTRATIVE LAW ([A-Z][A-Z.' -]{2,75}?) ON\b")
SIGNED_ORDER = re.compile(
    r"\bIT IS SO ORDERED\. _+ HONORABLE ([A-Z][A-Z.' -]{2,75}?) "
    r"CHIEF ADMINISTRATIVE LAW JUDGE(?: \d+)?$"
)
ROWS = "//ul[contains(concat(' ', normalize-space(@class), ' '), ' month-list ')]/li/a[@href]"
# Native intake already stored these seven exact, independently verified originals.
PILOT_DIGESTS = {
    "GILLEY_MARK_H600060_20261202.pdf": "acc48265318a06ba56ec328996881051e1a3e216126ddad6b2acd1984bd425ea",
    "TAYLOR_CHERYL_H503466_20261201.pdf": "dd3bfd356b77ba51c6500135c9df652d119dec735d7e9de24d7ded12375fd06c",
    "BOLDEN_TERENCE_H406798_20261203.pdf": "761de7a9c42ba41043deef576d668f7dcdeda431ec8f3eb2e735b3b27d5daa3f",
    "KING_JOSHUA_H600157_20261203.pdf": "bfc85831f1104c3f52a24b16709d2844e64d2155bc8ffd37657886844a3e7162",
    "Vick_Jasper_H506540_20261203.pdf": "dc2e21a016b0f2685cd18e8b00b13c44b2e6a3b9d5411ca8b9da02b3e1cbcd73",
    "Russell_Timothy_H601688_20261207.pdf": "28035b1a4c826758f9dcddbb19eeb0dada579f9607f76feb3cdf489e54c8b178",
    "Mueller_Betty_H401671_H402846_20261113.pdf": "102606ab403bb65ddea81e4da314f38c71d4e80a5d81d4f2f2b118a0372f53ad",
}

# Reviewed upload paths, 2026-12-12. See runbook/2026-12-12-commission-review-holds.md.
REVIEW_HOLDS = frozenset({
    # Claim conflict
    "/wp-content/uploads/BATTLES_LYNN_H405060_20260623.pdf",
    "/wp-content/uploads/CALLOWAY_JUSTIN_H204853_20240723.pdf",
    "/wp-content/uploads/EDENS_G403779_20260720.pdf",
    "/wp-content/uploads/EDENS_JAMES_H403779_20260528.pdf",
    "/wp-content/uploads/GILMORE_TC_H406302_20250811.pdf",
    "/wp-content/uploads/Manues_Karen_G906188_20260105.pdf",
    "/wp-content/uploads/Washington_Tanji_H502463_20260528.pdf",
    # Date conflict
    "/wp-content/uploads/BONEWELL_DAVID_H404247_20260521.pdf",
    "/wp-content/uploads/BROWN_JASON_H503634_20261125.pdf",
    "/wp-content/uploads/Bailey_Shawanna_H501814_20260331.pdf",
    "/wp-content/uploads/Carrothers_Kathy_H208579_20260605.pdf",
    "/wp-content/uploads/EDDS_PAUL_H504544_20261209.pdf",
    "/wp-content/uploads/GILBERT_PERRY_H504204_H305403_20260729.pdf",
    "/wp-content/uploads/Graves_Kathy_H304915_20261204.pdf",
    "/wp-content/uploads/HOLLAND_ATHENA_H304034_20261209.pdf",
    "/wp-content/uploads/Hall_Ethel_H402327_20260330.pdf",
    "/wp-content/uploads/LYONS_GLORIA_H401311_H402897_20261007.pdf",
    "/wp-content/uploads/Scruggs_Whitney_H306164_20260604.pdf",
    "/wp-content/uploads/Stoddard_Franklin_H504160_20260420.pdf",
    "/wp-content/uploads/Thurman_Tina_H305214_20260416.pdf",
    "/wp-content/uploads/Vasquez_DeAmbriz_Graciela_H407968_20260728.pdf",
    "/wp-content/uploads/Whitlock_Sheila_H400680_20260416.pdf",
    # Document format
    "/wp-content/uploads/MCLEVAIN_DENA_H404600_20260206.pdf",
    "/wp-content/uploads/NASH_WILLIE_H407255_20260116.pdf",
    # Earlier version
    "/wp-content/uploads/CARVER_RODNEY_H503667_20260227.pdf",
    "/wp-content/uploads/PARTAIN_KAYLA_H507508_20260915.pdf",
    "/wp-content/uploads/Phillips_Anthony_H503459_20260610-1.pdf",
    "/wp-content/uploads/SHOTZMAN_JACOB_H006753_20260424.pdf",
    # Name conflict
    "/wp-content/uploads/Ausbrooks_Mark_H203317_20240109.pdf",
    "/wp-content/uploads/Elliott_Eric_H602887_20261210.pdf",
    "/wp-content/uploads/FANNON_JAMES_H305681_20260303.pdf",
    "/wp-content/uploads/HINNANT_CLIFTON_H505686_20260716.pdf",
})


def original_on_hold(url):
    return unquote(urlsplit(url).path) in REVIEW_HOLDS


def filed_date(value):
    value = value.replace(",-", " ").replace(",", "")
    value = re.sub(r"^(\d{1,2})(?=[A-Za-z])", r"\1 ", value)
    value = re.sub(r"^([A-Za-z]+)(?=\d)", r"\1 ", value)
    pattern = "%d %B %Y" if value[0].isdigit() else "%B %d %Y"
    return datetime.strptime(value, pattern).date()


def filed_date_with_witness(value, listed, url):
    try:
        return filed_date(value)
    except ValueError:
        # A printed month can omit a letter. Accept only an unambiguous
        # single-letter omission when the numeric date and dated publisher
        # filename independently agree with the official register date.
        compact = re.sub(r"[\s,\-]", "", value).upper()
        days = {str(listed.day), f"{listed.day:02d}"}
        matches = set()
        for month in MONTHS.upper().split("|"):
            for index in range(len(month)):
                shortened = month[:index] + month[index + 1:]
                if any(compact in (f"{shortened}{day}{listed.year}",
                                   f"{day}{shortened}{listed.year}") for day in days):
                    matches.add(month)
        expected = MONTHS.upper().split("|")[listed.month - 1]
        dated_path = rf"[_-]{listed:%Y%m%d}(?:-\d+)?[.]pdf$"
        if matches == {expected} and re.search(dated_path, unquote(urlsplit(url).path), re.I):
            return listed
        raise


def canonical_docket(value):
    if not re.fullmatch(CLAIMS, value, re.I):
        raise InvalidDocumentError("Arkansas Commission claim numbers are ambiguous")
    claims = re.findall(CLAIM, value.upper())
    if len(claims) != len(set(claims)):
        raise InvalidDocumentError("Arkansas Commission repeats a claim number")
    return " & ".join(sorted(claims))


def caption_words(value):
    return " ".join(re.findall(r"[A-Z0-9]+", value))


class Site(PublisherOriginalSite):
    archive_name = "Arkansas Workers' Compensation Commission"
    origin = ORIGIN
    catalogue = f"{CATALOGUE}/administrative-law-judge-opinions/"
    pdf_path = re.compile(r"wp-content/uploads/[^/]+\.pdf", re.I)
    expected_cover_role = "ADMINISTRATIVE LAW JUDGE"
    publisher_checkpoint_listing_lag_days = 0

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.status = "Unknown"
        # The publisher puts Crawl-delay before its user-agent groups.
        self.request_delay = 10

    async def _download(self, request_dict=None):
        if self.rules is None and not self.test_mode_enabled():
            await asyncio.sleep(self.request_delay)
        return await super()._download(request_dict)

    def _process_html(self):
        self.listed = {}
        conflicting = set()
        for anchor in self.html.xpath(ROWS):
            try:
                case = self.listing(anchor)
            except (InvalidDocumentError, ValueError):
                self.publisher_original_hold_count += 1
                continue
            url = case["url"]
            if url in conflicting:
                continue
            prior = self.listed.setdefault(url, case)
            if prior != case:
                # Keep the rest of the register usable when one URL is ambiguous.
                conflicting.add(url)
                del self.listed[url]
                self.publisher_original_hold_count += 1
        # Keep the complete register for reconciliation. Held uploads must
        # not consume any slots in the native rotating download budget.
        for url, case in self.listed.items():
            if original_on_hold(url):
                self.publisher_original_hold_count += 1
            else:
                self.cases.append(case)
        if not self.cases:
            raise InvalidDocumentError("Arkansas Commission catalogue contains no verified listing rows")

    def listing(self, anchor):
        if any(child.tag != "br" for child in anchor):
            raise InvalidDocumentError("Arkansas Commission listing has unverified markup")
        fields = [" ".join(field.split()) for field in anchor.xpath("text()") if field.strip()]
        parts = urlsplit(anchor.get("href"))
        if parts.netloc not in {"labor.arkansas.gov", "www.labor.arkansas.gov"}:
            raise InvalidDocumentError("Arkansas Commission listing links to a different publisher")
        url = urlunsplit(parts._replace(netloc="labor.arkansas.gov"))
        if (
            len(fields) == 4 and fields[2].startswith("AWCC#")
            and not re.search(r"AWCC#|\bVS\.|\d{4}$", fields[1], re.I)
            and re.search(r"\sVS\.\s*\S", fields[0], re.I)
        ):
            fields = [fields[0] + " " + fields[1], *fields[2:]]
        if len(fields) != 3 or not fields[1].startswith("AWCC#") or not self.archive_contains_url(url):
            raise InvalidDocumentError("Arkansas Commission listing lacks claim or original metadata")
        filed = LISTED_DATE.search(fields[2])
        name, separators = re.subn(r"\s+VS\.\s*(?=\S)", " v. ", fields[0], flags=re.I)
        if not filed or separators != 1:
            raise InvalidDocumentError("Arkansas Commission listing lacks filing date or caption")
        return {
            "name": name,
            "docket": canonical_docket(fields[1].removeprefix("AWCC#").strip()),
            "date": filed_date(filed[1]),
            "url": url,
            "status": self.status,
        }

    @staticmethod
    def publisher_original_aliases(url):
        return (
            url.replace("https://labor.arkansas.gov/", "https://www.labor.arkansas.gov/", 1),
        )

    @staticmethod
    def publisher_docket_family(docket):
        claims = "|".join(map(re.escape, docket.split(" & ")))
        return rf"(^|[^A-Z0-9])({claims})($|[^A-Z0-9])"

    def publisher_filing_matches(self, url, listed_date, filed):
        return listed_date == filed

    def publisher_checkpoint_matches(self, url, docket, filed):
        row = self.listed.get(url)
        return (
            row is not None and not original_on_hold(url)
            and row["docket"] == docket
            and self.publisher_filing_matches(url, row["date"], filed)
        )

    def publisher_checkpoint_sha256(self, url):
        if url in self.listed:
            filename = url.removeprefix(f"{ORIGIN}/wp-content/uploads/")
            return PILOT_DIGESTS.get(filename)

    def identify_publisher_document(self, item, text):
        url = item.get("download_urls")
        if not url or original_on_hold(url):
            raise InvalidDocumentError("Arkansas Commission original requires review")
        pages = iter(text.split("\f"))
        cover = " ".join(next(pages)[:3200].replace("’", "'").upper().split())
        filing = COVER_DATE.search(cover)
        # An order can quote an earlier opinion with a different claim or date.
        caption = cover[:filing.start()] if filing else ""
        identities = list(COVER_CLAIMS.finditer(caption))
        claimant = caption_words(item["case_names"].upper().split(" V. ", 1)[0])
        role_confirmed = self.expected_cover_role in cover
        issuer = bool(re.search(r"BEFORE THE ARKANSAS WORKERS' ?COMPENSATION COMMISSION\b", caption))
        if not issuer and caption.startswith("AWCC CLAIM NO.") and self.expected_cover_role == "ADMINISTRATIVE LAW JUDGE":
            hearing = ALJ_HEARING.search(cover)
            signed = ALJ_SIGNATURE.search(" ".join(text[-800:].replace("’", "'").upper().split()))
            issuer = bool(hearing and signed and hearing[1] == signed[1])
        if not role_confirmed and self.expected_cover_role == "ADMINISTRATIVE LAW JUDGE":
            # A shortened hearing title requires the same officer's signed title.
            hearing = HEARING_OFFICER.search(cover)
            closing = " ".join(text[-800:].replace("’", "'").upper().split())
            signed = SIGNED_ORDER.search(closing)
            role_confirmed = bool(hearing and signed and hearing[1] == signed[1])
        if (
            not issuer
            or not role_confirmed
            or not claimant
            or not re.search(rf"\b{re.escape(claimant)}\b", caption_words(caption[:900]))
            or not identities or not filing or not filing[1]
        ):
            raise InvalidDocumentError("Arkansas Commission original lacks matching issuing or claimant identity")
        if len(identities) > 1:
            for i, match in enumerate(identities):
                end = identities[i + 1].start() if i + 1 < len(identities) else len(caption)
                block = caption_words(caption[match.end():end])
                if not re.search(rf"\b{re.escape(claimant)} EMPLOYEE CLAIMANT\b", block):
                    raise InvalidDocumentError("Commission joint caption has inconsistent claimants")
        docket = canonical_docket(" & ".join(m[1].replace("/", "&") for m in identities))
        try:
            filed = filed_date_with_witness(filing[1], item["case_dates"], url)
        except ValueError as exc:
            raise InvalidDocumentError("Invalid Commission filing date") from exc
        if docket != item["docket_numbers"] or not self.publisher_filing_matches(
            url, item["case_dates"], filed
        ):
            raise InvalidDocumentError("Arkansas Commission original and catalogue disagree on claim or filing date")
        claims = set(docket.split(" & "))
        for page in pages:
            first_line = page.lstrip().partition("\n")[0]
            line = " ".join(first_line.upper().split())
            if line.startswith(claimant + " "):
                line = line[len(claimant) + 1:].lstrip("-–—, ")
            header = PAGE_HEADER.fullmatch(line)
            if header and not claims.issuperset(re.findall(HEADER_NUMBER, header[1])):
                raise InvalidDocumentError("Commission page header disagrees with the cover claim")
        if "NOT DESIGNATED FOR PUBLICATION" in cover[:160]:
            item["precedential_statuses"] = "Unpublished"
        return docket, filed
