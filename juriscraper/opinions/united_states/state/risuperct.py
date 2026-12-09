"""Rhode Island Superior Court dispositions from the Judiciary register."""

import asyncio
import os
import re
from collections.abc import Iterable
from datetime import date, datetime
from hashlib import sha256
from typing import cast
from urllib.parse import quote, unquote, urlencode

from httpx import AsyncClient, HTTPError
from typing_extensions import override

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.log_tools import make_default_logger
from juriscraper.lib.microservices_utils import MICROSERVICE_URLS
from juriscraper.lib.string_utils import convert_date_string
from juriscraper.OpinionSiteLinear import OpinionSiteLinear


logger = make_default_logger()
_PARTY_SEPARATOR = re.compile(r"\s+(?:v(?:s)?\.?|versus)\s+", re.I)
_WORD = re.compile(r"[a-z]{3,}", re.I)
_COURT_HEADING = re.compile(
    r"STATE OF RHODE ISLAND[\s\S]{0,250}\bSUPERIOR COURT\b", re.I
)
_BODY_HEADING = re.compile(
    r"^\s*(?:[A-Z][A-Za-z’.'-]+,[ \t]+(?:C\.J\.|P\.J\.|J\.|M\.)[ \t]+\S"
    r"|(?:AMENDED |SUPPLEMENTAL )?(?:DECISION|MEMORANDUM|ORDER)"
    r"(?: AND (?:DECISION|ORDER))?\s*$)",
    re.M,
)
_GENERIC_WORDS = frozenset(
    """
    and the for from inc corporation company llc limited associates association state
    rhode island providence court superior department city town county attorney plaintiff
    defendant petitioner respondent appellee appellant estate behalf trustee administrator
    trustees official capacity et al review board council commonwealth formerly known
    """.split()
)


def _party_words(text: str) -> set[str]:
    return set(_WORD.findall(text.casefold())) - _GENERIC_WORDS


