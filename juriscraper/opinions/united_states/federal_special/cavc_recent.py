"""Recent nonprecedential decisions of the Court of Appeals for Veterans Claims."""

from datetime import datetime
import json
import os
import re
from tempfile import NamedTemporaryFile
from urllib.parse import parse_qs, urlsplit
from xml.etree import ElementTree

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.utils import check_download_url, check_empty_downloaded_file, check_expected_content_types
from juriscraper.OpinionSiteLinear import OpinionSiteLinear

ATOM = {"atom": "http://www.w3.org/2005/Atom"}
RECENT = "https://www.uscourts.cavc.gov/data/recentdecisions.rss"
EFILE = "https://efiling.uscourts.cavc.gov"
DOCKET = re.compile(r"[0-9]{2}-[0-9]{1,5}")
DOCUMENT_PATH = re.compile(r"/docs1/([0-9]+)")
FILED_STAMP = re.compile(
    r"\A[ \t\r\n]*Case:[ \t]+([0-9]{2}-[0-9]{1,5})[ \t]+"
    r"Page:[ \t]+([1-9][0-9]*)[ \t]+of[ \t]+([1-9][0-9]*)[ \t]+"
    r"Filed:[ \t]+([0-9]{2}/[0-9]{2}/[0-9]{4})\b"
)


def tidy(value):
    return " ".join(value.split()).casefold()


