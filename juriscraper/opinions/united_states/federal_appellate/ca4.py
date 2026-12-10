import re
import unicodedata
from datetime import date, datetime
from urllib.parse import urlsplit

from dateutil.relativedelta import relativedelta
from typing_extensions import override

from juriscraper.AbstractSite import logger
from juriscraper.OpinionSiteLinear import OpinionSiteLinear
from juriscraper.PublisherOriginalSite import PublisherOriginalSite


def _pdf_pages(text: str) -> list[str]:
    return text[:-1].split("\f") if text.endswith("\f") else []


def _page_words(page: str) -> list[str]:
    return unicodedata.normalize("NFKC", page).split()


def _govinfo_pages(text: str, docket: str, filed: date) -> list[list[str]]:
    """Validate every stamp before returning the text of the stamped pages."""
    docket_match = re.fullmatch(r"(\d{2})-(\d{1,5})", docket)
    pages = _pdf_pages(text)
    if docket_match is None or not pages:
        return []
    year, number = docket_match.groups()
    stamp_pattern = re.compile(
        rf"USCA4 Appeal: {year}-0*{int(number)}[ \t]+Doc: (\d+)[ \t]+"
        rf"Filed: {filed:%m/%d/%Y}[ \t]+Pg: (\d+) of {len(pages)}"
        r"[ \t]*\r?\n"
    )
    document_number = None
    words = []
    for page_number, page in enumerate(pages, 1):
        page = page.lstrip()
        stamp = stamp_pattern.match(page)
        if (
            stamp is None
            or int(stamp[2]) != page_number
            or document_number not in (None, stamp[1])
        ):
            return []
        document_number = stamp[1]
        words.append(_page_words(page[stamp.end() :]))
    return words if words[0] else []


def matches_govinfo_edition(
    official_text: str, govinfo_text: str, docket: str, filed: date
) -> bool:
    """Prove that a court original and a stamped GovInfo PDF have equal text."""
    mirror = _govinfo_pages(govinfo_text, docket, filed)
    official = [_page_words(page) for page in _pdf_pages(official_text)]
    return bool(mirror) and official == mirror


def matches_govinfo_mirrors(
    first_text: str,
    first_docket: str,
    second_text: str,
    second_docket: str,
    filed: date,
) -> bool:
    """Prove full-text equality between two independently stamped mirrors."""
    first = _govinfo_pages(first_text, first_docket, filed)
    return bool(first) and first == _govinfo_pages(second_text, second_docket, filed)


def amended_release_date(released: date) -> str:
    return f"Amended release {released:%Y-%m-%d}"


class OfficialRecentSite(PublisherOriginalSite):
    """Read the court's recent list separately from the GovInfo archive."""

    archive_name = "Fourth Circuit recent opinions"
    origin = "https://www.ca4.uscourts.gov"
    catalogue = f"{origin}/opinions/recent-opinions"
    pdf_path = re.compile(
        r"opinions/(?P<year>\d{2})-?(?P<number>\d{1,4})"
        r"(?P<edition>[A-Z]?)\.(?P<status>[PpUu])\.pdf"
    )
    heading_pattern = re.compile(
        r"(?P<year>\d{2})-?(?P<number>\d{1,4})"
        r"(?P<edition>[A-Z]?)\.(?P<status>[PU])\s+(?P<caption>.+)"
    )
    empty_heading = re.compile(
        r"No (?:Published )?Opinions of the Court released on "
        r"\d{2}/\d{2}/\d{4}"
    )
    should_have_results = True
    checkpoint_published_originals = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.status = None

    @override
    def _process_html(self) -> None:
        cases_by_url = {}
        for row in self.html.xpath(
            "//li[contains(concat(' ', normalize-space(@class), ' '), ' sfnewsListItem ')]"
        ):
            title = " ".join(row.xpath("string(h3)").split())
            links = row.xpath("./div//a/@href")
            if not links and self.empty_heading.fullmatch(title):
                continue
            heading = self.heading_pattern.fullmatch(title)
            if (
                len(links) != 1
                or heading is None
                or not self.archive_contains_url(links[0])
            ):
                raise ValueError(
                    f"Unexpected Fourth Circuit release listing: {title!r}"
                )
            (url,) = links
            original = self.pdf_path.fullmatch(urlsplit(url).path.lstrip("/"))
            status = {"P": "Published", "U": "Unpublished"}[heading["status"]]
            designation = row.xpath("normalize-space(./div[1])").casefold()
            amended = designation == f"amended {status.lower()} opinion"
            if (
                original is None
                or original["year"] != heading["year"]
                or int(original["number"]) != int(heading["number"])
                or original["status"].upper() != heading["status"]
                or heading["edition"] not in ("", original["edition"])
                or not (amended or designation.startswith(f"{status.lower()} opinion "))
            ):
                raise ValueError(
                    f"Conflicting Fourth Circuit release metadata: {title!r}"
                )
            date_label = row.xpath(
                "normalize-space(./div[contains(@class, 'sfnewsMetaInfo')])"
            )
            released = datetime.strptime(date_label, "%B %d, %Y").date()
            case = {
                "name": heading["caption"],
                "url": url,
                "date": released,
                "other_date": amended_release_date(released) if amended else "",
                "status": status,
                "docket": f"{heading['year']}-{int(heading['number'])}",
            }
            if cases_by_url.setdefault(url, case) != case:
                raise ValueError(f"Conflicting Fourth Circuit listings for {url}")
        self.cases.extend(cases_by_url.values())


