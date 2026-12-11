import asyncio
from datetime import date
from hashlib import sha256
from urllib.robotparser import RobotFileParser

import httpx
import pytest
from lxml.html import fromstring

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.state.flacirct19ind import Site
from juriscraper.PublisherOriginalSite import PublisherOriginalSite

PDF_URL = "https://www.circuit19.org/wp-content/uploads/example.pdf"
PDF = b"%PDF- synthetic"
ORIGINAL = (
    "E-Filed 03/19/2026 11:13:19 AM\n"
    "IN THE CIRCUIT COURT OF THE NINETEENTH JUDICIAL CIRCUIT\n"
    "IN AND FOR INDIAN RIVER COUNTY, FLORIDA, APPELLATE DIVISION\n"
    "Case No.: 25-AP-0004\n"
    "Carver v. Appleton\nDecision filed March 19, 2026.\f"
)


def card(post, caption="Carver v. Appleton", url=PDF_URL):
    return f"""
      <div data-elementor-type="loop-item" class="post-{post} type-appellate-opinion">
      <div data-id="87767ad"><h6>{caption}</h6></div>
      <div data-id="3091dae"><h6>25-AP-4</h6></div>
      <div data-id="38561a8"><h6>2026</h6></div>
      <a href="{url}">PDF</a></div>
    """


def site_for_test():
    site = Site()
    site.html = fromstring(f"""
      <html><head><script id="wpgb-js-extra">
       var wpgb_settings = {{"restUrl":"{site.rest_url.replace("refresh", "action")}",
        "endpoint":"rest_api","permalink":"{site.catalogue}","mainQuery":[],"lang":"","restNonce":""}};
      </script></head><body>
      <div data-grid="example" data-facet="18"></div>
      <div data-widget_type="loop-grid.post"
          data-options='{{"isMainQuery":false,"isTemplate":"Elementor","postId":534,"id":"example"}}'>
        {card(1)}
      </div></body></html>
    """)
    return site


@pytest.mark.parametrize("scenario", ["complete", "repeat", "changed_total", "changed_head"])
def test_complete_catalogue_reconciles_browser_pages(monkeypatch, scenario):
    site = site_for_test()
    first = site.page_rows(site.html)
    second = site.page_rows(fromstring(card(2)))
    requests = []

    async def fetch(params, page):
        assert params["id"] == "example" and params["facets"] == [18]
        requests.append(page)
        if page == 1:
            return 2, second if scenario == "changed_head" and len(requests) > 1 else first
        return 3 if scenario == "changed_total" else 2, first if scenario == "repeat" else second

    monkeypatch.setattr(site, "fetch_page", fetch)
    if scenario == "complete":
        assert asyncio.run(site.collect_catalogue()) == first + second
        assert requests == [1, 2, 1]
    else:
        with pytest.raises(ValueError, match="Publisher"):
            asyncio.run(site.collect_catalogue())


def test_robots_denial_precedes_network_request():
    site = site_for_test()
    site.rules = RobotFileParser()
    site.rules.parse(["User-agent: *", "Disallow: /wp-json/"])
    with pytest.raises(ValueError, match="excludes"):
        asyncio.run(site.fetch_page(site.pagination_request(), 1))


@pytest.mark.parametrize("status,headers", [(403, {}), (200, {"cf-mitigated": "challenge"}), (429, {})])
def test_access_challenges_fail_closed(status, headers):
    site = site_for_test()
    site.rules = RobotFileParser()
    site.rules.parse(["User-agent: *", "Allow: /"])

    async def run():
        transport = httpx.MockTransport(lambda request: httpx.Response(status, headers=headers))
        async with httpx.AsyncClient(transport=transport) as client:
            site.request["session"] = client
            with pytest.raises(ValueError, match="declined"):
                await site.fetch_page(site.pagination_request(), 1)

    asyncio.run(run())


