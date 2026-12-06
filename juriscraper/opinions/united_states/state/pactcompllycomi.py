"""Court-issued Lycoming County opinions distributed by the local legal journal."""

import asyncio
import re
from datetime import date, datetime, timedelta
from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.string_utils import normalize_dashes
from juriscraper.PublisherOriginalSite import PublisherOriginalSite

COURT_HEADER = "INTHECOURTOFCOMMONPLEASOFLYCOMINGCOUNTYPENNSYLVANIA"
NUMBER = (r"(?:(?:CR|SA)[ \t-]*\d{1,6}[ \t-]+20\d{2}"
          r"|CV[ \t-]*(?:20\d{2}|\d{2})[ \t-]+\d{1,6}(?:,\d{3})?"
          r"|20\d{2}[ \t]*-[ \t]*\d{3,6})")
DOCKET_FIELD = re.compile(
    rf"\bNos?[ \t]*\.*[ \t]*({NUMBER})(?![\w,-])"
    rf"|^[ \t]*(?:(?:v(?:s)?\.[ \t]*|[^\n:]+[ \t]{{3,}}):)?[ \t:|]*({NUMBER})[ \t:|]*$",
    re.I | re.M,
)
ORDER_HEADING = re.compile(
    r"^[ \t:]*(?:AMENDED |SUPPLEMENTAL )?(?:MEMORANDUM[ \t]+)?"
    r"(?:OPINION|ORDER|FINDINGS OF FACT)\b",
    re.I | re.M,
)
ORDER_DATE = re.compile(
    r"^[ \t]*AND NOW,?[ \t]+(?:this[ \t]+)?(\d{1,2})(?:st|nd|rd|th)?"
    r"[ \t]+day[ \t]+of[ \t]+([A-Z]+),?[ \t]+(20\d{2})\b",
    re.I | re.M,
)
SIGNATURE = re.compile(r"^[ \t]*BY THE COURT\b[,:]?", re.I | re.M)
POLICY_HOLD = re.compile(
    r"\b(?:sealed|confidential)\s+(?:record|case|document|proceeding)\b"
    r"|\b(?:juvenile\s+(?:case|court|record)|dependency proceedings)\b",
    re.I,
)
POSTED = re.compile(r"\(Posted: ([A-Za-z]+ \d{1,2})(?:st|nd|rd|th) (20\d{2})\)")


def document_identifiers(text, listed, judge):
    text = normalize_dashes(text)
    cover = text[:2400]
    if COURT_HEADER not in re.sub(r"[^A-Z]", "", cover[:1200].upper()):
        raise InvalidDocumentError("Lycoming original has an indeterminate court heading")
    if POLICY_HOLD.search(text):
        raise InvalidDocumentError("Lycoming original has a policy review marker")
    boundary = ORDER_HEADING.search(cover)
    if not boundary:
        raise InvalidDocumentError("Lycoming document caption is indeterminate")

    numbers = {}
    for marked, unmarked in DOCKET_FIELD.findall(cover[:boundary.start()]):
        docket = re.sub(r"[ \t-]+", "-", (marked or unmarked).upper().replace(",", ""))
        docket = re.sub(r"^(CR|CV|SA)(?=\d)", r"\1-", docket)
        numbers.setdefault(docket, None)
    if not 1 <= len(numbers) <= 8:
        raise InvalidDocumentError("Lycoming caption lacks a bounded docket identity")

    try:
        dates = {
            datetime.strptime(f"{day} {month} {year}", "%d %B %Y").date()
            for day, month, year in ORDER_DATE.findall(text)
        }
    except ValueError as error:
        raise InvalidDocumentError("Lycoming original has an invalid signed date") from error
    if dates != {listed}:
        raise InvalidDocumentError("Lycoming register and written order date need review")
    signatures = list(SIGNATURE.finditer(text))
    issuer = re.escape(judge.split()[-1])
    if not signatures:
        raise InvalidDocumentError("Lycoming original lacks a court signature block")
    signature_start = signatures[-1].end()
    signer = re.split(r"(?im)^[ \t]*(?:cc|copy)\s*:", text[signature_start:signature_start + 190], maxsplit=1)[0]
    if not re.search(rf"\b{issuer}\b[ \t]*,?[ \t]+(?:(?:Senior|President)[ \t]+)?Judge\b", signer, re.I):
        raise InvalidDocumentError("Lycoming register judge is not corroborated by the order")
    return ", ".join(numbers), listed


class Site(PublisherOriginalSite):
    archive_name = "Lycoming"
    origin = "https://www.lycolaw.org"
    catalogue = f"{origin}/lycoming-county-court-opinions"
    pdf_path = re.compile(r"uploads/opinions/[^/?#]+\.pdf", re.I)
    page_limit = 12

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

            if not name or not judge or listed > release or category == "Custody:":
                self.publisher_original_hold_count += 1
                candidate = None
            else:
                candidate = dict(name=name, date=listed, url=link, judge=judge, docket="")
            candidates.append((release, link, candidate))
        if not candidates or any(old[0] < new[0] for old, new in zip(candidates, candidates[1:])):
            raise ValueError("Lycoming register is empty or unordered")
        return candidates

    async def _process_html(self):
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
    def identify_publisher_document(item, text):
        return document_identifiers(text, item["case_dates"], item["judges"])