class Site(OpinionSiteLinear):
    checkpoint_published_originals = True
    publisher_metadata_authoritative = True
    publisher_match_raw_docket = True

    recheck_all_published_documents = True

    def __init__(self, *args, roster_path=None, **kwargs):
        kwargs.update(trust_env=False, follow_redirects=False)
        super().__init__(*args, **kwargs)
        self.url = RECENT
        self.court_id = self.__module__
        self.status = "Unpublished"
        self.roster_path = roster_path
        self.publisher_original_hold_count = 0

    @staticmethod
    def entry_key(entry):
        docket, caption, summary, url = entry
        parts = urlsplit(url)
        query = parse_qs(parts.query, keep_blank_values=True)
        for flag in ("incOrigDkt", "incDktEntries"):
            if query.pop(flag, ["Y"]) != ["Y"]:
                raise InvalidDocumentError("Invalid public docket display parameters")
        if not (
            DOCKET.fullmatch(docket) and caption and summary
            and parts.scheme == "https" and parts.netloc == "efiling.uscourts.cavc.gov"
            and parts.path == "/cmecf/servlet/TransportRoom" and not parts.fragment
            and query == {"servlet": ["CaseSummary.jsp"], "caseNum": [docket]}
        ):
            raise InvalidDocumentError("Invalid public docket locator")
        return docket, summary

    def write_pending(self, entries):
        if self.roster_path is None:
            return
        parent = self.roster_path.parent
        parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", dir=parent, delete=False) as stream:
            temporary = stream.name
            try:
                json.dump(list(entries), stream)
                stream.flush()
                os.fsync(stream.fileno())
                os.replace(temporary, self.roster_path)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)

    async def _process_html(self):
        feed = ElementTree.fromstring(self.request["response"].content)
        entries = feed.findall("atom:entry", ATOM)
        if not entries or len(entries) > 50:
            raise InvalidDocumentError("Invalid recent-decisions feed size")
        pending = {}
        if self.roster_path is not None and self.roster_path.exists():
            for entry in json.loads(self.roster_path.read_text()):
                pending[self.entry_key(entry)] = entry
        for entry in entries:
            title = entry.findtext("atom:title", "", ATOM)
            docket, _, caption = title.partition(" ")
            link = entry.find("atom:link", ATOM)
            summary = tidy(entry.findtext("atom:summary", "", ATOM))
            url = link.get("href", "") if link is not None else ""
            candidate = (docket, caption, summary, url)
            pending[self.entry_key(candidate)] = candidate
        self.write_pending(pending.values())

        cases = {}
        self.pending = pending
        self.resolved_urls = {}
        for key, (docket, caption, summary, url) in pending.items():
            page = await self._get_html_tree_by_url(url)
            try:
                case = self.decision_row(page, docket, caption, summary)
            except (InvalidDocumentError, ValueError):
                if self.roster_path is None:
                    raise
                self.publisher_original_hold_count += 1
                continue
            prior = cases.setdefault(case["url"], case)
            if (prior["docket"], prior["date"]) != (case["docket"], case["date"]):
                raise InvalidDocumentError("Conflicting identity for court document")
            self.resolved_urls[key] = case["url"]
        self.cases = list(cases.values())

    def forget_verified_originals(self, checkpoint):
        verified = {
            url for url, (_, _, text_length) in checkpoint.items()
            if text_length > 0
        }
        self.write_pending(
            entry for key, entry in self.pending.items()
            if self.resolved_urls.get(key) not in verified
        )

    @staticmethod
    def decision_row(page, docket, caption, summary):
        headings = page.xpath('//td[b[normalize-space(.)="Case Number:"]]/text()')
        if docket not in {heading.strip() for heading in headings}:
            raise InvalidDocumentError("Public docket heading does not match the feed")
        matches = []
        for row in page.xpath('//tr[td[2]/a[contains(@href, "/docs1/")]]'):
            cells = row.xpath("./td")
            if len(cells) < 3:
                continue
            detail = tidy(cells[2].text_content())
            if not detail or not (detail.startswith(summary) or summary.startswith(detail)):
                continue
            url = cells[1].xpath("./a/@href")[0]
            if not url.startswith(EFILE + "/"):
                raise InvalidDocumentError("CAVC document is outside the court archive")
            parts = urlsplit(url)
            if not DOCUMENT_PATH.fullmatch(parts.path) or parts.query or parts.fragment:
                raise InvalidDocumentError("Invalid court document locator")
            filed = datetime.strptime(cells[0].text_content().strip(), "%m/%d/%Y").date()
            matches.append({"docket": docket, "date": filed.strftime("%m/%d/%Y"), "name": caption, "url": url})
        if len(matches) != 1:
            raise InvalidDocumentError("Feed entry does not identify exactly one docket document")
        return matches[0]

    @staticmethod
    def publisher_docket_family(docket):
        year, number = docket.split("-")
        return rf"^[[:space:]]*{year}[[:space:]]*-[[:space:]]*0*{int(number)}[[:space:]]*$"

    @staticmethod
    def publisher_original_aliases(url):
        document = DOCUMENT_PATH.fullmatch(urlsplit(url).path)
        return (f"{EFILE}/cmecf/servlet/TransportRoom?servlet=ShowDoc/{document[1]}",) if document else ()

    async def download_content(self, download_url, doctor_is_available=True, media_root=""):
        if self.test_mode_enabled():
            return await super().download_content(download_url, doctor_is_available, media_root)
        check_download_url(download_url)
        parts = urlsplit(download_url)
        if (
            (parts.scheme, parts.netloc, parts.query, parts.fragment)
            != ("https", "efiling.uscourts.cavc.gov", "", "")
            or not DOCUMENT_PATH.fullmatch(parts.path)
            or not any(case["url"] == download_url for case in self.cases)
        ):
            raise InvalidDocumentError("CAVC original is absent from its verified public docket")
        aliases = self.publisher_original_aliases(download_url)
        session = self.request["session"]
        headers = self.request["headers"] if self.needs_special_headers else {"User-Agent": "CourtListener"}
        response = await session.get(download_url, headers=headers, cookies=self.cookies,
                                     timeout=300, follow_redirects=False)
        if response.status_code in {301, 302, 303, 307, 308}:
            # Accept only the official redirect already identified by the native
            # same-document alias. Do not follow login or other redirect targets.
            if len(aliases) != 1 or response.headers.get("location") != aliases[0]:
                raise InvalidDocumentError("CAVC returned an unverified document redirect")
            response = await session.get(aliases[0], headers=headers, cookies=self.cookies,
                                         timeout=300, follow_redirects=False)
        response.raise_for_status()
        check_empty_downloaded_file(response, download_url)
        check_expected_content_types(self, response, download_url)
        content = self.cleanup_content(response.content)
        if not isinstance(content, bytes) or not content.startswith(b"%PDF-"):
            raise InvalidDocumentError("CAVC original is not a PDF")
        return content

    @staticmethod
    def matching_electronic_filing_stamps(text, docket, filed):
        pages = [page for page in text.split("\f") if page.strip()]
        if not pages:
            return False
        for index, page in enumerate(pages, 1):
            stamp = FILED_STAMP.match(page)
            if not stamp or (stamp[1], int(stamp[2]), int(stamp[3]), stamp[4]) != (
                docket, index, len(pages), filed.strftime("%m/%d/%Y")
            ):
                return False
        return True

    def publisher_checkpoint_matches(self, url, docket, filed):
        return any(
            case["url"] == url
            and case["docket"] == docket
            and case["date"] == filed.strftime("%m/%d/%Y")
            for case in self.cases
        )

    @staticmethod
    def identify_publisher_document(item, text):
        heading = tidy(text.split("\f", 1)[0])
        body = tidy(text)
        year, number = item["docket_numbers"].split("-")
        if not re.search(r"(?:united states|u\.\s*s\.) court of appeals for veterans claims", heading):
            raise InvalidDocumentError("Missing Veterans Claims court heading")
        if not re.search(rf"\b{year}\s*-\s*0*{int(number)}\b", heading):
            raise InvalidDocumentError("Decision docket does not match its public docket entry")
        if "may not be cited as precedent" not in heading:
            raise InvalidDocumentError("Decision does not carry a nonprecedential designation")
        filed = item["case_dates"]
        month = filed.strftime("%B").casefold()
        printed_date = rf"\bdated\s*:\s*{month}\s+0?{filed.day}(?:,\s*|\s+){filed.year}\b"
        if not re.search(printed_date, body) and not Site.matching_electronic_filing_stamps(
            text, item["docket_numbers"], filed
        ):
            raise InvalidDocumentError("Neither the printed decision date nor complete filing stamps match the public docket date")
        return item["docket_numbers"], filed
