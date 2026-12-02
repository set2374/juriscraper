"""Unpublished decisions posted by the Arizona Tax Court."""

import asyncio
import re
from datetime import datetime
from hashlib import sha256
from typing import NamedTuple
from urllib.parse import urljoin, urlsplit

from httpx import HTTPStatusError
from typing_extensions import override

from juriscraper.lib.exceptions import (
    InvalidDocumentError,
    UnexpectedContentTypeError,
)
from juriscraper.OpinionSiteLinear import OpinionSiteLinear


class ClerkOriginal(NamedTuple):
    docket: str
    date: str
    caption: str
    url: str
    sha256: str


class Site(OpinionSiteLinear):
    # The archive groups documents by subject, so a new posting can appear
    # behind already held originals. Use the native URL checkpoint throughout.
    checkpoint_published_originals = True
    recheck_all_published_documents = True
    publisher_metadata_authoritative = True
    host = "superiorcourt.maricopa.gov"
    clerk_host = "courtminutes.clerkofcourt.maricopa.gov"
    request_delay = 1.2

    docket_pattern = re.compile(
        r"(?:TX|ST)\d{4}-\d{6}(?: and (?:TX|ST)\d{4}-\d{6})*"
    )
    pdf_pattern = re.compile(r"/media/[a-z0-9]+/[a-z0-9_.-]+\.pdf", re.I)
    clerk_pdf_pattern = re.compile(r"/docs/Tax/\d{6}/m\d+\.pdf")
    decision_pattern = re.compile(r"(\d{1,2}/\d{1,2}/\d{4}) (\S.*)")
    clerk_originals = {
        "https://superiorcourt.maricopa.gov/media/1862/tx2012_000883.pdf": ClerkOriginal(
            "TX2012-000883",
            "2014-04-10",
            "LT4, LLC v. Mohave County",
            "https://courtminutes.clerkofcourt.maricopa.gov/docs/Tax/042014/m6256896.pdf",
            "31e6093874c4c741dc880a00dfefb3c7b4778f2bae45fdde7d7770c307d84eb9",
        ),
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.court_id = self.__module__
        self.url = (
            f"https://{self.host}"
            "/departments/superior-court/tax/tax-decisions/"
        )
        self.status = "Unpublished"

    @override
    def _process_html(self):
        archives = self.html.xpath("//main[.//h1[normalize-space()='Tax Decisions']]")
        if len(archives) != 1:
            raise ValueError("Arizona Tax Court decision archive missing")
        links = archives[0].xpath(
            ".//a[contains(translate(@href, 'PDF', 'pdf'), '.pdf')]"
        )
        if not links:
            raise ValueError("Arizona Tax Court archive lists no PDF decisions")

        decisions = {}
        known_clerk_urls = {entry.url: entry for entry in self.clerk_originals.values()}
        for link in links:
            docket = " ".join(link.text_content().split())
            url = urljoin(self.url, link.get("href"))
            parsed = urlsplit(url)
            rows = link.xpath("ancestor::p[1]")
            if not (
                rows
                and self.docket_pattern.fullmatch(docket)
                and parsed.scheme == "https"
                and not (parsed.query or parsed.fragment)
                and (
                    (
                        parsed.netloc == self.host
                        and self.pdf_pattern.fullmatch(parsed.path)
                    )
                    or (
                        parsed.netloc == self.clerk_host
                        and self.clerk_pdf_pattern.fullmatch(parsed.path)
                    )
                )
            ):
                raise ValueError("Unrecognized Arizona Tax Court decision link")
            row = " ".join(rows[0].text_content().split())
            label = self.decision_pattern.fullmatch(row.removeprefix(docket + " "))
            if label is None:
                raise ValueError("Ambiguous Arizona Tax Court decision entry")
            filed, name = label.groups()
            decision_date = datetime.strptime(filed, "%m/%d/%Y").date().isoformat()
            clerk_original = self.clerk_originals.get(url) or known_clerk_urls.get(url)
            if clerk_original:
                if (docket, decision_date, name) != (
                    clerk_original.docket,
                    clerk_original.date,
                    clerk_original.caption,
                ):
                    raise ValueError("Arizona Tax Court clerk original identity changed")
                url = clerk_original.url
            if url in decisions:
                raise ValueError("Ambiguous Arizona Tax Court decision entry")
            decisions[url] = {
                "docket": docket,
                "name": name,
                "date": decision_date,
                "url": url,
            }

        self.cases = list(decisions.values())

    @override
    async def download_content(self, download_url, **kwargs):
        await asyncio.sleep(self.request_delay)
        try:
            content = await super().download_content(download_url, **kwargs)
        except (HTTPStatusError, UnexpectedContentTypeError) as error:
            response = (
                error.response
                if isinstance(error, HTTPStatusError)
                else (error.data or {}).get("response")
            )
            if response is None:
                raise
            if response.status_code in (404, 410):
                raise InvalidDocumentError(
                    "Arizona Tax Court no longer serves the listed original"
                ) from error
            response.raise_for_status()
            content = self.cleanup_content(response.content)

        for clerk_original in self.clerk_originals.values():
            if (
                clerk_original.url == download_url
                and sha256(content).hexdigest() != clerk_original.sha256
            ):
                raise ValueError("Arizona Tax Court verified clerk original changed")
        return content

    @staticmethod
    @override
    def cleanup_content(content):
        if content.startswith(b"%PDF-"):
            return content
        preamble = content[:20_000].lower()
        if any(
            marker in preamble
            for marker in (
                b"<title>human verification",
                b"captcha-container",
                b"<title>just a moment",
                b"/cdn-cgi/challenge-platform/",
            )
        ):
            raise ValueError("Arizona Tax Court returned a verification page")
        raise InvalidDocumentError(
            "Arizona Tax Court returned a page instead of the listed PDF"
        )
