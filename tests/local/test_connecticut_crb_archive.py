import asyncio
from datetime import date

import pytest
from lxml import html

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states import state
from juriscraper.opinions.united_states.state.connworkcompcom_archive import (
    ADDITIONAL_ANNUAL_REGISTERS,
    RECENT_REGISTER,
    YEARS,
    Site,
)


REGISTER = "https://portal.ct.gov/wcc/crb-opinions-and-annotations/crb-opinions"
PDF = "https://portal.ct.gov/wcc/-/media/wcc/crb-opinions/2013/example.pdf"
ORIGINAL = f"{PDF}?rev={'a' * 32}&hash={'B' * 32}"
FILED = date(2013, 8, 8)


def row(claimant, docket, *, respondent="Example Corporation", url=ORIGINAL, filed="August 8, 2013"):
    return f'<p><a href="{url}">{claimant} v. {respondent}</a>, {docket}, {filed}</p>'


def test_annual_registers_require_every_official_year():
    link = '<a href="{}/{}-crb-opinions/opinions-by-case-name?archived=true">Opinions</a>'
    links = [link.format(REGISTER, year) for year in range(2013, 2020)]
    site = Site()
    assert set(site.annual_registers(html.fromstring("".join(links)))) == set(range(2013, 2020))
    with pytest.raises(InvalidDocumentError):
        site.annual_registers(html.fromstring("".join(links[:-1])))


def test_consolidated_pdf_preserves_distinct_dockets_and_confirms_the_cover():
    site = Site()
    page = html.fromstring(row("Salazar", "5751 CRB-2-12-5") + row("Ng", "5752 CRB 2-12-5"))
    candidates, = site.annual_rows(2013, REGISTER, page).values()
    case, claimants = site.consolidate(candidates)
    assert case == {
        "name": "Salazar and Ng v. Example Corporation", "date": FILED,
        "docket": "5751 CRB-2-12-5, 5752 CRB-2-12-5", "url": ORIGINAL, "status": "Unknown",
    }
    site.claimants = {ORIGINAL: claimants}
    site.listed = {ORIGINAL: case}
    item = {"download_urls": ORIGINAL, "docket_numbers": case["docket"], "case_dates": FILED}
    cover = "Case no. 5751 CRB-2-12-5, 5752 CRB-2-12-5. Compensation Review Board. Workers' Compensation Commission. Jordan Salazar and Alex Ng. August 8, 2013.\nAPPEARANCES: Counsel"
    assert site.identify_publisher_document(item, cover) == (case["docket"], FILED)
    assert site.publisher_checkpoint_matches(ORIGINAL, case["docket"], FILED)
    for changed in (
        cover.replace("Ng.", "Park."), cover.replace("5752", "5753"),
        cover.replace("August 8", "August 9"), cover.replace("APPEARANCES:", "Counsel:"),
    ):
        with pytest.raises(InvalidDocumentError):
            site.identify_publisher_document(item, changed)


@pytest.mark.parametrize("heading", ["ORDER", "REMAND ORDER"])
def test_short_signed_orders_share_the_same_dated_numeric_docket_identity(heading):
    site = Site()
    page = html.fromstring(row("Salazar", "5751 CRB-02-12-05"))
    candidates, = site.annual_rows(2013, REGISTER, page).values()
    case, claimants = site.consolidate(candidates)
    site.claimants = {ORIGINAL: claimants}
    cover = (
        "Case no. 5751 CRB-2-12-5. Compensation Review Board. Workers' Compensation Commission."
        f" Salazar. August 8, 2013.\n {heading}\nLater citation with another date July 24, 2012."
    )
    item = {"download_urls": ORIGINAL, "docket_numbers": case["docket"], "case_dates": FILED}
    assert site.identify_publisher_document(item, cover) == ("5751 CRB-2-12-5", FILED)
    with pytest.raises(InvalidDocumentError):
        site.identify_publisher_document(item, cover.replace("CRB-2-12-5", "CRB-2-12-6"))


@pytest.mark.parametrize(
    "changes",
    [
        {"respondent": "Conflicting Corporation"},
        {"url": ORIGINAL.replace("a" * 32, "b" * 32)},
        {"url": ORIGINAL + "&rev=" + "b" * 32},
        {"filed": "August 8, 2014"},
    ],
)
def test_holds_an_original_when_any_of_its_rows_conflict(changes):
    site = Site()
    page = html.fromstring(row("Salazar", "5751 CRB-2-12-5") + row("Ng", "5752 CRB-2-12-5", **changes))
    candidates, = site.annual_rows(2013, REGISTER, page).values()
    with pytest.raises(InvalidDocumentError):
        site.consolidate(candidates)


@pytest.mark.parametrize(
    "url",
    [
        PDF, ORIGINAL + "#page=1", ORIGINAL.replace("https://", "http://"),
        ORIGINAL.replace("portal.ct.gov", "elsewhere.example"),
        ORIGINAL.replace("portal.ct.gov", "portal.ct.gov@elsewhere.example"),
    ],
)
def test_requires_exact_public_pdf_revision(url):
    assert not Site().archive_contains_url(url)



def test_reads_all_annual_registers_and_the_older_public_release_list(monkeypatch):
    site = Site()
    site.html = html.fromstring("".join(
        f'<a href="{REGISTER}/{year}-crb-opinions/opinions-by-case-name">Opinions</a>'
        for year in sorted(YEARS)
    ))
    pages = {}
    for year, source in (
        site.annual_registers(site.html)
        | {year: site.origin + path for year, path in ADDITIONAL_ANNUAL_REGISTERS.items()}
    ).items():
        pages[source] = row(
            f"Claimant {year}", "5751 CRB-2-12-5",
            url=ORIGINAL.replace("/2013/", f"/{year}/"),
            filed=f"August 8, {year}",
        )
    release_url = site.origin + RECENT_REGISTER
    release_pdf = ORIGINAL.replace("/crb-opinions/2013/", "/crb/opinions/2025/9-2025/")
    pages[release_url] = (
        f'<ul><li><a href="{release_pdf}">Jordan v. Example Corporation</a>'
        "Case No. 5752 CRB-2-12-5 : March 7, 2024</li></ul>"
    )
    checked = []

    async def fetch(url, media_type):
        assert media_type == "text/html"
        assert site.archive_contains_url(url)
        checked.append(url)
        return pages[url].encode()

    monkeypatch.setattr(site, "fetch_publisher_original", fetch)
    asyncio.run(site._process_html())
    assert checked == list(pages)
    assert len(site.cases) == 11
    assert site.listed[release_pdf]["date"] == date(2024, 3, 7)
    assert site.publisher_original_hold_count == 0
    assert not site.archive_contains_url(release_url + "?page=2")
    assert not site.archive_contains_url(release_pdf.replace("/crb/opinions/", "/other/opinions/"))


def test_annual_register_still_holds_a_pdf_from_another_year():
    site = Site()
    source = site.origin + ADDITIONAL_ANNUAL_REGISTERS[2021]
    wrong_year = row("Jordan", "5751 CRB-2-12-5", filed="August 8, 2021")
    candidates, = site.annual_rows(2021, source, html.fromstring(wrong_year)).values()
    with pytest.raises(InvalidDocumentError):
        site.consolidate(candidates)


def test_archive_is_enabled_for_native_discovery_and_reports_its_limited_scope():
    assert "connworkcompcom_archive" in state.__all__
    site = Site()
    assert site.court_id.rsplit(".", 1)[-1].split("_")[0] == "connworkcompcom"
    assert site.publication_scope == "selected_appellate_archive"
    assert site.checkpoint_published_originals
