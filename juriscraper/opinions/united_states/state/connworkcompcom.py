"""Connecticut Compensation Review Board opinions published as HTML."""

import re
from datetime import datetime
from urllib.parse import urljoin

from lxml import etree, html

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.utils import clean_attribute
from juriscraper.PublisherOriginalSite import PublisherOriginalSite


MONTHS = (
    "January|February|March|April|May|June|July|August|September|October|November|December"
)
FILED = re.compile(rf"\b(?:{MONTHS})\s+\d{{1,2}},\s*\d{{4}}\b", re.I)
DOCKETS = re.compile(r"\b\d{4}\s+CRB-\d{1,2}-\d{2}-\d{1,2}\b", re.I)
LISTED_DOCKET = re.compile(r"(\b\d{4}\s+CRB)[ -](\d{1,2})[ -](\d{2})[ -](\d{1,2})\b", re.I)
EMPTY_LISTING = re.compile(r"Date LINK CASE NO\. CRB\s*:\s*CLAIM NO\.", re.I)
OPINION_BLOCKS = frozenset({"p", "div", "h2", "h3", "h4", "h5", "li", "blockquote", "td"})
ARTICLE_BODY = "//*[contains(concat(' ',normalize-space(@class),' '),' article-body ')]"
HTML_PARSER = html.HTMLParser(encoding="utf-8", no_network=True)
PETITION = re.compile(r"\bpetitions?\s+for\s+review\b", re.I)
APPEAL = re.compile(
    rf"^This\s+appeal\s+from\s+the\s+{FILED.pattern}.{{1,750}}?\bwas\s+heard\s+"
    rf"{FILED.pattern}\s+before\s+a\s+Compensation\s+Review\s+Board\s+panel\s+"
    r"consisting\s+of\b.{1,600}?^OPINION$",
    re.I | re.M | re.S,
)
REMAND = re.compile(
    r"^REMAND ORDER\nPursuant\s+to\s+the\s+Supreme\s+Court\s+decision\b"
    r".{1,1500}?\bThis\s+matter\s+is\s+remanded\s+to\s+an\s+Administrative\s+Law\s+Judge\b",
    re.I | re.M | re.S,
)


def printable(value):
    return " ".join(value.split())


def dates_and_dockets(header):
    match = FILED.search(header)
    if match is None:
        raise InvalidDocumentError("Connecticut Board opinion lacks its filing date")
    try:
        filed = datetime.strptime(printable(match[0]), "%B %d, %Y").date()
    except ValueError as error:
        raise InvalidDocumentError("Connecticut Board opinion has an invalid filing date") from error
    dockets = [printable(docket).upper() for docket in DOCKETS.findall(header)]
    if not dockets or len(dockets) != len(set(dockets)):
        raise InvalidDocumentError("Connecticut Board opinion lacks distinct docket numbers")
    return ", ".join(dockets), filed


def rendered_text(element):
    parts = [element.text or ""]
    for child in element:
        if isinstance(child.tag, str):
            if child.tag in OPINION_BLOCKS or child.tag == "br":
                parts.append("\n")
            parts.append(rendered_text(child))
            if child.tag in OPINION_BLOCKS:
                parts.append("\n")
        parts.append(child.tail or "")
    return "".join(parts)


