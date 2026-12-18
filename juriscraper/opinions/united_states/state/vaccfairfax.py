"""Public opinion letters of the Fairfax Circuit Court in Virginia."""

from datetime import date, datetime
import json
import os
import re
from urllib.parse import urljoin, urlsplit

from juriscraper.AbstractSite import logger
from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.utils import read_catalogue_correction_packet
from juriscraper.OpinionSiteLinear import OpinionSiteLinear


PUBLISHER = "www.fairfaxcounty.gov"
REGISTER = f"https://{PUBLISHER}/circuit/court-information/opinion-letters"
DIRECTORY = "/circuit/sites/circuit/files/assets/documents/pdf/opinions/"
DOCKET = re.compile(r"\b(?:AD|CH|CL|CR|FE|FI|JA|JJ|KM|MI)[- ]\d{4}[- ]\d{1,8}\b", re.I)
COURT = re.compile(
    r"fairfax (?:county )?circuit court|circuit court (?:of|for) (?:the county of )?fairfax"
    r"|(?:nineteenth|19th) judicial circuit|circuit court.{0,70}fairfax county", re.I
)
SEALED_CAPTION = re.compile(r"\bsealed\b", re.I)


def cell_text(node):
    return " ".join(" ".join(node.itertext()).split())


class Site(OpinionSiteLinear):
    checkpoint_published_originals = True
    publisher_metadata_authoritative = True
    publisher_match_raw_docket = True
    publication_scope = "selected_trial_archive"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.url = REGISTER
        self.court_id = self.__module__
        self.status = "Unpublished"
        self.publisher_rows = {}
        self.review_holds = {}

    def load_review_holds(self):
        try:
            path = os.environ["LITIGUS_NATIVE_VA_FAIRFAX_REVIEW_HOLDS"]
            holds = read_catalogue_correction_packet(path)
            for url, hold in holds.items():
                parsed = urlsplit(url)
                if (
                    parsed.scheme != "https" or parsed.netloc != PUBLISHER
                    or parsed.query or parsed.fragment
                    or not re.fullmatch(re.escape(DIRECTORY) + r"[^/]+[.]pdf", parsed.path, re.I)
                    or date.fromisoformat(hold["date"]).isoformat() != hold["date"]
                    or not all(DOCKET.fullmatch(value) for value in hold["docket"].split(", "))
                    or hold["reason"] not in {"caption", "court_docket_or_date", "sealed"}
                ):
                    raise ValueError("Invalid reviewed Fairfax hold")
            return holds
        except (AttributeError, KeyError, OSError, TypeError, ValueError) as error:
            raise InvalidDocumentError("Could not verify the Fairfax review holds") from error

    def _process_html(self):
        self.review_holds = self.load_review_holds()
        table = self.html.xpath('//table[thead/tr/th[contains(normalize-space(.), "Case Style")]]')
        if len(table) != 1:
            raise InvalidDocumentError("Expected exactly one Fairfax opinion register")
        cases = {}
        for row in table[0].xpath("./tbody/tr[td]"):
            cells = row.xpath("./td")
            if len(cells) != 4:
                raise InvalidDocumentError("Unrecognized Fairfax opinion register row")
            listed, caption, docket_list, _ = map(cell_text, cells)
            links = cells[3].xpath("./a/@href")
            dockets = [value.upper().replace(" ", "-") for value in DOCKET.findall(docket_list)]
            remainder = DOCKET.sub("", docket_list).strip(" ,;")
            if (not caption or not dockets or len(dockets) != len(set(dockets))
                    or len(links) != 1 or re.sub(r"\band\b|[ ,;]", "", remainder, flags=re.I)):
                raise InvalidDocumentError("Unrecognized Fairfax docket group or locator")
            try:
                day = datetime.strptime(listed, "%m/%d/%Y").date()
            except ValueError as error:
                raise InvalidDocumentError("Invalid Fairfax listing date") from error
            url = urljoin(REGISTER, links[0])
            parts = urlsplit(url)
            if (parts.scheme != "https" or parts.netloc != PUBLISHER or parts.query or parts.fragment
                    or not re.fullmatch(re.escape(DIRECTORY) + r"[^/]+[.]pdf", parts.path, re.I)
                    or url in cases):
                raise InvalidDocumentError("Unrecognized or repeated Fairfax PDF locator")
            cases[url] = {"name": caption, "docket": ", ".join(dockets), "url": url, "date": day.isoformat()}
        if not cases:
            raise InvalidDocumentError("Fairfax opinion register contains no documents")
        self.publisher_rows = cases
        self.cases = list(cases.values())
        public_rows = [
            {key: row[key] for key in ("docket", "date", "url")}
            for row in self.cases if not SEALED_CAPTION.search(row["name"])
        ]
        logger.info(
            "Fairfax Circuit Court opinion-letter register: %s",
            json.dumps({
                "schema_version": 1, "feed_count": len(public_rows),
                "publisher_row_count": len(self.cases),
                "publisher_sealed_count": len(self.cases) - len(public_rows),
                "orders": public_rows,
            }, separators=(",", ":")),
        )

    def publisher_checkpoint_matches(self, url, docket, filed):
        row = self.publisher_rows.get(url)
        return bool(row and row["docket"] == docket and row["date"] == filed.isoformat())

    @staticmethod
    def publisher_docket_family(docket):
        alternatives = []
        for value in docket.split(", "):
            code, year, number = value.split("-")
            alternatives.append(rf"{code}[[:space:]-]*{year}[[:space:]-]+0*{int(number)}")
        return rf"(^|,)[[:space:]]*({'|'.join(alternatives)})[[:space:]]*(,|$)"

    def identify_publisher_document(self, item, text):
        url, docket, filed = (item[key] for key in ("download_urls", "docket_numbers", "case_dates"))
        if not self.publisher_checkpoint_matches(url, docket, filed):
            raise InvalidDocumentError("Fairfax register identity needs review")
        if SEALED_CAPTION.search(self.publisher_rows[url]["name"]):
            raise InvalidDocumentError("The publisher labels this Fairfax entry sealed")
        if url in self.review_holds or any(
            (docket, filed.isoformat()) == (hold["docket"], hold["date"])
            for hold in self.review_holds.values()
        ):
            raise InvalidDocumentError("Fairfax source identity is pending reviewed release")
        normalized = " ".join(text.replace("–", "-").replace("—", "-").split())
        header = normalized[:8500] + " " + normalized[-1600:]
        if not COURT.search(header):
            raise InvalidDocumentError("Missing Fairfax trial court heading")
        month = filed.strftime("%B")
        date_pattern = rf"\b(?:{month}\s+0?{filed.day}\s*,?\s*{filed.year}|0?{filed.month}[/.-]0?{filed.day}[/.-](?:{filed.year}|{filed.year % 100:02}))\b"
        if not re.search(date_pattern, header, re.I):
            raise InvalidDocumentError("Fairfax register date needs original-document review")
        for value in docket.split(", "):
            code, year, number = value.split("-")
            pattern = rf"\b{code}\s*[-]?\s*{year}\s*[-]\s*0*{int(number)}\b"
            if not re.search(pattern, normalized, re.I):
                numeric = rf"\b(?:case\s*(?:no[.]?|number)|case)\s*:?\s*{year}\s*-\s*0*{int(number)}\b"
                if ", " in docket or not re.search(numeric, header, re.I):
                    raise InvalidDocumentError("Original does not establish every Fairfax docket")
        return docket, filed
