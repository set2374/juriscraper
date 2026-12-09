"""Utah Business and Chancery Court orders from the Judiciary archive."""

import asyncio
import os
import re
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
from urllib.parse import quote, unquote, urlsplit

from httpx import AsyncClient
from typing_extensions import override

from juriscraper.lib.log_tools import make_default_logger
from juriscraper.lib.microservices_utils import MICROSERVICE_URLS
from juriscraper.OpinionSiteLinear import OpinionSiteLinear

logger = make_default_logger()
INDEX = "https://legacy.utcourts.gov/opinions/"
ORDERS = INDEX + "bc/"
YEAR_PATH = re.compile(r"bc/index(?:-(?P<year>20\d\d))?\.php")
ROW = re.compile(
    r"(?P<name>.+), Case No\. (?P<docket>\d{9}-[A-Z]{2}), "
    r"Filed (?P<filed>[A-Za-z]+ \d{1,2}, \d{4}), "
    r"(?P<year>\d{4}) Doc Seq (?P<sequence>\d+)"
)
COURT_HEADING = re.compile(r"\bBUSINESS\s*(?:AND|&)\s*CHANCERY\s+COURT\b", re.I)
DOCKET_LABEL = re.compile(
    r"\b(?:(?:CIVIL|CASE)\s+(?:NO\.?|NUMBER)|NO\.)[ :.#]*(\d{9})(?!\d)", re.I
)
SHORT_CIVIL_LABEL = re.compile(
    r"\bCIVIL(?:[ \t]+(?:NO\.?|NUMBER))?[ \t:]+(\d{8})\b", re.I
)
CAPTION_SEPARATOR = re.compile(r"\bv(?:s)?\.?\s+(?=\w)", re.I)
DOCUMENT_CAPTION_SEPARATOR = re.compile(r"^[ \t]*v(?:s)?\.?[ \t]*$", re.I | re.M)
CAPTION_FILLER = {"al", "and", "company", "corp", "et", "inc", "llc", "of", "the"}
MAX_PDF_BYTES = 15 * 1024 * 1024
MAX_ARCHIVE_BYTES = 96 * 1024 * 1024


def advertised_years(tree):
    choices = {}
    current = 0
    for option in tree.xpath("//select[@id='bc']/option[@value]"):
        url = option.get("value")
        path = url.removeprefix(INDEX)
        match = YEAR_PATH.fullmatch(path)
        label = re.fullmatch(r"(20\d\d)( \(Current\))?", option.text_content().strip())
        if not match or not label:
            raise ValueError("Unrecognized Utah Business Court year listing")
        year, is_current = label.groups()
        if year in choices or match["year"] != (None if is_current else year):
            raise ValueError("Conflicting Utah Business Court year listing")
        current += int(bool(is_current))
        choices[year] = INDEX + path
    if current != 1:
        raise ValueError("Utah Business Court archive has no unique current year")
    return choices


def catalogue_rows(tree, year):
    heading = f"Business and Chancery Court Orders By Date - {year}"
    if not any(
        node.text_content().strip() == heading for node in tree.xpath("//h2")
    ):
        raise ValueError("Utah Business Court catalogue has the wrong year heading")
    rows = {}
    for link in tree.xpath("//p/a[@href]"):
        label = " ".join(link.getparent().text_content().split())
        if not link.get("href").casefold().endswith(".pdf") and "Doc Seq" not in label:
            continue
        entry = ROW.fullmatch(label)
        if not entry:
            raise ValueError("Unrecognized Utah Business Court order row")
        date = datetime.strptime(entry["filed"], "%B %d, %Y").date()
        if date.year != int(entry["year"]):
            raise ValueError("Utah Business Court filing and sequence years disagree")
        url = link.get("href")
        parts = urlsplit(url)
        if not url.startswith(ORDERS) or parts.query or parts.fragment:
            raise ValueError("Utah Business Court original is outside the publisher archive")
        filename = unquote(parts.path.removeprefix("/opinions/bc/"))
        if not re.fullmatch(r"[^/\\?#\x00-\x1f]+\.pdf", filename, re.I):
            raise ValueError("Invalid Utah Business Court original filename")
        key = (entry["docket"], date, int(entry["sequence"]))
        case = {
            "docket": key[0],
            "date": date.isoformat(),
            "name": entry["name"],
            "url": ORDERS + quote(filename),
        }
        if rows.setdefault(key, case) != case:
            raise ValueError("Conflicting Utah Business Court catalogue rows")
    if not rows:
        raise ValueError("Utah Business Court year contains no order rows")
    return rows


def short_caption_matches(heading, catalogue_name):
    """Confirm both party names from the catalogue in their document roles."""
    catalogue_sides = CAPTION_SEPARATOR.split(catalogue_name)
    document_sides = DOCUMENT_CAPTION_SEPARATOR.split(heading, maxsplit=1)
    if len(catalogue_sides) != 2 or len(document_sides) != 2:
        return False
    for catalogue_side, document_side, role in zip(catalogue_sides, document_sides, ("Plaintiffs?", "Defendants?")):
        end_of_party = re.search(rf"\b{role}\b\s*[,.;:]|^[ \t]*{role}[ \t]*$", document_side, re.I | re.M)
        if not end_of_party:
            return False
        party = set(re.findall(r"[^\W\d_]+", catalogue_side.casefold())) - CAPTION_FILLER
        document_words = set(re.findall(r"[^\W\d_]+", document_side[:end_of_party.start()].casefold()))
        if len(party) < 2 or not party <= document_words:
            return False
    return True