class Site(PublisherOriginalSite):
    archive_name = "Connecticut Compensation Review Board"
    origin = "https://portal.ct.gov"
    catalogue = f"{origin}/wcc/knowledge-base/articles/crb-opinions/crb-opinions"
    publisher_document_path = re.compile(
        r"wcc/knowledge-base/articles/crb-opinions/\d{4}/[a-z\d-]+", re.I
    )
    publisher_original_is_text = True
    publisher_checkpoint_listing_lag_days = 0
    audit_checkpoint_originals = True
    assess_pdf_text_density = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.status = "Unknown"
        self.request_delay = 3

    def _process_html(self):
        self.listed = {}
        rejected = set()
        headings = self.html.xpath(ARTICLE_BODY + "/h5")
        for heading in headings:
            year = re.fullmatch(r"(\d{4}) Opinions", printable(heading.text_content()))
            if not year:
                continue
            for node in heading.itersiblings():
                if node.tag == "h5":
                    break
                links = [
                    link for link in node.xpath(".//a[@href]")
                    if printable(link.text_content()) or len(link)
                    or link.get("aria-label") or link.get("title")
                ]
                if not links or EMPTY_LISTING.fullmatch(printable(node.text_content())):
                    continue
                try:
                    case = self.listing(node, links, int(year[1]))
                except InvalidDocumentError:
                    self.publisher_original_hold_count += 1
                    continue
                url = case["url"]
                if url in rejected:
                    continue
                if self.listed.setdefault(url, case) != case:
                    del self.listed[url]
                    rejected.add(url)
                    self.publisher_original_hold_count += 1
        if not self.listed:
            raise InvalidDocumentError("Connecticut Board register contains no valid opinion rows")
        self.cases.extend(self.listed.values())

    def listing(self, node, links, year):
        if len(links) != 1:
            raise InvalidDocumentError("Connecticut Board register has an ambiguous original")
        link = links[0]
        url = urljoin(self.catalogue, link.get("href"))
        name = printable(link.text_content())
        if not name or not self.archive_contains_url(url):
            raise InvalidDocumentError("Connecticut Board register has an unverified opinion URL")
        header = printable(node.text_content())
        header = LISTED_DOCKET.sub(r"\1-\2-\3-\4", header)
        header = re.sub(r"\bSetember(?=\s+\d)", "September", header, flags=re.I)
        docket, filed = dates_and_dockets(header)
        if filed.year != year:
            raise InvalidDocumentError("Connecticut Board register has a conflicting listing year")
        return {"name": name, "docket": docket, "date": filed, "url": url, "status": self.status}

    @staticmethod
    def publisher_docket_family(docket):
        alternatives = "|".join(map(re.escape, docket.split(", ")))
        return rf"(^|,[[:space:]]*)({alternatives})([[:space:]]*,|$)"

    def publisher_checkpoint_matches(self, url, docket, filed):
        row = self.listed.get(url)
        return row is not None and (row["docket"], row["date"]) == (docket, filed)

    async def download_content(self, download_url, doctor_is_available=True, media_root=""):
        original = await self.fetch_publisher_original(download_url, "text/html")
        return self.article_text(download_url, original)

    def article_text(self, url, original):
        case = self.listed[url]
        try:
            document = html.fromstring(original, parser=HTML_PARSER)
        except (etree.ParserError, ValueError) as error:
            raise InvalidDocumentError("Connecticut Board original is not a readable article") from error
        headings = document.xpath("//h1")
        bodies = document.xpath(ARTICLE_BODY)
        if (
            len(headings) != 1 or len(bodies) != 1
            or printable(headings[0].text_content()).casefold() != case["name"].casefold()
            or bodies[0].xpath(".//script|.//style|.//noscript|.//iframe|.//form|.//*[@hidden]|.//*[@aria-hidden='true']")
        ):
            raise InvalidDocumentError("Connecticut Board original does not identify one clean opinion")
        paragraphs = [
            line for raw in rendered_text(bodies[0]).splitlines() if (line := printable(raw))
        ]
        text = case["name"] + "\n\n" + "\n".join(paragraphs) + "\n"
        article = text.encode("utf-8")
        if not 1000 <= len(article) <= 200_000 or len(paragraphs) < 12:
            raise InvalidDocumentError("Connecticut Board opinion text is incomplete or too large")
        return article

    def identify_publisher_document(self, item, text):
        name, _, body = text.partition("\n\n")
        listing = self.listed.get(item["download_urls"])
        header = printable(re.split(r"\bAPPEARANCES\s*:", body, maxsplit=1, flags=re.I)[0]).upper()
        if (
            listing is None or name != listing["name"]
            or clean_attribute("case_names", name) != item["case_names"]
            or "COMPENSATION REVIEW BOARD" not in header
            or "COMMISSION" not in header
            or not (
                PETITION.search(body)
                or APPEAL.search(body)
                or (
                    item["download_urls"].endswith("-remand-order")
                    and REMAND.search(body)
                )
            )
        ):
            raise InvalidDocumentError("Connecticut Board opinion lacks its confirmed caption and tribunal")
        docket, filed = dates_and_dockets(header)
        if (docket, filed) != (item["docket_numbers"], item["case_dates"]) or not (
            self.publisher_checkpoint_matches(item["download_urls"], docket, filed)
        ):
            raise InvalidDocumentError("Connecticut Board opinion disagrees with the register docket or filing date")
        return docket, filed