@pytest.mark.parametrize("original", [
    ORIGINAL.replace("Indian River", "Martin").replace("INDIAN RIVER", "OUTSIDE"),
    ORIGINAL.replace("25-AP-0004", "25-AP-0045"),
    ORIGINAL.replace("March 19", "March 18"),
    ORIGINAL.replace("Carver v. Appleton", "Jones v. Smith"),
    ORIGINAL.replace("Decision filed", "Superseded opinion. Decision filed"),
    ORIGINAL + "Name of minor child.",
])
def test_new_original_requires_matching_public_identity(original):
    site = site_for_test()
    with pytest.raises(InvalidDocumentError):
        site.qualify_new_publication(original, site.page_rows(site.html))


def test_new_original_keeps_county_specific_identity_and_exact_bytes(monkeypatch):
    site = site_for_test()
    rows = site.page_rows(site.html)

    async def collect():
        return rows

    async def download(*args, **kwargs):
        return PDF

    async def extract(original):
        assert original == PDF
        return ORIGINAL

    monkeypatch.setattr(site, "collect_catalogue", collect)
    monkeypatch.setattr(site, "reviewed_archive", lambda: {
        "originals": {}, "aliases": {}, "holds": {}, "mislinked_posts": {},
    })
    monkeypatch.setattr(site, "extract_publisher_text", extract)
    monkeypatch.setattr(PublisherOriginalSite, "download_content", download)

    async def run():
        await site._process_html()
        case, = site.cases
        filed = date(2026, 3, 19)
        assert case == {
            "name": "Carver v. Appleton", "url": PDF_URL, "docket": "25-AP-04", "date": filed,
        }
        assert site.verified[PDF_URL] == (sha256(PDF).hexdigest(), "25-AP-04", filed)
        item = {"download_urls": PDF_URL, "docket_numbers": "25-AP-04", "case_dates": filed}
        await site.qualify_publisher_original(item, await site.download_content(PDF_URL))
        with pytest.raises(InvalidDocumentError, match="no longer matches"):
            await site.qualify_publisher_original(item, PDF + b"changed")
        assert site.qualify_new_publication(
            ORIGINAL.replace("INDIAN RIVER", "MARTIN"), rows,
        )[0] == "mar"

    asyncio.run(run())


def test_four_venues_are_in_native_nightly_import_registry():
    from juriscraper.lib.importer import build_module_list

    modules = build_module_list("juriscraper.opinions.united_states")
    prefix = "juriscraper.opinions.united_states.state.flacirct19"
    assert sorted(name for name in modules if name.startswith(prefix)) == [
        prefix + suffix for suffix in ("ind", "mar", "oke", "stl")
    ]


@pytest.mark.parametrize("corrected", [False, True])
def test_incorrect_link_hold_follows_the_bad_url_and_clears_on_replacement(monkeypatch, corrected):
    from juriscraper.opinions.united_states.state.flacirct19stl import Site as SaintLucie

    site = SaintLucie()
    replacement = "https://www.circuit19.org/wp-content/uploads/corrected.pdf"
    rows = site.page_rows(fromstring(card(1, url=replacement if corrected else PDF_URL)))

    async def collect():
        return rows

    async def reject_unexpected_download(*args):
        pytest.fail("The reviewed catalogue identity does not require discovery")

    monkeypatch.setattr(site, "collect_catalogue", collect)
    monkeypatch.setattr(site, "download_content", reject_unexpected_download)
    receipt = {
        "county": "stl", "post_ids": [1], "caption": "Carver v. Appleton",
        "docket": "25-AP-04", "date": "2026-03-19", "sha256": sha256(PDF).hexdigest(),
    }
    monkeypatch.setattr(site, "reviewed_archive", lambda: {
        "originals": {rows[0].url: receipt}, "aliases": {}, "holds": {},
        "mislinked_posts": {"1": PDF_URL},
    })
    asyncio.run(site._process_html())
    assert site.publisher_original_hold_count == (0 if corrected else 1)
