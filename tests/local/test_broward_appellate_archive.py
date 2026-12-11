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


@pytest.mark.parametrize("stamp", ["0 3/30/2026", "03/3 0/2026", "03 / 30 / 2026"])
def test_e_file_stamp_binding_accepts_ocr_split_digits(stamp):
    text = ORIGINAL.replace("03/30/2026", stamp).replace("JUDICIAL CIRCUIT", "JUDICIAL CIRCU-IT")
    Site.verify_original(ITEM, text)


def test_bad_e_file_stamp_does_not_abort_other_opinions():
    with pytest.raises(InvalidDocumentError, match="invalid e-file stamp"):
        Site.verify_original(ITEM, ORIGINAL.replace("03/30/2026", "13/40/2026"))


def reviewed_correction(*, withdrawn=False):
    return {
        "docket": "CACE25-015127",
        "catalogue_date": "2026-03-30",
        "filed_date": "2026-03-27",
        "pdf_sha256": "1" * 64,
        "withdrawn": withdrawn,
    }


def test_reviewed_filing_date_requires_matching_locator_and_docket():
    site = Site()
    site.reviewed_corrections = {PDF: reviewed_correction()}
    submitted, = site.folder_rows(table(), 2026)
    assert submitted["date"] == date(2026, 3, 27)
    other_pdf = f"{ORIGIN}/wp-content/uploads/2026/03/another.pdf"
    other, = site.folder_rows(table(url=other_pdf), 2026)
    assert other["date"] == FILED
    assert not list(site.folder_rows(table(docket="CACE25-015128"), 2026))
    assert site.publisher_original_hold_count == 1


def test_withdrawn_original_enters_verification_when_catalogue_updates_the_date():
    site = Site()
    site.reviewed_corrections = {PDF: reviewed_correction(withdrawn=True)}
    corrected = table()
    corrected["html"] = corrected["html"].replace("March 30", "March 27")
    assert not list(site.folder_rows(corrected, 2026))
    assert site.withdrawal_candidates == {PDF}
    assert not site.verified_withdrawals
    assert not list(site.folder_rows(table(docket="CACE25-015128"), 2026))
    assert site.publisher_original_hold_count == 1


def test_reviewed_date_does_not_admit_changed_publisher_bytes(monkeypatch):
    from juriscraper.PublisherOriginalSite import PublisherOriginalSite

    async def changed(*_args):
        return b"%PDF-another-edition"

    site = Site()
    site.reviewed_corrections = {PDF: reviewed_correction()}
    monkeypatch.setattr(PublisherOriginalSite, "download_content", changed)
    with pytest.raises(InvalidDocumentError, match="reviewed original has changed"):
        asyncio.run(site.download_content(PDF))


@pytest.mark.parametrize("asset", ["verified", "missing", "changed", "writable", "symlink"])
def test_only_verified_redacted_bytes_reach_intake(monkeypatch, tmp_path, asset):
    from hashlib import sha256

    from juriscraper.opinions.united_states.state import flacirct17bro
    from juriscraper.PublisherOriginalSite import PublisherOriginalSite

    original = b"%PDF-original"
    copy = b"%PDF-reviewed-copy"
    digest = sha256(copy).hexdigest()
    directory = tmp_path / "flacirct17bro_redacted"
    directory.mkdir()
    path = directory / f"{digest}.pdf"
    if asset == "symlink":
        target = tmp_path / "copy.pdf"
        target.write_bytes(copy)
        path.symlink_to(target)
    elif asset != "missing":
        path.write_bytes(copy if asset != "changed" else b"%PDF-other")
        path.chmod(0o664 if asset == "writable" else 0o644)

    async def publisher_response(*_args):
        return original

    site = Site()
    site.reviewed_corrections = {PDF: {
        **reviewed_correction(),
        "pdf_sha256": sha256(original).hexdigest(),
        "redacted_sha256": digest,
    }}
    monkeypatch.setattr(flacirct17bro, "__file__", str(tmp_path / "scraper.py"))
    monkeypatch.setattr(PublisherOriginalSite, "download_content", publisher_response)
    real_fstat = flacirct17bro.os.fstat

    def root_owned(fd):
        from types import SimpleNamespace

        details = real_fstat(fd)
        return SimpleNamespace(st_uid=0, st_mode=details.st_mode)

    with monkeypatch.context() as patch:
        patch.setattr(flacirct17bro.os, "fstat", root_owned)
        if asset == "verified":
            assert asyncio.run(site.download_content(PDF)) == copy
        else:
            with pytest.raises(InvalidDocumentError, match="reviewed redaction"):
                asyncio.run(site.download_content(PDF))
    # The same publisher bytes are still supported for a non-redaction correction.
    del site.reviewed_corrections[PDF]["redacted_sha256"]
    assert asyncio.run(site.download_content(PDF)) == original


@pytest.mark.parametrize(("digest", "withdrawn"), [
    ("../source.pdf", False),
    ("1" * 64, False),
    ("2" * 64, True),
    ("", False),
])
def test_redaction_descriptor_rejects_unsafe_digest_or_withdrawal(monkeypatch, digest, withdrawn):
    from juriscraper.opinions.united_states.state import flacirct17bro

    correction = {**reviewed_correction(withdrawn=withdrawn), "redacted_sha256": digest}
    monkeypatch.setattr(flacirct17bro, "read_catalogue_correction_packet", lambda _: {PDF: correction})
    with pytest.raises(InvalidDocumentError, match="corrections could not be verified"):
        Site().read_reviewed_corrections()


@pytest.mark.parametrize("changed", [False, True])
def test_only_hash_verified_withdrawals_are_reconciled(monkeypatch, changed):
    from hashlib import sha256

    from juriscraper.PublisherOriginalSite import PublisherOriginalSite

    withdrawn = b"%PDF-withdrawn-edition"

    async def publisher_response(*_args):
        return b"%PDF-new-edition" if changed else withdrawn

    site = Site()
    site.reviewed_corrections = {PDF: {
        **reviewed_correction(withdrawn=True),
        "pdf_sha256": sha256(withdrawn).hexdigest(),
    }}
    monkeypatch.setattr(PublisherOriginalSite, "download_content", publisher_response)
    assert not list(site.folder_rows(table(), 2026))
    asyncio.run(site.verify_withdrawals())
    assert site.verified_withdrawals == (set() if changed else {PDF})
    assert site.publisher_original_hold_count == int(changed)
