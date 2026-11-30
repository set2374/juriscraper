"""Rhode Island Workers' Compensation Court decisions."""

import logging
import re
from collections import Counter
from hashlib import sha256

from typing_extensions import override

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state.risuperct import Site as RegisterSite


logger = logging.getLogger(__name__)

_REGISTER_DOCKET = re.compile(r"((?:19|20)[0-9]{2})-([0-9]{4,6})")
_DELIMITER = re.compile(r"\s*(?:,\s*(?:and\s+)?|;|\s+and\s+|\s+&\s+)\s*", re.I)
_HEADING = re.compile(
    r"STATE OF RHODE\s*ISLAND[\s\S]{0,230}"
    r"\bWORKERS[’']?\s+COMPENSATION\s+COURT\b",
    re.I,
)
_PRINTED_DOCKET = re.compile(
    r"\bW[.\s]*C[.\s]*C[.,\s]*(?:No\.?\s*)?((?:19|20)?[0-9]{2})"
    r"\s*[-–—]\s*([0-9]{4,6})\b",
    re.I,
)
_DISPOSITION = re.compile(
    r"^[ \t.,;:'\-]*(?:(?:FINAL|AMENDED)\s+)*"
    r"(?:DECISION|DECREE|ORDER)\b", re.I | re.M
)
_ENTRY_DATE = re.compile(
    r"^[ \t.,;:'\-]*Entered as (?:the |a )?(?:final )?decree of this Court"
    r"\s+this\s+([0-9]{1,2})(?:st|nd|rd|th|[\"'’%°])?\s+day\s+of\s+"
    r"([A-Za-z]+),?\s+([0-9]{4})\b",
    re.I | re.M,
)


class Site(RegisterSite):
    publisher_court = "Workers' Compensation"
    docket_receipts = {}

    @override
    async def _process_html(self):
        await super()._process_html()
        # The register returns ascending DocId order. Keep the first URL for
        # identical originals that share a published decision identity.
        keys = [(case["docket"], case["date"], case["name"]) for case in self.cases]
        counts = Counter(keys)
        originals = {}
        aliases = set()
        for case, key in zip(self.cases, keys, strict=True):
            if counts[key] == 1:
                continue
            url = case["url"]
            try:
                original = await self.download_content(url, doctor_is_available=False)
            except InvalidDocumentError:
                # Let the native scraper report this invalid original normally.
                continue
            fingerprint = (key, sha256(original).digest())
            canonical = originals.setdefault(fingerprint, url)
            if canonical != url:
                aliases.add(url)
                logger.info("Identical Workers' Compensation URL %s aliases %s", url, canonical)
        if aliases:
            self.cases[:] = [case for case in self.cases if case["url"] not in aliases]

    @override
    async def _reconcile_docket(self, case):
        if not all(
            _REGISTER_DOCKET.fullmatch(docket)
            for docket in _DELIMITER.split(case["docket"])
        ):
            raise ValueError("Invalid Rhode Island Workers' Compensation docket")

    @override
    async def _validate_original(self, original, case):
        text = await self._extract_with_caption_ocr(original)
        captions = []
        for page in text.split("\f"):
            beginning = "\n".join(page.splitlines()[:40])
            end = _DISPOSITION.search(beginning)
            caption = beginning[: end.start()] if end else beginning
            if _HEADING.search(caption):
                captions.append(caption)
        if not captions:
            raise InvalidDocumentError(
                "Original lacks a Rhode Island Workers' Compensation heading"
            )
        # A consolidated PDF can have multiple separately captioned decrees.
        caption = "\n".join(captions)
        printed = {
            (year, int(number))
            for year, number in _PRINTED_DOCKET.findall(caption)
        }
        expected = {
            (year, int(number))
            for year, number in _REGISTER_DOCKET.findall(case["docket"])
        }
        if any(
            (year, number) not in printed and (year[-2:], number) not in printed
            for year, number in expected
        ):
            raise InvalidDocumentError(
                "Rhode Island Workers' Compensation docket conflicts with the original"
            )
        entered = (
            f"{month} {day}, {year}"
            for day, month, year in _ENTRY_DATE.findall(text)
        )
        self._check_entry_dates(entered, case["date"])
        self._check_parties(caption, self._distinctive_parties(case["name"]))
