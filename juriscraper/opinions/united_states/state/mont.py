# Author: Michael Lissner
# Date created: 2013-06-03
# Date updated: 2020-02-25

import asyncio
import re

from httpx import HTTPStatusError

from typing_extensions import override

from juriscraper.AbstractSite import logger
from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.OpinionSite import ExtractedMetaData
from juriscraper.OpinionSiteLinear import OpinionSiteLinear


class Site(OpinionSiteLinear):
    # Home: https://juddocumentservice.mt.gov/getDailyOrders
    base_url = "https://juddocumentservice.mt.gov"
    download_base = f"{base_url}/getDocByCTrackId?DocId="
    recheck_all_published_documents = True
    checkpoint_published_originals = True
    assess_pdf_text_density = True
    request_delay = 1.6
    cite_regex = r"((19|20)\d{2}\sMT\s\d{1,3}[A-Z]?)"

    # The feed marks some final orders by label and others by operative text.
    final_order_label = re.compile(r"^Order\s*-\s*Final Disposition\s*:", re.I)
    rehearing_order_label = re.compile(
        r"^Order\s*-\s*(?:Deny|Grant)\s*-\s*Petition for Rehearing\.?$",
        re.I,
    )
    operative_order = re.compile(
        r"^Order\s*-\s*IT IS (?:(?:HEREBY|THEREFORE|NOW) )?ORDERED\b",
        re.I,
    )
    operative_case_disposition = re.compile(
        r"\b(?:ORDERED(?:\s+that|:\s*\d+\.)|and)\s+(?:this|the) "
        r"(?:appeal|case|matter|proceeding) is (?:hereby )?DISMISSED\b"
        r"(?![ ,]+(?:in part|as to|only\b|except\b))"
        r"|\bthis (?:case|matter|proceeding) is (?:hereby )?CLOSED "
        r"(?:as of|on) this Order['’]s date\b",
        re.I,
    )
    operative_rehearing_disposition = re.compile(
        r"\bORDERED\s+that\s+(?:(?:the\s+)|(?:[^.!?;]{1,80}['’]s\s+))?"
        r"petition for rehearing is (?:hereby )?(?:DENIED|GRANTED)\b"
        r"(?![ ,]+(?:in part|as to|only\b|except\b))",
        re.I,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.court_id = self.__module__
        self.url = f"{self.base_url}/getDailyOrders"
        self.expected_content_types = None
        self.should_have_results = True
        self.published_original_checkpoint_urls: set[str] = set()

    @classmethod
    def is_final_order(cls, description: str) -> bool:
        description = " ".join(description.split())
        if cls.final_order_label.match(
            description
        ) or cls.rehearing_order_label.match(description):
            return True
        return bool(
            cls.operative_order.match(description)
            and (
                cls.operative_case_disposition.search(description)
                or cls.operative_rehearing_disposition.search(description)
            )
        )

    @override
    def _process_html(self) -> None:
        for row in self.html:
            description = row["documentDescription"]
            is_opinion = description.startswith("Opinion")
            is_final_order = self.is_final_order(description)
            if not is_opinion and not is_final_order:
                logger.info("Skipping row with description %s", description)
                continue

            status = (
                "Published"
                if is_opinion and "Published" in description
                else "Unpublished"
            )

            docket = row["caseNumber"]
            if docket.startswith("DA"):
                nature = "Direct Appeal"
            elif docket.startswith("OP"):
                nature = "Original Proceeding"
            elif docket.startswith("PR"):
                nature = "Professional Regulation"
            elif docket.startswith("AF"):
                nature = "Administrative File"
            else:
                nature = "Unknown"

            author = ""
            disposition = ""
            summary = ""
            if author_match := re.search(
                r"Justice (?P<author>.*?)\s*(?:author(ed)?|,|-|\.)",
                description,
                re.I,
            ):
                author = author_match.group("author")
                disposition = description[author_match.end() :].strip(" .,-")
                disposition = disposition[:1].upper() + disposition[1:]
            else:
                summary = description

            url = self.download_base + row["cTrackId"]
            if is_final_order and not is_opinion:
                self.published_original_checkpoint_urls.add(url)
            self.cases.append(
                {
                    "url": url,
                    "status": status,
                    "date": row["fileDate"],
                    "name": row["title"],
                    "docket": docket,
                    "nature_of_suit": nature,
                    "author": author,
                    "disposition": disposition,
                    "summary": summary,
                }
            )

    @override
    async def download_content(self, download_url, **kwargs):
        if download_url not in self.published_original_checkpoint_urls:
            return await super().download_content(download_url, **kwargs)
        await asyncio.sleep(self.request_delay)
        try:
            return await super().download_content(download_url, **kwargs)
        except HTTPStatusError as exc:
            content_type = exc.response.headers.get("content-type", "")
            is_publisher_error = (
                exc.response.status_code == 500
                and str(exc.request.url) == download_url
                and content_type.split(";", 1)[0].strip().lower()
                == "application/json"
            )
            if not is_publisher_error:
                raise
            raise InvalidDocumentError(
                "Montana publisher returned HTTP 500 for a listed order"
            ) from exc

    @override
    def extract_from_text(self, scraped_text: str) -> ExtractedMetaData:
        """Extract citation, and OriginatingCourtInformation from text

        :param scraped_text: Text of scraped content
        :return: date filed
        """
        result: ExtractedMetaData = {}
        first_text = scraped_text[:400]
        if match := re.search(self.cite_regex, first_text):
            result["Citation"] = match.group(0)

        lower_court_pattern = re.compile(
            r"""
                APPEAL\s+FROM:\s+
                (?P<lower_court>.*?)(?:,\s+Cause)
                (?:.*?No\.\s+(?P<lower_court_docket>[^\n,]+))?
                (?:.*?Honorable\s+(?P<judge>.+?),\s*Presiding\s*Judge)?
            """,
            re.X | re.DOTALL,
        )

        if match := lower_court_pattern.search(scraped_text):
            lower_court = re.sub(
                r"\s+", " ", match.group("lower_court")
            ).strip()
            result.setdefault("Docket", {})["appeal_from_str"] = lower_court
            lower_court_judge = match.group("judge")
            if lower_court_judge:
                result.setdefault("OriginatingCourtInformation", {})[
                    "assigned_to_str"
                ] = lower_court_judge
            lower_court_docket = match.group("lower_court_docket")
            if lower_court_docket:
                result.setdefault("OriginatingCourtInformation", {})[
                    "docket_number"
                ] = lower_court_docket

        docket_number_pattern = re.compile(r"(DA|OP)\s[0-9]{2}-[0-9]{4}")
        if match := docket_number_pattern.search(scraped_text):
            result.setdefault("Docket", {})["docket_number"] = match.group(0)

        return result

    @staticmethod
    def cleanup_content(content: str | bytes) -> str:
        """Raise an error if the content is invalid; otherwise just return it

        Not cleaning up in the common sense; but avoids ingesting error
        pages. This source does not mark the error page with an error status
        and does not have content type headers; so we can't detect the error
        through standard controls

        The content may be a string if it's a string error response, like in
        https://storage.courtlistener.com/txt/2025/01/17/mercer_v._dphhs.txt

        When the content is PDF bytes, it contains the
        'DOCUMENT UNAVAILABLE FOR VIEWING' string. However, we can't access
        that value directly on the bytes. Luckyly, all those PDFs have the
        same hash, so it won't be a big problem. Check #1323 for more info

        :param content: the downloaded content; maybe a string or PDF bytes
        :return: the downloaded content, unchanged
        """
        if isinstance(content, str) and (
            "No document found with CTrack ID" in content[:1000]
            or "Your support ID is" in content[:1000]
        ):
            raise InvalidDocumentError(content)

        return content
