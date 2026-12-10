import asyncio
from datetime import date

import pytest
from lxml import html

from juriscraper.opinions.united_states.federal_appellate import ca4


def listing(
    heading, file, *, status="Unpublished", date="November 13, 2026", designation=None
):
    designation = designation or f"{status} opinion after argument"
    return f"""
        <li class="sfnewsListItem sflistitem">
          <h3 class="sfnewsTitle">{heading}</h3>
          <div class="sfnewsContent">{designation}</div>
          <div class="sfnewsContent">
            <a href="https://www.ca4.uscourts.gov/opinions/{file}">Opinion</a>
          </div>
          <div class="sfnewsMetaInfo">{date}</div>
        </li>
    """


@pytest.fixture
def site():
    adapter = ca4.OfficialRecentSite()
    yield adapter
    asyncio.run(adapter.request["session"].aclose())


def test_keeps_short_dockets_and_amended_documents(site):
    rows = [
        '<li class="sfnewsListItem"><h3>'
        "No Published Opinions of the Court released on 11/13/2026</h3></li>",
        listing("246050.U First v. Second", "246050A.U.pdf"),
        listing("255.P Third v. Fourth", "255.P.pdf", status="Published"),
        listing("25-5.P Third v. Fourth", "255.P.pdf", status="Published"),
    ]
    site.html = html.fromstring(f"<ul>{''.join(rows)}</ul>")
    site._process_html()
    assert [case["docket"] for case in site.cases] == ["24-6050", "25-5"]
    assert [case["status"] for case in site.cases] == ["Unpublished", "Published"]
    assert site.cases[0]["url"].endswith("/246050A.U.pdf")


def test_reads_amended_publication_and_ordinary_rows_together(site):
    amended = listing(
        "241699.P First v. Second", "241699.p.pdf",
        date="December 9, 2026", designation="Amended published opinion",
    )
    unpublished_amendment = listing(
        "246050.U Fifth v. Sixth", "246050A.u.pdf",
        date="December 9, 2026", designation="Amended unpublished opinion",
    )
    ordinary = listing("261823.P Third v. Fourth", "261823.P.pdf", status="Published")
    site.html = html.fromstring(f"<ul>{amended}{ordinary}{unpublished_amendment}</ul>")
    site._process_html()
    assert [case["docket"] for case in site.cases] == ["24-1699", "26-1823", "24-6050"]
    assert site.cases[0]["url"].endswith("/241699.p.pdf")
    assert site._get_other_dates() == [
        "Amended release 2026-12-09", "", "Amended release 2026-12-09",
    ]


@pytest.mark.parametrize(
    "row",
    [
        listing("246050.U First v. Second", "246051.U.pdf"),
        listing("246050.U First v. Second", "246050.P.pdf"),
        listing("246050.U First v. Second", "246050.p.pdf", designation="Amended unpublished opinion"),
        listing("246050.U First v. Second", "246050.u.pdf", designation="Amended published opinion"),
        listing("246050.U First v. Second", "246050.u.pdf", designation="Corrected order"),
        listing(
            "246050.U First v. Second", "246050.U.pdf", status="Published"
        ),
        listing("246050A.U First v. Second", "246050B.U.pdf"),
        listing(
            "246050.U First v. Second", "246050.U.pdf?source=modified"
        ),
        listing("246050.U First v. Second", "246050.U.pdf").replace(
            "www.ca4.uscourts.gov", "mirror.invalid"
        ),
    ],
)
def test_rejects_conflicting_release_identity(site, row):
    site.html = html.fromstring(f"<ul>{row}</ul>")
    with pytest.raises(ValueError, match="Fourth Circuit release"):
        site._process_html()


def test_rejects_conflicting_duplicate_listings(site):
    first = listing("246050.U First v. Second", "246050.U.pdf")
    second = listing(
        "246050.U First v. Second", "246050.U.pdf", date="November 14, 2026"
    )
    site.html = html.fromstring(f"<ul>{first}{second}</ul>")
    with pytest.raises(ValueError, match="Conflicting Fourth Circuit listings"):
        site._process_html()


OFFICIAL = "The judgment is afﬁrmed.\fSo ordered.\f"
GOVINFO = (
    "USCA4 Appeal: 25-5 Doc: 51 Filed: 12/01/2026 Pg: 1 of 2\n"
    "The judgment is affirmed.\f"
    "  USCA4 Appeal: 25-5 Doc: 51 Filed: 12/01/2026 Pg: 2 of 2\n"
    "So ordered.\f"
)


def test_matches_complete_mirror_with_page_stamps():
    assert ca4.matches_govinfo_edition(
        OFFICIAL, GOVINFO, "25-005", date(2026, 12, 1)
    )


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("affirmed", "vacated"),
        ("Doc: 51 Filed: 12/01/2026 Pg: 2", "Doc: 52 Filed: 12/01/2026 Pg: 2"),
        ("Pg: 2 of 2", "Pg: 1 of 2"),
        ("Filed: 12/01/2026", "Filed: 12/02/2026"),
        ("25-5 Doc:", "25-6 Doc:"),
        ("So ordered.\f", "So ordered."),
    ],
)
def test_mirror_preserves_edition_and_metadata_conflicts(old, new):
    assert not ca4.matches_govinfo_edition(
        OFFICIAL, GOVINFO.replace(old, new), "25-005", date(2026, 12, 1)
    )


def test_matches_sibling_mirrors_with_independent_filing_stamps():
    sibling = GOVINFO.replace("25-5 Doc: 51", "25-6 Doc: 19")
    filed = date(2026, 12, 1)
    assert ca4.matches_govinfo_mirrors(GOVINFO, "25-00005", sibling, "25-6", filed)
    for different in (
        sibling.replace("So ordered.", "So reversed."),
        sibling.replace("Pg: 2 of 2", "Pg: 1 of 2"),
        sibling.replace("25-6 Doc:", "25-7 Doc:"),
    ):
        assert not ca4.matches_govinfo_mirrors(GOVINFO, "25-00005", different, "25-6", filed)
