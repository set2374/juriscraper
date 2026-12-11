"""Native transport for public judicial registers that link to original PDFs."""

import asyncio
import os
import re
from time import monotonic
from urllib.parse import unquote, urlsplit
from urllib.robotparser import RobotFileParser

from httpx import AsyncClient, Headers

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.microservices_utils import MICROSERVICE_URLS
from juriscraper.OpinionSiteLinear import OpinionSiteLinear

AGENT = "Litigus Library public opinion collection"
RESTRICTED_ORIGINAL_TEXT = re.compile(
    r"\b[A-Z]\d{3}\s*-\s*\d{3}\s*-\s*\d{2}\s*-\s*\d{3}\s*-?\s*\d\b"
    r"|\b\d{3}-\d{2}-\d{4}\b"
    r"|\b(?:under seal|sealed record|social security number|minor child|juvenile)\b",
    re.I,
)


class PublisherOriginalSite(OpinionSiteLinear):
    """Shared transport for publisher PDF archives independently bound to docket identity."""

    archive_name: str
    origin: str
    catalogue: str
    pdf_path: re.Pattern[str]
    checkpoint_published_originals = True
    recheck_all_published_documents = True
    publisher_metadata_authoritative = True
    assess_pdf_text_density = True

    def __init__(self, *args, **kwargs):
        kwargs.update(trust_env=False, follow_redirects=False)
        kwargs.setdefault("user_agent", AGENT)
        super().__init__(*args, **kwargs)
        self.court_id = self.__module__
        self.url = self.catalogue
        self.status = "Unpublished"
        self.publisher_original_hold_count = 0
        self.rules = None
        self.request_delay = 1.25
        self.next_request = 0.0

    def require_publisher_response(self, response):
        if (
            response.status_code in (401, 403, 429)
            or any(name in response.headers for name in ("retry-after", "cf-mitigated", "x-amzn-waf-action"))
        ):
            # Deliberately avoid the controller's transient transport retry.
            raise ValueError(f"{self.archive_name} publisher declined the request")

    async def _download(self, request_dict=None):
        if self.test_mode_enabled():
            return await super()._download(request_dict)
        if self.rules is None:
            robots_url = f"{self.origin}/robots.txt"
            response = await self.request["session"].get(
                robots_url, headers=self.request["headers"], timeout=15,
            )
            self.require_publisher_response(response)
            if response.status_code not in (200, 404, 410):
                response.raise_for_status()
                raise ValueError(f"{self.archive_name} robots policy is unavailable")
            rules = RobotFileParser(robots_url)
            if response.status_code == 200:
                if len(response.content) > 100_000 or not re.search(r"(?im)^\s*user-agent:", response.text):
                    raise ValueError(f"{self.archive_name} robots policy is indeterminate")
                rules.parse(response.text.splitlines())
                self.request_delay = max(self.request_delay, rules.crawl_delay(AGENT) or 0)
            else:
                if re.search(r"captcha|access denied", response.text, re.I):
                    raise ValueError(f"{self.archive_name} robots response is an access challenge")
                rules.parse([])
            self.rules = rules
            await asyncio.sleep(self.request_delay)
        if not self.rules.can_fetch(AGENT, self.url):
            raise ValueError(f"{self.archive_name} publisher excludes the register")
        payload = await super()._download(request_dict)
        self.next_request = monotonic() + self.request_delay
        return payload

    def _post_process_response(self):
        if not self.test_mode_enabled():
            self.require_publisher_response(self.request["response"])
        super()._post_process_response()

    def _get_case_dates(self):
        return [case["date"] for case in self.cases]

    def archive_contains_url(self, url):
        parts = urlsplit(url)
        return (
            (parts.scheme, parts.netloc, parts.query, parts.fragment)
            == ("https", urlsplit(self.origin).netloc, "", "")
            and self.publisher_document_path.fullmatch(unquote(parts.path).lstrip("/")) is not None
        )

    @property
    def publisher_document_path(self):
        return self.pdf_path

    async def download_content(self, download_url, doctor_is_available=True, media_root=""):
        if self.test_mode_enabled():
            return await super().download_content(download_url, doctor_is_available, media_root)
        body = await self.fetch_publisher_original(download_url, "application/pdf")
        original = self.unwrap_publisher_original(download_url, body)
        if not original.startswith(b"%PDF-"):
            raise InvalidDocumentError(f"{self.archive_name} original is not a PDF")
        return original

    async def fetch_publisher_original(self, download_url, media_type):
        if (
            not self.archive_contains_url(download_url)
            or self.rules is None
            or not self.rules.can_fetch(AGENT, download_url)
        ):
            raise InvalidDocumentError(f"{self.archive_name} original is outside the permitted archive")
        await asyncio.sleep(max(0, self.next_request - monotonic()))
        # The catalogue can negotiate a different format from its linked original.
        headers = Headers(self.request["headers"])
        headers["Accept"] = media_type
        try:
            async with self.request["session"].stream(
                "GET", download_url, headers=headers, timeout=40,
            ) as response:
                self.require_publisher_response(response)
                if response.status_code in (404, 410):
                    raise InvalidDocumentError(f"{self.archive_name} original is unavailable")
                response.raise_for_status()
                if re.search(r"\b(?:noindex|none)\b", response.headers.get("x-robots-tag", ""), re.I):
                    raise InvalidDocumentError(f"{self.archive_name} publisher restricts indexing of this original")
                if response.headers.get("content-type", "").partition(";")[0].strip().lower() != media_type:
                    raise ValueError(f"{self.archive_name} publisher returned unexpected document content")
                body = bytearray()
                async for block in response.aiter_bytes(65536):
                    body.extend(block)
                    if len(body) > 25_000_000:
                        raise InvalidDocumentError(f"{self.archive_name} original exceeds the document size bound")
        finally:
            self.next_request = monotonic() + self.request_delay
        return bytes(body)

    async def extract_publisher_text(self, original):
        """Extract every page of a newly discovered original with native Doctor."""
        host = os.environ.get("DOCTOR_HOST", "http://cl-doctor:5050")
        endpoint = MICROSERVICE_URLS["document-extract"].format(host.rstrip("/"))
        files = {"file": ("opinion.pdf", original, "application/pdf")}
        async with AsyncClient(trust_env=False, timeout=120) as doctor:
            response = await doctor.post(
                endpoint, files=files, params={"ocr_available": True},
            )
            response.raise_for_status()
        extraction = response.json()
        text = extraction.get("content")
        if not isinstance(text, str) or not text.strip():
            raise InvalidDocumentError(f"{self.archive_name} original has no verified extraction")
        pages = text.split("\f")
        if not pages[-1].strip():
            pages.pop()
        if len(pages) != extraction.get("page_count") or any(not page.strip() for page in pages):
            raise InvalidDocumentError(f"{self.archive_name} original has an incomplete page extraction")
        return text

    @staticmethod
    def unwrap_publisher_original(download_url, content):
        """Return the publisher PDF bytes when the response has a separate envelope."""
        return content

    @staticmethod
    def publisher_docket_family(docket):
        alternatives = ["[[:space:]-]*".join(map(re.escape, part.strip().split("-")))
                        for part in docket.split(",")]
        return rf"(^|,[[:space:]]*)({'|'.join(alternatives)})([[:space:]]*,|$)"
