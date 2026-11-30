"""Rhode Island Traffic Tribunal decisions from the judicial register."""

import re

from typing_extensions import override

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state.risuperct import (
    _PARTY_SEPARATOR,
    _party_words,
)
from juriscraper.opinions.united_states.state.risuperct import Site as RegisterSite


_REGISTER_DOCKET = re.compile(r"([TM])((?:20)?[0-9]{2})-([0-9]{1,6})")
_PRINTED_DOCKET = re.compile(
    r"\b([TM])\s*((?:20)?[0-9]{2})\s*[-–—]\s*([0-9]{1,6})\b",
    re.I,
)
_HEADING = re.compile(
    r"STATE OF RHODE\s*ISLAND[\s\S]{0,180}\bRHODE\s*ISLAND TRAFFIC TRIBUNAL\b",
    re.I,
)
_DISPOSITION = re.compile(
    r"^[ \t]*(?:DECISION(?: AND ORDER)?|ORDER|JUDGMENT)[ \t]*$", re.I | re.M
)
_ENTRY_DATE = re.compile(
    r"^[ \t]*DATE:[ \t_]*(\d{1,2}/\d{1,2}/\d{4}"
    r"|[A-Za-z]+\.?\s+[0-9]{1,2},?\s+[0-9]{4})",
    re.I | re.M,
)


def _registered_dockets(value: str) -> set[tuple[str, str, int]]:
    dockets = set()
    for docket in value.removesuffix(" (Amended)").split(" and "):
        match = _REGISTER_DOCKET.fullmatch(docket)
        if match is None:
            raise ValueError("Invalid Rhode Island Traffic Tribunal docket")
        prefix, year, number = match.groups()
        dockets.add((prefix, year[-2:], int(number)))
    return dockets


class Site(RegisterSite):
    publisher_court = "Rhode Island Traffic Tribunal"
    docket_receipts = {}
    # Match each reported listing date to the original with its earlier
    # signed entry date. Treat changed public bytes as a source exception.
    date_receipts = {
        "https://www.courts.ri.gov/Decisions/RITT-M2025-0013.pdf": (
            "2026-03-19",
            "2026-03-18",
            "bca651e0fa4f55b88b5833cc516bab247b3ad45924dc34c9795eb6fa11502399",
        ),
        "https://www.courts.ri.gov/Decisions/RITT-T2025-0004.pdf": (
            "2025-08-20",
            "2025-08-19",
            "3740861af6ebb813dd79e51f4976067c6d94e754ebe532e4d69c5e58d6d9386d",
        ),
        "https://www.courts.ri.gov/Decisions/RITT-T2025-0002.pdf": (
            "2025-08-20",
            "2025-08-19",
            "8cfb0799947795f7e16c14df7a9f45f02a2895985739f710b5b15db07a0f7ebd",
        ),
    }

    @override
    async def _reconcile_docket(self, case):
        _registered_dockets(case["docket"])
        await self._reconcile_registered_date(case)

    @override
    async def _validate_original(self, original, case):
        text = await self._extract_with_caption_ocr(original)
        first = text.partition("\f")[0]
        end = _DISPOSITION.search(first)
        caption = first[: end.start()] if end else "\n".join(first.splitlines()[:35])
        if not _HEADING.search(caption):
            raise InvalidDocumentError(
                "Original lacks a Rhode Island Traffic Tribunal heading"
            )
        printed = {
            (prefix.upper(), year[-2:], int(number))
            for prefix, year, number in _PRINTED_DOCKET.findall(caption)
        }
        if not _registered_dockets(case["docket"]).issubset(printed):
            raise InvalidDocumentError(
                "Rhode Island Traffic Tribunal docket conflicts with the original"
            )
        # A DATE on the signature page gives the entry date, unlike the
        # hearing and disposition dates in the narrative.
        entered = _ENTRY_DATE.findall(text.rstrip("\f").rsplit("\f", 1)[-1])
        self._check_entry_dates(entered, case["date"])
        parties = [
            _party_words(side)
            for side in _PARTY_SEPARATOR.split(case["name"], maxsplit=1)
        ]
        if len(parties) == 2 and not parties[0] and len(parties[1]) >= 2:
            if not parties[1] & _party_words(caption):
                raise InvalidDocumentError(
                    "Rhode Island Traffic Tribunal party conflicts with the original"
                )
        else:
            self._check_parties(caption, self._distinctive_parties(case["name"]))
