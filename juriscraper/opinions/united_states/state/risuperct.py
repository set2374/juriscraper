"""Rhode Island Superior Court dispositions from the Judiciary register."""

import asyncio
import re
from datetime import date, datetime
from hashlib import sha256
from urllib.parse import quote, unquote, urlencode

from typing_extensions import override

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.OpinionSiteLinear import OpinionSiteLinear


class Site(OpinionSiteLinear):
    endpoint = "https://www.courts.ri.gov/_api/search/query"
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
        self.url = self._page_url(0)
        self.request["headers"]["Accept"] = "application/json;odata=verbose"
        self.request["parameters"]["follow_redirects"] = False

    def _page_url(self, offset):
        types = " OR ".join(
            f"ContentType:{kind}" for kind in self.publication_types
        )
        query = (
            f"RIJCourt:Superior AND ({types})"
            f" AND RefinableDate03>={self.first_day}"
            f" AND RefinableDate03<{self.end_day}"
        )
        parameters = {
            "querytext": f"'{query}'",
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
            fields["RIJCourt"] != "Superior"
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
        _, corrected, digest = receipt
        if not set(from_path).intersection(
            self.case_number.findall(corrected)
        ):
            raise ValueError("Rhode Island docket receipt disagrees with URL")
        original = await self.download_content(
            case["url"], doctor_is_available=False
        )
        if sha256(original).hexdigest() != digest:
            raise ValueError("Rhode Island docket receipt original changed")
        case["docket"] = corrected
        case["content"] = original

    @override
    @staticmethod
    def cleanup_content(content):
        if not isinstance(content, bytes) or not content.startswith(b"%PDF-"):
            raise InvalidDocumentError("Rhode Island original is not a PDF")
        return content
