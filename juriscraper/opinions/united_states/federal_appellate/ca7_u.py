# CourtID: ca7
# Court Short Name: 7th Cir.

import re
from datetime import date, datetime
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

import feedparser

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.federal_appellate.ca7 import opinion_entry
from juriscraper.PublisherOriginalSite import PublisherOriginalSite

ORIGIN = "https://media.ca7.uscourts.gov"
ENDPOINT = "/cgi-bin/OpinionsWeb/processWebInputExternal.pl"
DOCUMENT = re.compile(
    r"Y(?P<year>[0-9]{4})/D(?P<month>[0-9]{2})-(?P<day>[0-9]{2})"
    r"/C:(?P<docket>[0-9]{2}-[0-9]{4}):J:[^:\s]+:(?:aut|con|dis|condis)"
    r":T:(?P<kind>fnOp|npDp|rdCo|orCo):N:[0-9]+:S:[0-9]+"
)
ENVELOPE = re.compile(
    rb"Cas:(?P<docket>[0-9]{2}-[0-9]{4}):Typ:[a-z]+"
    rb":Dat:(?P<filed>[0-9]{2}/[0-9]{2}/[0-9]{4})"
    rb":Jud:[^\r\n]+?:Doc:NonprecedentialDisposition"
    rb":Now:[^\r\n]+?:Cap:[^\r\n]+\r?\n"
)


def publication_identity(url):
    parts = urlsplit(url)
    if (parts.scheme, parts.netloc, parts.path, parts.fragment) != (
        "https", "media.ca7.uscourts.gov", ENDPOINT, "",
    ):
        raise ValueError("Seventh Circuit link is outside its publication archive")
    params = parse_qs(parts.query, keep_blank_values=True, strict_parsing=True)
    if set(params) != {"Submit", "Path"} or params["Submit"] != ["Display"] or len(params["Path"]) != 1:
        raise ValueError("Seventh Circuit link has unexpected publication parameters")
    match = DOCUMENT.fullmatch(params["Path"][0])
    if not match:
        raise ValueError("Seventh Circuit link has an unknown decision type or identity")
    filed = date(int(match["year"]), int(match["month"]), int(match["day"]))
    return match["docket"], filed, match["kind"]


class Site(PublisherOriginalSite):
    archive_name = "Seventh Circuit nonprecedential"
    origin = ORIGIN
    catalogue = (
        f"{ORIGIN}{ENDPOINT}?Time=month&startDate=&endDate=&Author=any"
        "&AuthorName=&Case=any&CaseYear=&CaseNum=&Rubmit=RssRecent"
        "&RssJudgeName=Sykes&OpsOnly=no"
    )
    # Docket and author-role listings can point to identical originals.
    checkpoint_published_originals = False
    days_interval = 7

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        start, end = kwargs.get("backscrape_start"), kwargs.get("backscrape_end")
        if start is not None or end is not None:
            if not start or not end:
                raise ValueError("Seventh Circuit archive queries require both dates")
            self.make_backscrape_iterable(kwargs)
            if not self.back_scrape_iterable:
                raise ValueError("Seventh Circuit archive dates are out of order")

    def _process_html(self):
        feed = feedparser.parse(self.request["response"].content)
        if feed.bozo or not feed.entries:
            raise ValueError("Seventh Circuit all-decisions feed is missing or malformed")
        urls = set()
        for item in feed.entries:
            docket, filed, kind = publication_identity(item["link"])
            if kind != "npDp":
                continue
            if item["link"] in urls or not item.get("published_parsed"):
                raise ValueError("Seventh Circuit feed repeats a link or lacks a publication date")
            case = opinion_entry(item)
            # RSS dates describe the upload, which can follow the filing.
            if case["docket"] != docket or date(*item.published_parsed[:3]) < filed:
                raise ValueError("Seventh Circuit RSS metadata disagrees with the document link")
            urls.add(item["link"])
            self.cases.append({**case, "date": filed, "status": "Unpublished"})

    async def _download_backwards(self, dates):
        start, end = dates
        params = {
            "Time": "any", "startDate": start.isoformat(), "endDate": end.isoformat(),
            "Author": "any", "Case": "any", "OpsOnly": "no", "Submit": "Submit",
        }
        self.url = f"{ORIGIN}{ENDPOINT}?{urlencode(params)}"
        self.html = await self._download()
        self._parse_archive_rows(start, end)

    def _parse_archive_rows(self, start, end):
        tables = self.html.xpath("//table[@id='results']/tbody")
        if len(tables) != 1:
            raise ValueError("Seventh Circuit archive results table is missing")
        table, = tables
        rows = table.xpath("./tr")
        totals = table.getparent().xpath("./following-sibling::font[1]")
        count = re.fullmatch(r"\(\s*([0-9]*)\s+documents found\s*\)", totals[0].text_content().strip()) if totals else None
        if count is None or int(count[1] or 0) != len(rows):
            raise ValueError("Seventh Circuit archive result count does not match its rows")

        urls = set()
        for row in rows:
            cells = row.xpath("./td")
            if len(cells) != 6:
                raise ValueError("Seventh Circuit archive has an incomplete row")
            docket, name, _, stamp, label, judge = (" ".join(cell.text_content().split()) for cell in cells)
            links = cells[4].xpath("./a/@href")
            if len(links) != 1:
                raise ValueError("Seventh Circuit archive row has an ambiguous document link")
            url = urljoin(self.url, links[0])
            listed_docket, filed, kind = publication_identity(url)
            if docket != listed_docket or datetime.strptime(stamp, "%m/%d/%Y").date() != filed:
                raise ValueError("Seventh Circuit archive row disagrees with the document link")
            if not start <= filed <= end or url in urls:
                raise ValueError("Seventh Circuit archive returned a repeated or out-of-window row")
            urls.add(url)
            if kind != "npDp":
                continue
            if label != "Nonprecedential Disposition" or not name:
                raise ValueError("Seventh Circuit archive disposition metadata is incomplete")
            per_curiam = "curiam" in judge.lower()
            author = "" if per_curiam else judge
            self.cases.append({
                "url": url, "docket": docket, "date": filed, "name": name,
                "status": "Unpublished", "judge": author, "author": author,
                "per_curiam": per_curiam,
            })

    def archive_contains_url(self, url):
        try:
            return publication_identity(url)[2] == "npDp"
        except ValueError:
            return False

    @staticmethod
    def unwrap_publisher_original(download_url, content):
        docket, filed, kind = publication_identity(download_url)
        start = content.find(b"%PDF-", 0, 512)
        match = ENVELOPE.fullmatch(content[:start]) if start > 0 else None
        if (
            kind != "npDp" or match is None
            or match["docket"] != docket.encode("ascii")
            or match["filed"] != filed.strftime("%m/%d/%Y").encode("ascii")
        ):
            raise InvalidDocumentError("Seventh Circuit document envelope disagrees with its listing")
        return content[start:]
