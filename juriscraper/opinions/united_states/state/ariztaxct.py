"""Unpublished decisions posted by the Arizona Tax Court."""

import asyncio
import re
from datetime import datetime
from urllib.parse import urljoin, urlsplit

from httpx import HTTPStatusError
from typing_extensions import override

from juriscraper.lib.exceptions import (
    InvalidDocumentError,
    UnexpectedContentTypeError,
)
from juriscraper.OpinionSiteLinear import OpinionSiteLinear


class Site(OpinionSiteLinear):
    # The archive groups documents by subject, so a new posting can appear
    # behind already held originals. Use the native URL checkpoint throughout.
    checkpoint_published_originals = True
    recheck_all_published_documents = True
    publisher_metadata_authoritative = True
    host = "superiorcourt.maricopa.gov"
    request_delay = 1.2

    docket_pattern = re.compile(
        r"(?:TX|ST)\d{4}-\d{6}(?: and (?:TX|ST)\d{4}-\d{6})*"
    )
    pdf_pattern = re.compile(r"/media/[a-z0-9]+/[a-z0-9_.-]+\.pdf", re.I)
    decision_pattern = re.compile(r"(\d{1,2}/\d{1,2}/\d{4}) (\S.*)")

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
        for link in links:
            docket = " ".join(link.text_content().split())
            url = urljoin(self.url, link.get("href"))
            parsed = urlsplit(url)
            rows = link.xpath("ancestor::p[1]")
            if not (
                rows
                and self.docket_pattern.fullmatch(docket)
                and parsed.scheme == "https"
                and parsed.netloc == self.host
                and not (parsed.query or parsed.fragment)
                and self.pdf_pattern.fullmatch(parsed.path)
            ):
                raise ValueError("Unrecognized Arizona Tax Court decision link")
            row = " ".join(rows[0].text_content().split())
            label = self.decision_pattern.fullmatch(row.removeprefix(docket + " "))
            if label is None or url in decisions:
                raise ValueError("Ambiguous Arizona Tax Court decision entry")
            filed, name = label.groups()
            decisions[url] = {
                "docket": docket,
                "name": name,
                "date": datetime.strptime(filed, "%m/%d/%Y").date().isoformat(),
                "url": url,
            }

        self.cases = list(decisions.values())

    @override
    async def download_content(self, download_url, **kwargs):
        await asyncio.sleep(self.request_delay)
        try:
            return await super().download_content(download_url, **kwargs)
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
            return self.cleanup_content(response.content)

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
