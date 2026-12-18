"""Native source for the Connecticut Board's public PDF registers."""

import os
import re
from collections import defaultdict
from datetime import date
from urllib.parse import parse_qsl, urljoin, urlsplit

from lxml import html

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.utils import read_catalogue_correction_packet
from juriscraper.opinions.united_states.state import connworkcompcom as board
from juriscraper.PublisherOriginalSite import PublisherOriginalSite


YEARS = frozenset(range(2013, 2020))
REGISTER = re.compile(
    r"/wcc/crb-opinions-and-annotations/crb-opinions/(201[3-9])-crb-opinions/opinions-by-case-name"
)
ADDITIONAL_ANNUAL_REGISTERS = {
    2020: "/wcc/crb-opinions-and-annotations/crb-opinions/2020-crb-opinions/opinions-by-case-name?archived=true",
    2021: "/wcc/crb-opinions-and-annotations/crb-opinions/2021-crb-opinions/opinions-by-case-name",
    2022: "/wcc/crb-opinions-and-annotations/crb-opinions/2022-crb-opinions/opinions-by-case-name?archived=true",
}
RECENT_REGISTER = "/wcc/home-news/workers-compensation-news/crb-opinions-posted"
MEDIA = re.compile(r"/wcc/-/media/wcc/crb(?:-opinions|/opinions)/")
PDF = re.compile(rf"{MEDIA.pattern}(20[0-9]{{2}})(?:/[a-z0-9_-]+)+\.pdf", re.I)
REVISION = re.compile(r"[a-f0-9]{32}", re.I)
COMPANION_WITNESSES_ENV = "LITIGUS_NATIVE_CT_CRB_ARCHIVE_COMPANIONS"
HISTORICAL_DOCKET = re.compile(r"(\b\d{4})\s+CRB[ -](?=\d{1,2}-\d{2}-\d{1,2}\b)", re.I)
CAPTION_SEPARATOR = re.compile(r"\s+v\.\s+", re.I)
COVER_END = re.compile(r"^[ \t]*(?:APPEARANCES[ \t]*:|(?:REMAND )?ORDER[ \t]*$)", re.I | re.M)


def archive_identity(value):
    if len(board.FILED.findall(value)) != 1:
        raise InvalidDocumentError("Connecticut archive lacks a single filing date")
    dockets, filed = board.dates_and_dockets(HISTORICAL_DOCKET.sub(r"\1 CRB-", value))
    normalized = []
    for docket in dockets.split(", "):
        number, _, suffix = docket.partition(" CRB-")
        district, year, month = map(int, suffix.split("-"))
        normalized.append(f"{number} CRB-{district}-{year:02d}-{month}")
    if len(normalized) != len(set(normalized)):
        raise InvalidDocumentError("Connecticut archive repeats a normalized docket")
    return ", ".join(normalized), filed


def words(value):
    return " ".join(re.findall(r"[^\W_]+", value.casefold()))