class Site(OpinionSiteLinear):
    oldest_opinion = "2002-03-20"
    court_name = "United States Court of Appeals for the Fourth Circuit"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.url = "https://www.govinfo.gov/wssearch/search"
        self.court_id = self.__module__
        self.method = "POST"
        self.expected_content_types = ["application/pdf"]

        self.start = (date.today() - relativedelta(months=1)).strftime(
            "%Y-%m-%d"
        )
        self.end = date.today().strftime("%Y-%m-%d")
        self.date_range = f"{self.start},{self.end}"
        self.parameters = {}
        self.update_parameters()
        self.make_backscrape_iterable(kwargs)

    @override
    def make_backscrape_iterable(self, kwargs: dict) -> None:
        """Make back scrape iterable

        :param kwargs: the back scraping params
        :return: None
        """
        start_str = kwargs.get("backscrape_start", self.oldest_opinion)
        end_str = kwargs.get("backscrape_end", self.end)

        start_date = datetime.strptime(start_str, "%Y-%m-%d").date()
        end_date = datetime.strptime(end_str, "%Y-%m-%d").date()

        date_ranges: list[str] = []
        current = start_date

        while current <= end_date:
            week_end = min(current + relativedelta(days=7), end_date)
            date_ranges.append(f"{current:%Y-%m-%d},{week_end:%Y-%m-%d}")
            current = week_end + relativedelta(days=1)

        self.back_scrape_iterable = date_ranges

    @override
    def _process_html(self) -> None:
        """Process CA4 Opinions

        :return: None
        """
        for row in self.html["resultSet"]:
            line2 = row.get("line2")
            if (
                "OPINION" not in line2
                or "day, " not in line2
                or "OPINION ATTACHMENT" in line2
            ):
                logger.debug("Skipping %s", line2)
                continue

            teaser = row.get("fieldMap").get("teaser")
            metadata = self.extract_metadata(teaser)
            is_published = " PUBLISHED" in line2
            case = {
                "docket": row["line1"].split()[0],
                "name": row.get("fieldMap").get("title"),
                "url": row.get("fieldMap").get("url"),
                "date": row["line2"].split("day, ")[1].strip("."),
                "status": "Published" if is_published else "Unpublished",
                "per_curiam": "PER CURIAM" in line2,
            }
            case.update(metadata)
            self.cases.append(case)

    def extract_metadata(self, teaser: str) -> dict[str, str]:
        """Extract out various metadata fields

        Method leaves in a few regex patterns that we do not currently support
        but could be added to our ingestion pipeline.

        :param teaser: The teaser line provided in some opinions
        :return: Extracted data
        """
        if not teaser:
            return {"lower_court": "", "lower_court_number": ""}
        patterns = {
            "lower_court": re.compile(
                r"""
                (?:
                   Appeal(?:s)?\s+from\s+the\s+
                 | On\s+Petition\s+for\s+Review\s+of\s+an\s+Order\s+of\s+the\s+
                )
                (?P<lower_court>[^.,]+?)
                (?=[\.,])
                """,
                re.X,
            ),
            "lower_court_number": re.compile(
                r"""
                \(\s*
                (?P<lower_court_number>\d+:\d{2}-[a-z]{2}-\d+(?:-[\w-]+)*)
                \s*\)
                """,
                re.IGNORECASE | re.VERBOSE,
            ),
            # "date_argued": re.compile(
            #     r"Argued:\s*(?P<date_argued>[A-Z][a-z]+ \d{1,2}, \d{4})"),
            # "date_decided": re.compile(
            #     r"Decided:\s*(?P<date_decided>[A-Z][a-z]+ \d{1,2}, \d{4})"),
            # "amended_date": re.compile(
            #     r"Amended:\s*(?P<amended_date>[A-Z][a-z]+ \d{1,2}, \d{4})"),
            # "panel_str": re.compile(r"Before\s+(?P<panel_str>[^.]+)"),
        }
        metadata: dict[str, str] = {}
        for name, pat in patterns.items():
            m = pat.search(teaser)
            match = m.group(name) if m else ""
            if (
                match.strip()
                == "United States District Court for the Southern District of West"
            ):
                match = "United States District Court for the Southern District of West Virginia"
            metadata[name] = match
        return metadata

    def update_parameters(self):
        """Update the date range parameter"""

        self.request["parameters"]["json"] = {
            "historical": True,
            "offset": 0,
            "query": f"collection:(USCOURTS) AND publishdate:range({self.date_range})  AND  courtname:(United States Court of Appeals for the Fourth Circuit)",
            "pageSize": 100,
            "sortBy": "2",  # 2 -> newest to oldest
        }

    async def _download_backwards(self, date_range) -> None:
        """Download backward

        :param date_range: the date range as a string
        :return: None
        """
        self.date_range = date_range
        self.update_parameters()
        self.html = await self._download()
        self._process_html()