class Site(OpinionSiteLinear):
    endpoint = "https://www.courts.ri.gov/_api/search/query"
    publisher_court = "Superior"
    publication_types = ("RIJOpinion", "RIJDecision", "RIJPublishedOrder")
    official_pdf = re.compile(
        r"https://www\.courts\.ri\.gov/Decisions/[^/\\?#\r\n]+\.pdf",
        re.IGNORECASE,
    )
    case_number = re.compile(
        r"(?<![A-Z0-9])([A-Z]{1,3}\d?)-(\d{4})-0*(\d+)([A-Z]*)", re.IGNORECASE
    )
    # The signed original and its case identification page both give 2023.
    docket_receipts = {
        "https://www.courts.ri.gov/Decisions/Superior-PM-2023-0017.pdf": (
            "PM-2003-0017",
            "PM-2023-00017",
            "0ea0000e24488486de605000bb92a892a80f40ba5e171dd27bad13066463f37c",
        ),
    }
    date_receipts: dict[str, tuple[str, str, str]] = {}
    page_size = 500
    request_delay = 1
    publisher_metadata_authoritative = True
    assess_pdf_text_density = True
    recheck_all_published_documents = True
    checkpoint_published_originals = True

    def __init__(self, *args, **kwargs):
        kwargs["follow_redirects"] = False
        super().__init__(*args, **kwargs)
        self.court_id = self.__module__
        self.status = "Unknown"
        self.should_have_results = True
        self.expected_content_types = [
            "application/pdf",
            "application/octet-stream",
        ]
        year = date.today().year
        self.first_day = date(year - 1, 1, 1)
        self.end_day = date(year + 1, 1, 1)
        self._registered_cases: dict[str, dict[str, str]] = {}
        self.url = self._page_url(0)
        self.request["headers"]["Accept"] = "application/json;odata=verbose"
        self.request["parameters"]["follow_redirects"] = False

    def _page_url(self, offset):
        types = " OR ".join(
            f"ContentType:{kind}" for kind in self.publication_types
        )
        court = self.publisher_court
        if " " in court:
            court = f'"{court}"'
        query = (
            f"RIJCourt:{court} AND ({types})"
            f" AND RefinableDate03>={self.first_day}"
            f" AND RefinableDate03<{self.end_day}"
        )
        parameters = {
            "querytext": "'" + query.replace("'", "''") + "'",
            "selectproperties": (
                "'Path,RIJCourt,ContentType,RIJDateOWSDATE,"
                "RIJLongTitleOWSMTXT,RIJLongNumberOWSMTXT'"
            ),
            "rowlimit": self.page_size,
            "startrow": offset,
            "trimduplicates": "false",
            "sortlist": "'[DocId]:ascending'",
        }
        return f"{self.endpoint}?{urlencode(parameters)}"

    def _parse_row(self, row):
        cells = row["Cells"]["results"]
        fields = {cell["Key"]: cell["Value"] for cell in cells}
        url = fields["Path"]
        if (
            fields["RIJCourt"] != self.publisher_court
            or fields["ContentType"] not in self.publication_types
            or not self.official_pdf.fullmatch(unquote(url))
        ):
            raise ValueError("Unexpected Rhode Island court, type or PDF")
        displayed, _, utc = (fields["RIJDateOWSDATE"] or "").partition(";")
        if not displayed or not utc:
            raise ValueError("Missing Rhode Island publisher date")
        filed = datetime.strptime(displayed.split()[0], "%m/%d/%Y").date()
        name = (fields["RIJLongTitleOWSMTXT"] or "").strip()
        docket = (fields["RIJLongNumberOWSMTXT"] or "").strip()
        if (
            not self.first_day <= filed < self.end_day
            or datetime.fromisoformat(utc).date() != filed
            or not name
            or not docket
        ):
            raise ValueError("Incomplete Rhode Island disposition metadata")
        return {
            "url": quote(url, safe=":/%"),
            "name": name,
            "date": filed.isoformat(),
            "docket": docket,
        }

    @override
    async def _process_html(self):
        result = self.html["d"]["query"]["PrimaryQueryResult"]
        total = result["RelevantResults"]["TotalRows"]
        if not 0 <= total <= 50000:
            raise ValueError("Invalid Rhode Island results count")

        records = {}
        try:
            for offset in range(0, max(total, 1), self.page_size):
                if offset:
                    await asyncio.sleep(self.request_delay)
                    self.url = self._page_url(offset)
                    page = await self._download()
                    result = page["d"]["query"]["PrimaryQueryResult"]
                results = result["RelevantResults"]
                rows = results["Table"]["Rows"]["results"]
                if (
                    results["TotalRows"] != total
                    or results["TotalRowsIncludingDuplicates"] != total
                    or len(rows) != results["RowCount"]
                    or len(rows) != min(self.page_size, total - offset)
                ):
                    raise ValueError("Incomplete Rhode Island results page")
                for row in rows:
                    case = self._parse_row(row)
                    if case["url"] in records:
                        raise ValueError("Duplicate Rhode Island original")
                    records[case["url"]] = case
            self._registered_cases = records
            for case in records.values():
                await self._reconcile_docket(case)
            self.cases.extend(records.values())
        finally:
            self.url = self._page_url(0)

    async def _reconcile_docket(self, case):
        path = unquote(case["url"]).rsplit("/", 1)[-1]
        from_path = self.case_number.findall(path.upper())
        from_register = self.case_number.findall(case["docket"].upper())
        if set(from_path).intersection(from_register):
            return

        receipt = self.docket_receipts.get(case["url"])
        if receipt is None or receipt[0] != case["docket"]:
            raise ValueError("Unresolved Rhode Island docket identity")
        _, corrected, _ = receipt
        if not set(from_path).intersection(
            self.case_number.findall(corrected)
        ):
            raise ValueError("Rhode Island docket receipt disagrees with URL")
        await self._reconcile_registered_fields(case, docket=receipt)

    async def _reconcile_registered_date(self, case) -> None:
        await self._reconcile_registered_fields(
            case, date=self.date_receipts.get(case["url"])
        )

    async def _reconcile_registered_fields(
        self, case, **receipts: tuple[str, str, str] | None
    ) -> None:
        corrections = {
            field: receipt
            for field, receipt in receipts.items()
            if receipt is not None and case[field] == receipt[0]
        }
        if not corrections:
            return

        prior = {field: case[field] for field in corrections}
        corrected = {field: receipt[1] for field, receipt in corrections.items()}
        # Downloads validate against the registered case, which is this same object.
        case.update(corrected)
        try:
            original = await self.download_content(
                case["url"], doctor_is_available=False
            )
            digest = sha256(original).hexdigest()
            for field, receipt in corrections.items():
                if digest != receipt[2]:
                    raise ValueError(f"Rhode Island {field} receipt original changed")
        finally:
            case.update(prior)

        case.update(corrected)
        case["content"] = original

    @override
    def _get_content(self):
        # The native linear getter assumes that every row has the same
        # optional fields. Only rows with a reviewed receipt carry bytes.
        originals = [case.get("content") for case in self.cases]
        return originals if any(originals) else None

    @override
    async def download_content(
        self,
        download_url: str,
        doctor_is_available: bool = True,
        media_root: str = "",
    ) -> bytes:
        case = self._registered_cases.get(download_url)
        if case is None:
            raise InvalidDocumentError(
                "Rhode Island original lacks a register title"
            )
        original = cast(
            bytes,
            await super().download_content(
                download_url,
                doctor_is_available=doctor_is_available,
                media_root=media_root,
            ),
        )
        try:
            await self._validate_original(original, case)
        except InvalidDocumentError as error:
            logger.warning("%s: %s", download_url, error)
            raise
        return original

    async def _validate_original(
        self, original: bytes, case: dict[str, str]
    ) -> None:
        parties = self._distinctive_parties(case["name"])
        if not parties:
            return
        text = await self._extract_original_text(original)
        lines = text.partition("\f")[0].splitlines(keepends=True)[:36]
        heading = "".join(lines)
        boundary = _BODY_HEADING.search(heading)
        caption = heading[: boundary.start()] if boundary else "".join(lines[:24])
        if _COURT_HEADING.search(caption):
            self._check_parties(caption, parties)

    @staticmethod
    def _distinctive_parties(title: str) -> list[set[str]]:
        parties = [
            _party_words(side)
            for side in _PARTY_SEPARATOR.split(title, maxsplit=1)
        ]
        if len(parties) == 2 and all(parties) and len(parties[0] | parties[1]) >= 3:
            return parties
        return []

    @staticmethod
    def _check_parties(caption: str, parties: list[set[str]]) -> None:
        if not parties or not _PARTY_SEPARATOR.search(caption):
            return
        observed = _party_words(caption)
        if len(observed) >= 7 and not any(party & observed for party in parties):
            raise InvalidDocumentError(
                "Rhode Island register title conflicts with the original caption"
            )

    async def _extract_with_caption_ocr(self, original: bytes) -> str:
        text = await self._extract_original_text(original)
        if not text.partition("\f")[0].strip():
            return await self._extract_original_text(
                original, ocr_available=True, timeout=90
            )
        return text

    @staticmethod
    def _check_entry_dates(signatures: Iterable[str], filed: str) -> None:
        try:
            dates = {convert_date_string(value) for value in signatures}
        except ValueError as error:
            raise InvalidDocumentError(
                "Rhode Island original entry date is unreadable"
            ) from error
        if dates and date.fromisoformat(filed) not in dates:
            raise InvalidDocumentError(
                "Rhode Island register date conflicts with the original"
            )

    @staticmethod
    async def _extract_original_text(
        original: bytes, *, ocr_available: bool = False, timeout: int = 20
    ) -> str:
        host = os.environ.get("DOCTOR_HOST", "http://cl-doctor:5050")
        endpoint = MICROSERVICE_URLS["document-extract"].format(host.rstrip("/"))
        try:
            # The publisher connection can use an egress proxy. Doctor stays local.
            async with AsyncClient(trust_env=False, timeout=timeout) as client:
                response = await client.post(
                    endpoint,
                    params={"ocr_available": "true"} if ocr_available else None,
                    files={"file": ("opinion.pdf", original, "application/pdf")},
                )
                response.raise_for_status()
            result = response.json()
        except (HTTPError, ValueError) as error:
            raise InvalidDocumentError(
                "Rhode Island caption extraction failed"
            ) from error
        if not isinstance(result, dict) or not isinstance(result.get("content"), str):
            raise InvalidDocumentError(
                "Rhode Island caption extraction returned invalid text"
            )

        return result["content"]

    @override
    @staticmethod
    def cleanup_content(content):
        if not isinstance(content, bytes) or not content.startswith(b"%PDF-"):
            raise InvalidDocumentError("Rhode Island original is not a PDF")
        return content