class Site(PublisherOriginalSite):
    archive_name = board.Site.archive_name
    origin = board.Site.origin
    catalogue = f"{origin}/wcc/crb-opinions-and-annotations/crb-opinions-2013-2019?archived=true"
    publication_scope = "selected_appellate_archive"
    publisher_checkpoint_listing_lag_days = 0
    publisher_docket_family = staticmethod(board.Site.publisher_docket_family)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.status = "Unknown"
        self.request_delay = 3
        self.reviewed_companions = {}

    def archive_contains_url(self, url):
        parts = urlsplit(url)
        if (parts.scheme, parts.netloc, parts.fragment) != ("https", "portal.ct.gov", ""):
            return False
        if REGISTER.fullmatch(parts.path):
            return parts.query in {"", "archived=true"}
        if parts.path + ("?" + parts.query if parts.query else "") in ADDITIONAL_ANNUAL_REGISTERS.values():
            return True
        if parts.path == RECENT_REGISTER:
            return not parts.query
        query = parse_qsl(parts.query, keep_blank_values=True)
        return bool(
            PDF.fullmatch(parts.path)
            and sorted(key for key, _ in query) == ["hash", "rev"]
            and all(REVISION.fullmatch(value) for _, value in query)
        )

    def annual_registers(self, root):
        annual = {}
        for anchor in root.xpath("//a[@href]"):
            url = urljoin(self.catalogue, anchor.get("href"))
            match = REGISTER.fullmatch(urlsplit(url).path)
            if not match or not self.archive_contains_url(url):
                continue
            if annual.setdefault(int(match[1]), url) != url:
                raise InvalidDocumentError("Connecticut archive has conflicting annual registers")
        if annual.keys() != YEARS:
            raise InvalidDocumentError("Connecticut archive does not identify every annual register")
        return annual

    def load_reviewed_companions(self):
        path = os.environ.get(COMPANION_WITNESSES_ENV)
        if not path:
            return {}
        try:
            witnesses = read_catalogue_correction_packet(path)
            article_site = board.Site()
            html_urls = set()
            required = {"html_url", "html_sha1", "html_sha256", "pdf_sha256", "docket", "date"}
            for url, witness in witnesses.items():
                filed = date.fromisoformat(witness["date"])
                dockets = witness["docket"].split(", ")
                html_url = witness["html_url"]
                if (
                    set(witness) != required
                    or not self.archive_contains_url(url)
                    or PDF.fullmatch(urlsplit(url).path) is None
                    or not article_site.archive_contains_url(html_url)
                    or html_url in html_urls
                    or filed.isoformat() != witness["date"]
                    or len(dockets) != len(set(dockets))
                    or any(not board.DOCKETS.fullmatch(docket) for docket in dockets)
                    or not re.fullmatch(r"[0-9a-f]{40}", witness["html_sha1"])
                    or any(not re.fullmatch(r"[0-9a-f]{64}", witness[key])
                           for key in ("html_sha256", "pdf_sha256"))
                ):
                    raise ValueError("Invalid reviewed Connecticut archive companion")
                html_urls.add(html_url)
            return witnesses
        except (AttributeError, KeyError, OSError, TypeError, ValueError) as exc:
            raise InvalidDocumentError("Could not verify Connecticut archive companions") from exc

    def reviewed_companion(self, url):
        witness = self.reviewed_companions.get(url)
        listing = self.listed.get(url)
        if witness and listing and (witness["docket"], witness["date"]) == (
            listing["docket"], listing["date"].isoformat()
        ):
            return witness
        return None

    def publisher_original_aliases(self, url):
        witness = self.reviewed_companion(url)
        return (witness["html_url"],) if witness else ()

    def publisher_checkpoint_companion(self, url, stored_url):
        witness = self.reviewed_companion(url)
        if witness and stored_url == witness["html_url"]:
            return witness["html_sha1"], witness["html_sha256"], witness["pdf_sha256"]
        return None

    def publisher_checkpoint_sha256(self, url):
        witness = self.reviewed_companion(url)
        return witness["pdf_sha256"] if witness else None

    async def _process_html(self):
        self.reviewed_companions = self.load_reviewed_companions()
        rows = defaultdict(list)
        registers = self.annual_registers(self.html) | {
            year: self.origin + path for year, path in ADDITIONAL_ANNUAL_REGISTERS.items()
        }
        for year, url in [*registers.items(), (None, self.origin + RECENT_REGISTER)]:
            page = html.fromstring(await self.fetch_publisher_original(url, "text/html"), parser=board.HTML_PARSER)
            for path, candidates in self.annual_rows(year, url, page).items():
                rows[path].extend(candidates)
        self.listed = {}
        self.claimants = {}
        for candidates in rows.values():
            try:
                case, claimants = self.consolidate(candidates)
            except InvalidDocumentError:
                self.publisher_original_hold_count += 1
                continue
            self.listed[case["url"]] = case
            self.claimants[case["url"]] = claimants
        if not self.listed:
            raise InvalidDocumentError("Connecticut archive has no qualified original")
        self.cases.extend(self.listed.values())

    def annual_rows(self, year, register, page):
        rows = defaultdict(list)
        for anchor in page.xpath("//a[@href]"):
            url = urljoin(register, anchor.get("href"))
            path = urlsplit(url).path.lower()
            if not (MEDIA.match(path) and path.endswith(".pdf")):
                continue
            candidate = None
            match = PDF.fullmatch(path)
            row = next((node for node in anchor.iterancestors() if node.tag in {"p", "li"}), None)
            try:
                if not self.archive_contains_url(url) or not match or row is None:
                    raise InvalidDocumentError("Connecticut archive row has an unverified original")
                docket, filed = archive_identity(board.printable(row.text_content()))
                claimant, respondent = CAPTION_SEPARATOR.split(board.printable(anchor.text_content()), maxsplit=1)
                if (
                    (year is not None and (int(match[1]) != year or filed.year != year))
                    or not words(claimant)
                    or not words(respondent)
                ):
                    raise InvalidDocumentError("Connecticut archive row has an unverified filing or caption")
                candidate = (url, docket, filed, claimant, respondent)
            except (InvalidDocumentError, ValueError):
                pass
            rows[path].append(candidate)
        if not rows:
            raise InvalidDocumentError(f"Connecticut register has no linked originals: {register}")
        return rows

    def consolidate(self, candidates):
        if None in candidates:
            raise InvalidDocumentError("Connecticut archive has an invalid listing for this original")
        ordered = list(dict.fromkeys(candidates))
        url, _, filed, _, respondent = ordered[0]
        dockets = [docket for row in ordered for docket in row[1].split(", ")]
        claimants = [row[3] for row in ordered]
        if len(dockets) != len(set(dockets)) or any(
            (row[0], row[2], words(row[4])) != (url, filed, words(respondent)) for row in ordered
        ):
            raise InvalidDocumentError("Connecticut archive listings disagree on an original's identity")
        return {
            "name": f"{' and '.join(claimants)} v. {respondent}",
            "date": filed, "docket": ", ".join(dockets), "url": url, "status": self.status,
        }, claimants

    def publisher_checkpoint_matches(self, url, docket, filed):
        row = self.listed.get(url)
        return row is not None and (row["docket"], row["date"]) == (docket, filed)

    async def download_content(self, download_url, doctor_is_available=True, media_root=""):
        if download_url not in self.listed:
            raise InvalidDocumentError("Connecticut archive original is absent from the annual register")
        return await super().download_content(download_url, doctor_is_available, media_root)

    def identify_publisher_document(self, item, text):
        parts = COVER_END.split(text[:4500], maxsplit=1)
        cover = board.printable(parts[0]).upper()
        if len(parts) != 2 or "COMPENSATION REVIEW BOARD" not in cover or "COMMISSION" not in cover:
            raise InvalidDocumentError("Connecticut archive original lacks its confirmed tribunal")
        cover_words = set(words(cover).split())
        if not all(
            set(words(claimant).split()) <= cover_words
            for claimant in self.claimants[item["download_urls"]]
        ):
            raise InvalidDocumentError("Connecticut archive original lacks the listed claimant")
        docket, filed = archive_identity(cover)
        if (docket, filed) != (item["docket_numbers"], item["case_dates"]):
            raise InvalidDocumentError("Connecticut archive original disagrees with the listed dockets or filing date")
        return docket, filed
