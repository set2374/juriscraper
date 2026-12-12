import asyncio
from datetime import date
from pathlib import Path

import pytest
from lxml import html

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.importer import build_module_list
from juriscraper.opinions.united_states.state import connworkcompcom


EXAMPLE = Path("tests/examples/opinions/united_states/connworkcompcom_example.html")


def parsed_site():
    site = connworkcompcom.Site()
    site.html = html.fromstring(EXAMPLE.read_bytes())
    site._process_html()
    case = site.cases[0]
    return site, {
        "download_urls": case["url"], "case_names": case["name"],
        "docket_numbers": case["docket"], "case_dates": case["date"],
    }


def article(*, docket="6999 CRB-4-25-9", filed="SEPTEMBER 25, 2026", heading="ALPHA v. EXAMPLE COMPANY", unsafe=""):
    paragraphs = "".join(
        f"<p>Paragraph {i} of the example opinion explains the Board's review of the procedural record. "
        "This example paragraph is long enough to exercise the complete-body check.</p>"
        for i in range(15)
    )
    return f"""
    <html><h1>{heading}</h1><div class="article-body">
    <p>CASE NO. {docket} : COMPENSATION REVIEW BOARD</p>
    <p>WORKERS’ COMPENSATION COMMISSION<br>v. : {filed}</p>
    <p>APPEARANCES: Counsel named in the order.</p>
    <h3>OPINION</h3><p>Petition for Review of the decision.</p>
    {paragraphs}<div><p>[1] Exact visible footnote text.</p></div>{unsafe}</div></html>
    """.encode()


def test_connworkcompcom_native_inventory_and_original_text():
    site, item = parsed_site()
    assert build_module_list("juriscraper.opinions.united_states").count(connworkcompcom.__name__) == 1
    assert site.archive_contains_url(item["download_urls"])
    assert not site.archive_contains_url(item["download_urls"] + "?version=5")
    text = site.article_text(item["download_urls"], article()).decode()
    assert text.startswith("ALPHA v. EXAMPLE COMPANY\n\nCASE NO.")
    assert text.endswith("[1] Exact visible footnote text.\n")
    assert site.identify_publisher_document(item, text) == ("6999 CRB-4-25-9", date(2026, 9, 25))
    assert site.publisher_checkpoint_matches(item["download_urls"], item["docket_numbers"], item["case_dates"])


@pytest.mark.parametrize(
    "changes",
    [
        {"docket": "6998 CRB-4-25-9"},
        {"filed": "SEPTEMBER 24, 2026"},
        {"heading": "BETA v. EXAMPLE COMPANY"},
        {"unsafe": "<script>Unverified text</script>"},
    ],
)
def test_connworkcompcom_holds_conflicting_articles(changes):
    site, item = parsed_site()
    with pytest.raises(InvalidDocumentError):
        text = site.article_text(item["download_urls"], article(**changes)).decode()
        site.identify_publisher_document(item, text)


def test_caption_preserves_printed_name_and_matches_native_row(tmp_path):
    source = "ALPHA’S v. EXAMPLE COMPANY"
    formatted = "ALPHA'S v. EXAMPLE COMPANY"
    register = tmp_path / "register.html"
    register.write_text(EXAMPLE.read_text().replace("ALPHA v.", "ALPHA&#8217;S v."))
    site = connworkcompcom.Site()
    site.mock_url = str(register)
    site.enable_test_mode()
    asyncio.run(site.parse())
    item, = list(site)
    assert item["case_names"] == formatted
    url = item["download_urls"]
    text = site.article_text(url, article(heading=source)).decode()
    assert text.startswith(source + "\n\n")
    assert site.identify_publisher_document(item, text) == ("6999 CRB-4-25-9", date(2026, 9, 25))
    with pytest.raises(InvalidDocumentError):
        site.article_text(url, article(heading=formatted))
    with pytest.raises(InvalidDocumentError):
        site.identify_publisher_document(item, text.replace(source, formatted))
    with pytest.raises(InvalidDocumentError):
        site.identify_publisher_document(dict(item, case_names="BETA v. EXAMPLE COMPANY"), text)
    with pytest.raises(InvalidDocumentError):
        site.identify_publisher_document(dict(item, download_urls=url + "-other"), text)