def original_matches(text, docket, date, catalogue_name=""):
    heading = text.partition("\f")[0][:8000]
    court = COURT_HEADING.search(heading)
    if not court:
        return False
    number = docket.split("-")[0]
    printed = set(DOCKET_LABEL.findall(heading))
    caption = heading[court.end():][:1600]
    short_number = number[:4] + number[5:]
    if printed:
        if printed != {number}:
            return False
    elif not (
        number[4:5] == "0"
        and set(SHORT_CIVIL_LABEL.findall(caption)) == {short_number}
        and short_caption_matches(caption, catalogue_name)
    ):
        return False
    month = date.strftime("%B")
    day = f"0?{date.day}"
    number = f"0?{date.month}"
    issue_date = rf"(?:{month}\s+{day},?\s+{date.year}|{day}\s+{month}\s+{date.year}|{number}[/-]{day}[/-]{date.year})"
    stamp = r"\b(?:Dated|Signed|Filed|Entered)\s*(?::|on\s+)?\s*(?:this\s+)?"
    return bool(re.search(
        rf"(?:{stamp}{issue_date}(?!\d)|^[ \t]*{issue_date}[ \t]+\d{{1,2}}:\d{{2}}[ \t]+(?:[AP]M)\b)",
        text, re.I | re.M,
    ))


class Site(OpinionSiteLinear):
    recheck_all_published_documents = True
    checkpoint_published_originals = True
    audit_checkpoint_originals = True
    publisher_metadata_authoritative = True

    def __init__(self, *args, **kwargs):
        kwargs["follow_redirects"] = False
        super().__init__(*args, **kwargs)
        self.court_id = self.__module__
        self.url = INDEX
        self.status = "Unknown"
        self.should_have_results = True
        self.publisher_original_hold_count = 0
        self._originals = {}

    async def _publisher_original(self, url):
        await asyncio.sleep(1)
        async with self.request["session"].stream(
            "GET", url, timeout=45, follow_redirects=False,
            headers=self.request["headers"],
        ) as response:
            if response.status_code in (404, 410) and "retry-after" not in response.headers:
                return b""
            response.raise_for_status()
            body = bytearray()
            async for block in response.aiter_bytes(chunk_size=65536):
                body.extend(block)
                if len(body) > MAX_PDF_BYTES:
                    return b""
            return bytes(body) if body.startswith(b"%PDF-") else b""

    @staticmethod
    async def _original_text(client, original):
        host = os.environ.get("DOCTOR_HOST", "http://cl-doctor:5050")
        response = await client.post(
            MICROSERVICE_URLS["document-extract"].format(host.rstrip("/")),
            files={"file": ("order.pdf", original, "application/pdf")},
        )
        response.raise_for_status()
        content = response.json()["content"]
        if not isinstance(content, str):
            raise ValueError("Native document extraction returned invalid text")
        return content

    @override
    async def _process_html(self):
        rows = {}
        for year, url in advertised_years(self.html).items():
            await asyncio.sleep(1)
            for identity, case in catalogue_rows(await self._get_html_tree_by_url(url), year).items():
                if rows.setdefault(identity, case) != case:
                    raise ValueError("Utah Business Court year pages disagree on an order")

        links = defaultdict(list)
        for identity, case in rows.items():
            links[case["url"]].append((identity, case))

        total_bytes = 0
        qualified = defaultdict(list)
        async with AsyncClient(trust_env=False, timeout=30) as doctor:
            for url, candidates in links.items():
                original = await self._publisher_original(url)
                text = await self._original_text(doctor, original) if original else ""
                matches = [
                    (identity, case) for identity, case in candidates
                    if original_matches(text, *identity[:2], case["name"])
                ]
                if len(matches) == 1:
                    total_bytes += len(original)
                    if total_bytes > MAX_ARCHIVE_BYTES:
                        raise ValueError("Utah Business Court archive exceeds its native intake size bound")
                    identity, case = matches[0]
                    qualified[sha256(original).digest()].append((identity, case, original))

        verified = set()
        for matches in qualified.values():
            if len(matches) == 1:
                identity, case, original = matches[0]
                verified.add(identity)
                self._originals[case["url"]] = original
                self.cases.append(case)
        for identity in rows.keys() - verified:
            logger.warning(
                "Unverified Utah Business Court original for %s at %s", identity, rows[identity]["url"]
            )
        self.publisher_original_hold_count = len(rows) - len(verified)
        if not self.cases:
            raise ValueError("Utah Business Court catalogue has no qualified originals")

    @override
    async def download_content(
        self, download_url: str, doctor_is_available: bool = True, media_root: str = ""
    ) -> bytes:
        return self._originals[download_url]
