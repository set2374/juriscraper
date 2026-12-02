"""Supreme Court of Missouri opinions saved by hand, read from a local intake manifest.

Missouri Court Operating Rule 2.02(c), effective July 1, 2026, prohibits automated collection from any
Missouri judicial website, so the upstream ``mo`` and ``moctapp_*`` scrapers stay disabled and this module
makes no network request at all. A person saves each opinion PDF that The Missouri Bar's weekly case
summaries link; Litigus Library's ``parse_missouri_saved_opinions.py`` checks every file against its listed
case and writes the manifest named by ``LITIGUS_MISSOURI_SAVED_MANIFEST``::

    {"schema": "litigus-missouri-saved-opinions/1", "since": "2026-06-24", "cases": [
      {"court_id": "mo", "district": "", "docket": "SC101253", "name": "...", "date": "2026-07-07",
       "status": "Published", "judge": "...", "author": "...", "per_curiam": false,
       "url": "https://www.courts.mo.gov/file.jsp?id=236600", "file": "SC101253-opinion.pdf",
       "sha256": "..."}]}

Each case keeps its source's address as its download URL: the court's own PDF address for a PDF a person
saved, or ``https://scholar.google.com/scholar_case?case=<caselaw_id>`` for a Google Scholar case record the
Library fetched through SearchAPI and wrote as an HTML file (``"caselaw_id"`` in the manifest; such a record
may have no court URL at all, for a decision the Bar's summaries never listed). The bytes come from the saved
file beside the manifest, checked against the manifest's digest: a PDF for a court URL, an HTML document for
a Scholar record. Everything after that is the engine's ordinary native intake: duplicate checks, native
identities, text extraction and indexing.

Not registered in the package ``__all__``: the nightly sweep never runs it. Run it by its module path when
a batch of saved files is ready.
"""

import hashlib
import json
import os
from pathlib import Path

from typing_extensions import override

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.OpinionSiteLinear import OpinionSiteLinear

MANIFEST_ENV = "LITIGUS_MISSOURI_SAVED_MANIFEST"
SCHEMA = "litigus-missouri-saved-opinions/1"
COURT_URL_PREFIX = "https://www.courts.mo.gov/file.jsp?id="
SCHOLAR_URL_PREFIX = "https://scholar.google.com/scholar_case?case="
STATUSES = {"Published", "Unpublished"}


class Site(OpinionSiteLinear):
    #: The engine court this module loads; ``moctapp_saved`` loads the Court of Appeals.
    manifest_court = "mo"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.court_id = self.__module__
        self.status = "Published"
        self.manifest_path = Path(os.environ.get(MANIFEST_ENV, ""))
        self.url = f"file://{self.manifest_path}"
        self.saved_files = {}

    @override
    async def _download(self, request_dict=None):
        self.downloader_executed = True
        if not self.manifest_path.name:
            raise InvalidDocumentError(f"{MANIFEST_ENV} names no manifest")
        return json.loads(self.manifest_path.read_text(encoding="utf-8"))

    @override
    def _process_html(self) -> None:
        if not isinstance(self.html, dict) or self.html.get("schema") != SCHEMA:
            raise InvalidDocumentError("Not a Missouri saved-opinion manifest")
        base = self.manifest_path.parent
        for case in self.html["cases"]:
            if case["court_id"] != self.manifest_court:
                continue
            url, path = case["url"], base / case["file"]
            caselaw_id = str(case.get("caselaw_id") or "")
            scholar = url.startswith(SCHOLAR_URL_PREFIX)
            if (
                not (url.startswith(COURT_URL_PREFIX) or scholar)
                or scholar != bool(caselaw_id)
                or (scholar and (not caselaw_id.isdigit() or url != SCHOLAR_URL_PREFIX + caselaw_id))
                or case["status"] not in STATUSES
                or not case["name"].strip()
                or not case["docket"].strip()
                or url in self.saved_files
                or path.parent != base
            ):
                raise InvalidDocumentError(f"Invalid saved Missouri case {case.get('file')!r}")
            self.saved_files[url] = (path, case["sha256"], "html" if scholar else "pdf")
            self.cases.append({
                "name": case["name"],
                "docket": case["docket"],
                "date": case["date"],
                "status": case["status"],
                "url": url,
                "judge": case.get("judge", ""),
                "author": case.get("author", ""),
                "per_curiam": bool(case.get("per_curiam")),
            })

    @override
    async def download_content(self, download_url, doctor_is_available=True, media_root=""):
        """The saved file for a listed court or Scholar URL; never a network request."""
        if download_url not in self.saved_files:
            raise InvalidDocumentError(f"No saved file for {download_url}")
        path, digest, kind = self.saved_files[download_url]
        content = path.read_bytes()
        opening = b"%PDF-" if kind == "pdf" else b"<!DOCTYPE html"
        if not content.startswith(opening) or hashlib.sha256(content).hexdigest() != digest:
            raise InvalidDocumentError(f"{path.name} is not the {kind.upper()} the manifest checked")
        return content
