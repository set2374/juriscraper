"""Rhode Island District Court decisions from the official opinion register."""

import re
from datetime import datetime
from hashlib import sha256

from typing_extensions import override

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state.risuperct import Site as RegisterSite


_REGISTER_DOCKET = re.compile(r"AA-(20[0-9]{2})-([0-9]{1,6})")
_REGISTER_DELIMITER = re.compile(r"\s+(?:and|&)\s+|\s*[,;]\s*", re.I)
_COURT_HEADING = re.compile(
    r"STATE OF RHODE ISLAND[\s\S]{0,200}\bDISTRICT COURT\b", re.I
)
_CAPTION_DOCKET = re.compile(
    r"(?<![A-Z0-9])(?:6\s*)?A\.?\s*A\.?\s*(?:No\.?\s*)?[-–— ]*"
    r"((?:20)?[0-9]{2})\s*[-–—]\s*([0-9]{1,6})(?![0-9])",
    re.I,
)
_DOCKET_CONTINUATION = re.compile(
    r"^[ \t]*:[ \t]{2,}((?:20)?[0-9]{2})[ \t]*[-–—][ \t]*([0-9]{1,6})[ \t]*$",
    re.M,
)
_DISPOSITION_HEADING = re.compile(
    r"^[ \t]*(?:JUDGMENT|DECISION|ORDER|FINDINGS\s+&\s+RECOMMENDATIONS)[ \t]*$",
    re.M | re.I,
)
_ORDER_DATE = re.compile(
    r"^[ \t]*(?:Entered as (?:an |the )?Order of this Court at [^\n.]{1,48}"
    r"|Dated at [^\n.]{1,48})\bthis\s+([0-9]{1,2})(?:st|nd|rd|th)?\s+day\s+"
    r"of\s+([A-Za-z]+),?\s+([0-9]{4})\b",
    re.M | re.I,
)


class Site(RegisterSite):
    publisher_court = "District"
    docket_receipts = {}
    # The entered order and the separately signed recommendation agree.
    date_receipts = {
        "https://www.courts.ri.gov/Decisions/District-AA2023-0086.pdf": (
            "2025-08-28",
            "2025-08-29",
            "ecfe43ff224b084cd2cad7d403961786e95b703f24034b2e58dc9928f6e02421",
        ),
    }

    @override
    async def _reconcile_docket(self, case):
        # The publisher uses two- and four-digit years in filenames. Verify
        # the docket in the signed caption when downloading each original.
        if not all(
            _REGISTER_DOCKET.fullmatch(number)
            for number in _REGISTER_DELIMITER.split(case["docket"])
        ):
            raise ValueError("Invalid Rhode Island District Court docket")
        receipt = self.date_receipts.get(case["url"])
        if receipt is not None and case["date"] == receipt[0]:
            _, corrected, digest = receipt
            case["date"] = corrected
            original = await self.download_content(
                case["url"], doctor_is_available=False
            )
            if sha256(original).hexdigest() != digest:
                raise ValueError("Rhode Island District Court date receipt changed")
            case["content"] = original

    @override
    async def _validate_original(
        self, original: bytes, case: dict[str, str]
    ) -> None:
        text = await self._extract_original_text(original)
        if not text.partition("\f")[0].strip():
            text = await self._extract_original_text(original, ocr_available=True)
        pages = text.split("\f", 4)
        if not _COURT_HEADING.search(pages[0]):
            raise InvalidDocumentError(
                "Original lacks a Rhode Island District Court heading"
            )
        beginning = "\n".join(pages[:4])
        boundary = _DISPOSITION_HEADING.search(beginning)
        caption = (
            beginning[: boundary.start()]
            if boundary
            else "\n".join(pages[0].splitlines()[:36])
        )

        expected = {
            (year[-2:], int(number))
            for year, number in _REGISTER_DOCKET.findall(case["docket"])
        }
        printed = _CAPTION_DOCKET.findall(caption)
        if printed:
            printed.extend(_DOCKET_CONTINUATION.findall(caption))
        dockets = {
            (observed_year[-2:], int(observed_number))
            for observed_year, observed_number in printed
        }
        if not expected.issubset(dockets):
            raise InvalidDocumentError(
                "Rhode Island District Court docket conflicts with the original"
            )

        dates = {
            datetime.strptime(f"{day} {month} {year}", "%d %B %Y")
            .date()
            .isoformat()
            for day, month, year in _ORDER_DATE.findall(text)
        }
        if dates and case["date"] not in dates:
            raise InvalidDocumentError(
                "Rhode Island District Court date conflicts with the original"
            )
        self._check_parties(caption, self._distinctive_parties(case["name"]))
