import asyncio
import json
from datetime import date
from urllib.robotparser import RobotFileParser

import httpx
import pytest
from lxml.html import fromstring

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.importer import build_module_list
from juriscraper.opinions.united_states.state.flacirct17bro import (
    COLUMNS, FOLDER_ENDPOINT, ORIGIN, Site, docket_numbers,
)

PDF = f"{ORIGIN}/wp-content/uploads/2026/03/test.pdf"
FILED = date(2026, 3, 30)
ITEM = {"case_dates": FILED, "docket_numbers": "CACE25-015127"}
ORIGINAL = """Filing # 12345 E-Filed 03/30/2026 01:22:00 PM
IN THE CIRCUIT COURT OF THE SEVENTEENTH JUDICIAL CIRCUIT
IN AND FOR BROWARD COUNTY, FLORIDA APPELLATE DIVISION
PUBLIC PETITIONER      Case No.: CACE25015127
v.
COUNTY CODE ENFORCEMENT BOARD
The petition is denied.
"""


def table(*, url=PDF, server_side=False, docket="CACE25-0015127"):
    config = json.dumps({"serverSide": server_side})
    headers = "".join(f"<th>{heading}</th>" for heading in COLUMNS)
    return {
        "html": f"""<table data-config='{config}'>
         <thead><tr>{headers}</tr></thead>
         <tbody><tr><td>{docket}</td><td>Test Petitioner v. County</td>
         <td>Year 2026</td><td>Administrative Appeal</td><td>March 30, 2026</td>
         <td><a href="{url}">Download</a></td><td></td></tr></tbody>
         </table>"""
    }


def test_catalogue_normalizes_filing_serial_but_keeps_archive_status_unknown():
    site = Site()
    assert site.status == "Unknown"
    assert list(site.folder_rows(table(), 2026)) == [{
        "name": "Test Petitioner v. County", "docket": "CACE25-015127",
        "date": FILED, "url": PDF,
    }]
    assert docket_numbers("CACE21-015508 consolidated with CACE21-015516") == "CACE21-015508, CACE21-015516"
    assert docket_numbers("23-007AC10A") == "23-7AC10A"


def test_incomplete_table_and_outside_file_are_not_accepted():
    site = Site()
    with pytest.raises(ValueError, match="full opinion table"):
        list(site.folder_rows(table(server_side=True), 2026))
    assert list(site.folder_rows(table(url="https://example.org/test.pdf"), 2026)) == []
    assert site.publisher_original_hold_count == 1
    assert list(site.folder_rows(table(docket="unbound"), 2026)) == []
    assert site.publisher_original_hold_count == 2


@pytest.mark.parametrize(("original", "valid"), [
    (ORIGINAL, True),
    (ORIGINAL.replace("CACE25015127", "CACE25015128"), False),
    (ORIGINAL.replace("03/30/2026", "03/31/2026"), False),
    (ORIGINAL.replace("BROWARD COUNTY", "LEON COUNTY"), False),
    (ORIGINAL + "\fDriver license A000-111-11-111-1", False),
])
def test_binding_rejects_different_court_docket_date_and_private_identity(original, valid):
    if valid:
        Site.verify_original(ITEM, original)
    else:
        with pytest.raises(InvalidDocumentError):
            Site.verify_original(ITEM, original)


@pytest.mark.parametrize(("printed", "canonical"), [
    ("CACE 24-008647", "CACE24-008647"),
    ("23000007AC10A", "23-7AC10A"),
    ("22-4AC 10A", "22-4AC10A"),
])
def test_verified_alternate_docket_and_numeric_court_headings(printed, canonical):
    text = ORIGINAL.replace("CACE25015127", printed).replace("SEVENTEENTH", "17TH")
    Site.verify_original({**ITEM, "docket_numbers": canonical}, text)


def test_folder_robots_policy_is_checked_before_sending_action():
    site = Site()
    params = json.dumps({"ajax_url": FOLDER_ENDPOINT, "ajax_action": "dlp_fetch_table", "ajax_nonce": "public"})
    site.html = fromstring(f'<html><script id="dlp-folders-js-before">var dlp_folders_params = {params};</script></html>')
    site.rules = RobotFileParser()
    site.rules.parse(["User-agent: *", "Disallow: /wp-admin/"])
    with pytest.raises(ValueError, match="does not allow"):
        asyncio.run(site._process_html())


def test_public_folder_transport_stops_after_a_refusal(monkeypatch):
    calls = []
    site = Site()
    params = json.dumps({"ajax_url": FOLDER_ENDPOINT, "ajax_action": "dlp_fetch_table", "ajax_nonce": "public"})
    site.html = fromstring(f"""
        <html><script id="dlp-folders-js-before">var dlp_folders_params = {params}
        </script>
        <ul data-shortcode-atts='{{"doc_category":"y21","layout":"table"}}'>
          <li data-category-id="21"><span><span class="dlp-category-name">Year 2021</span></span></li>
        </ul></html>""")
    site.rules = RobotFileParser()
    site.rules.parse(["User-agent: *", "Disallow: /private"])
    def reject(request):
        calls.append(request)
        return httpx.Response(403)
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(reject)) as client:
            monkeypatch.setitem(site.request, "session", client)
            await site._process_html()
    with pytest.raises(ValueError, match="publisher declined"):
        asyncio.run(run())
    request, = calls
    assert request.method == "POST" and str(request.url) == FOLDER_ENDPOINT
    assert b"action=dlp_fetch_table" in request.content



def test_native_nightly_module_registry_includes_the_source_once():
    sources = build_module_list("juriscraper.opinions.united_states")
    assert sources.count(Site.__module__) == 1
