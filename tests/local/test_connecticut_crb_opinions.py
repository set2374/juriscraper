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
