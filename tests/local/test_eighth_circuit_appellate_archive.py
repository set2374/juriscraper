import asyncio
from datetime import date
from hashlib import sha256

import pytest
from lxml.html import fromstring

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state import flacirct8ala, flacirct8gil, flacirct8lev
from juriscraper.PublisherOriginalSite import PublisherOriginalSite

URL = "https://circuit8.org/wp-content/uploads/opinion.pdf"
PDF = b"%PDF-archive opinion"
ISSUED = date(2025, 10, 17)
DOCKET = "01-2023-AP-000007"
ORIGINAL = (
    "Filing # 1234 E-Filed 10/17/2025 10:01:01 AM\n"
    "IN THE EIGHTH JUDICIAL CIRCUIT COURT\nIN AND FOR ALACHUA COUNTY, FLORIDA\n"
    "APPELLATE DIVISION\nCase No.: 01-2023-AP-0007\n"
    "The appeal is affirmed.\f"
)


def catalogue(url=URL, docket=DOCKET, county="Alachua"):
    return fromstring(f"""
       <table><caption>October 2025</caption>
       <thead><tr><th>Case Style</th><th>Case Number</th><th>County</th></tr></thead>
       <tbody><tr><td><a href="{url}">Petitioner v. County</a></td>
       <td>{docket}</td><td>{county}</td></tr></tbody></table>
    """)


def test_new_release_reaches_native_writer_after_original_verification(monkeypatch):
    site = flacirct8ala.Site()
    site.html = catalogue()
    monkeypatch.setattr(site, "read_reviewed_originals", dict)

    async def download(*_args):
        return PDF

    async def extract(original):
        assert original == PDF
        return ORIGINAL

    monkeypatch.setattr(PublisherOriginalSite, "download_content", download)
    monkeypatch.setattr(site, "extract_publisher_text", extract)

    async def run():
        await site._process_html()
        case, = site.cases
        assert case == {
            "date": ISSUED, "date_filed_is_approximate": False, "docket": DOCKET,
            "name": "Petitioner v. County", "url": URL,
        }
        downloaded = await site.download_content(URL)
        item = {"download_urls": URL, "case_dates": ISSUED, "docket_numbers": DOCKET}
        assert downloaded == PDF
        await site.qualify_publisher_original(item, downloaded)
        with pytest.raises(InvalidDocumentError, match="verified identity"):
            await site.qualify_publisher_original(item, b"%PDF-another edition")

    asyncio.run(run())


@pytest.mark.parametrize("text", [
    ORIGINAL.replace("ALACHUA", "LEVY"),
    ORIGINAL.replace("AP-0007", "AP-0008"),
    ORIGINAL.replace("10/17/2025", "10/37/2025"),
    ORIGINAL.replace("E-Filed", "Draft"),
    ORIGINAL + "Florida driver license A000-111-11-111-1",
])
def test_new_pdf_requires_matching_court_case_date_and_public_text(text):
    with pytest.raises(InvalidDocumentError):
        flacirct8ala.Site().verify_new_original(text, DOCKET, "2025-10")


def test_reviewed_county_docket_date_survive_unchanged_catalogue_typo(monkeypatch):
    levy_docket = "38-2018-AP-000002"
    records = {
        URL: {
            "listed_county": "Gilchrist", "listed_docket": levy_docket, "listed_month": "2025-10",
            "county": "Levy", "docket": levy_docket, "date": "2025-10-17",
            "date_basis": "signed_order", "sha256": sha256(PDF).hexdigest(),
        }
    }
    levy, gilchrist = flacirct8lev.Site(), flacirct8gil.Site()
    for site in (levy, gilchrist):
        site.html = catalogue(docket=levy_docket, county="Gilchrist")
        monkeypatch.setattr(site, "read_reviewed_originals", lambda: records)
        asyncio.run(site._process_html())
        assert site.publisher_original_hold_count == 0
    assert not gilchrist.cases
    case, = levy.cases
    assert case["docket"] == levy_docket and case["date"] == ISSUED
    assert case["date_filed_is_approximate"]
    levy.html = catalogue("https://circuit8.org/wp-content/uploads/later.pdf", county="Union")
    asyncio.run(levy._process_html())
    assert levy.publisher_original_hold_count == 1

    async def changed(*_args):
        return b"%PDF-reissued"

    monkeypatch.setattr(PublisherOriginalSite, "download_content", changed)
    with pytest.raises(InvalidDocumentError, match="reviewed original has changed"):
        asyncio.run(levy.download_content(URL))


def test_malformed_archive_never_emits_a_partial_site():
    site = flacirct8ala.Site()
    site.html = catalogue("https://example.org/opinion.pdf")
    with pytest.raises(InvalidDocumentError, match="invalid publication row"):
        list(site.catalogue_rows())
