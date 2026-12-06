# CourtID: ca7
# Court Short Name: 7th Cir.

import re
from datetime import date
from urllib.parse import parse_qs, urlsplit

import feedparser

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.federal_appellate.ca7 import opinion_entry
from juriscraper.PublisherOriginalSite import PublisherOriginalSite

ORIGIN = "https://media.ca7.uscourts.gov"
ENDPOINT = "/cgi-bin/OpinionsWeb/processWebInputExternal.pl"
DOCUMENT = re.compile(
    r"Y(?P<year>[0-9]{4})/D(?P<month>[0-9]{2})-(?P<day>[0-9]{2})"
    r"/C:(?P<docket>[0-9]{2}-[0-9]{4}):J:[^:\s]+:(?:aut|con|dis)"
    r":T:(?P<kind>fnOp|npDp):N:[0-9]+:S:[0-9]+"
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

    def _process_html(self):
        feed = feedparser.parse(self.request["response"].content)
        if feed.bozo or not feed.entries:
            raise ValueError("Seventh Circuit all-decisions feed is missing or malformed")
        urls = set()
        for item in feed.entries:
            docket, filed, kind = publication_identity(item["link"])
            if kind == "fnOp":
                continue
            if item["link"] in urls or not item.get("published_parsed"):
                raise ValueError("Seventh Circuit feed repeats a link or lacks a publication date")
            case = opinion_entry(item)
            # RSS dates describe the upload, which can follow the filing.
            if case["docket"] != docket or date(*item.published_parsed[:3]) < filed:
                raise ValueError("Seventh Circuit RSS metadata disagrees with the document link")
            urls.add(item["link"])
            self.cases.append({**case, "date": filed, "status": "Unpublished"})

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