def test_connworkcompcom_register_preserves_caption_when_publisher_leaves_an_empty_anchor():
    site = connworkcompcom.Site()
    site.html = html.fromstring(f"""
        <div class="article-body"><h5>2026 Opinions</h5>
        <p>Setember 25, 2026
          <a href="{site.origin}/wcc/knowledge-base/articles/crb-opinions/2025/other"></a>
          <a href="{site.origin}/wcc/knowledge-base/articles/crb-opinions/2026/6999-example">ALPHA v. EXAMPLE COMPANY</a>
          CASE NO. 6999 CRB 4 25 9
        </p><p>Date <a href="{site.catalogue}">LINK</a> CASE NO. CRB : CLAIM NO.</p></div>
    """)
    site._process_html()
    case, = site.cases
    assert site.publisher_original_hold_count == 0
    assert case["docket"] == "6999 CRB-4-25-9"
    assert case["date"] == date(2026, 9, 25)
    item = {"download_urls": case["url"], "case_names": case["name"],
            "case_dates": case["date"], "docket_numbers": case["docket"]}
    text = site.article_text(case["url"], article()).decode()
    assert site.identify_publisher_document(item, text) == (case["docket"], case["date"])
    with pytest.raises(InvalidDocumentError):
        site.identify_publisher_document(item, text.replace("SEPTEMBER 25", "SEPTEMBER 24"))


HEARING = (
    "This<br>appeal from the June 1, 2026 decision of the Administrative Law Judge "
    "was heard July 8, 2026 before a Compensation Review Board<br>panel consisting of "
    "two administrative law judges.<br>OPINION<br>The panel affirms."
)
ORDER = (
    "REMAND ORDER<br>Pursuant to the Supreme<br>Court decision in Alpha, the "
    "prior order is reversed. This matter is remanded to an Administrative<br>Law Judge."
)


@pytest.mark.parametrize(
    "marker, suffix, accepted",
    [
        ("Petition<br>for<br>Review", "", True),
        ("These Petitions for Review", "", True),
        ("PETITIONS<br>FOR REVIEW", "", True),
        (HEARING, "", True),
        (ORDER, "-remand-order", True),
        ("Petitions for reviewers", "", False),
        ("Counterpetition for Review", "", False),
        ("Petitions remain pending for review", "", False),
        (HEARING.replace("was heard", "was continued"), "", False),
        (HEARING.replace("OPINION", "NOTICE"), "", False),
        (ORDER, "", False),
        (ORDER.replace("is remanded", "may be remanded"), "-remand-order", False),
        (ORDER.replace("REMAND ORDER", "PROPOSED REMAND ORDER"), "-remand-order", False),
    ],
)
def test_board_proceeding_formats(marker, suffix, accepted):
    site, item = parsed_site()
    original = item["download_urls"]
    url = original + suffix
    if suffix:
        site.listed[url] = dict(site.listed.pop(original), url=url)
        item["download_urls"] = url
    raw = article().replace(b"Petition for Review of the decision.", marker.encode())
    text = site.article_text(url, raw).decode()
    if not accepted:
        with pytest.raises(InvalidDocumentError):
            site.identify_publisher_document(item, text)
        return
    assert site.identify_publisher_document(item, text) == ("6999 CRB-4-25-9", date(2026, 9, 25))
    for old, new in [("6999 CRB", "6998 CRB"), ("SEPTEMBER 25", "SEPTEMBER 26")]:
        with pytest.raises(InvalidDocumentError):
            site.identify_publisher_document(item, text.replace(old, new))
    site.listed[url]["date"] = date(2026, 9, 24)
    with pytest.raises(InvalidDocumentError):
        site.identify_publisher_document(item, text)
