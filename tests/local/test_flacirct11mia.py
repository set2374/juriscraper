import asyncio
import logging
from pathlib import Path

import httpx
import pytest

from juriscraper.lib.exceptions import UnexpectedContentTypeError
from juriscraper.opinions.united_states.state.flacirct11mia import Site

FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "examples/opinions/united_states/flacirct11mia_example.json"
)


def test_native_parse_uses_publisher_date_docket_and_pdf():
    site = Site()
    site.mock_url = str(FIXTURE)
    site.enable_test_mode()
    asyncio.run(site.parse())

    assert site.court_id.endswith(".flacirct11mia")
    assert [row["case_dates"].isoformat() for row in site] == [
        "2026-10-14",
        "2026-01-09",
    ]
    assert site[0]["docket_numbers"] == "2026-10-AP-01"
    assert site[0]["download_urls"] == (
        "https://api.jud11.flcourts.org/api/appellate/view/"
        "30abe2c0-8694-41b3-8df3-4ce19f037de8"
    )
    assert site[0]["precedential_statuses"] == "Published"


def test_reports_unbound_rows_and_distinct_originals_for_the_same_filing(
    caplog,
):
    valid = {
        "id": "1",
        "fileId": "30abe2c0-8694-41b3-8df3-4ce19f037de8",
        "opinionCaseStyle": "Example Company v. City of Miami",
        "opinionCaseNumber": "2026-10-AP-01",
        "opinionFiledDate": "2026-03-09T03:15:00Z",
    }
    duplicate = {
        **valid,
        "id": "2",
        "fileId": "7ebcb166-5f52-4217-89ee-08bbe4c5af00",
        "opinionCaseStyle": "Example  COMPANY v. City of Miami",
    }
    site = Site()
    site.html = [
        valid,
        duplicate,
        {
            **valid,
            "id": "3",
            "opinionCaseNumber": "",
            "opinionFiledDate": None,
        },
        {**valid, "id": "4", "fileId": "https://example.com/conflicting.pdf"},
        {**valid, "id": "5", "opinionFiledDate": "2026-03-09T03:15:00"},
        {
            **valid,
            "id": "6",
            "fileId": "96728491-6de3-4afb-90c7-07d24ebf2157",
            "opinionCaseNumber": "2026-11-AP-01",
        },
    ]
    with caplog.at_level(logging.WARNING):
        site._process_html()

    assert len(site.cases) == 1
    assert site.cases[0]["date"] == "2026-03-08"
    assert site.cases[0]["docket"] == "2026-11-AP-01"
    assert "multiple originals" in caplog.text
    assert "row 3 skipped as incomplete" in caplog.text
    assert "row 4 skipped as incomplete" in caplog.text
    assert "row 5 skipped as incomplete" in caplog.text


@pytest.mark.parametrize("response", [[], {"error": "unavailable"}, [None]])
def test_invalid_catalogue_fails_instead_of_reportedly_containing_no_decisions(
    response,
):
    site = Site()
    site.html = response
    with pytest.raises(ValueError, match="Miami-Dade appellate catalogue"):
        site._process_html()


@pytest.mark.parametrize(
    ("media_type", "original"),
    [
        ("application/pdf", b"%PDF-1.7"),
        ("application/msword", bytes.fromhex("d0cf11e0a1b11ae1")),
        ("text/html", b"<html>Unavailable</html>"),
    ],
)
def test_native_download_accepts_publisher_documents(media_type, original):
    async def download():
        site = Site()
        await site.request["session"].aclose()
        transport = httpx.MockTransport(
            lambda request: httpx.Response(
                200,
                headers={"Content-Type": media_type},
                content=original,
            )
        )
        async with httpx.AsyncClient(transport=transport) as session:
            site.request["session"] = session
            return await site.download_content(
                f"{site.url}/view/30abe2c0-8694-41b3-8df3-4ce19f037de8",
                doctor_is_available=False,
            )

    if media_type == "text/html":
        with pytest.raises(UnexpectedContentTypeError):
            asyncio.run(download())
    else:
        assert asyncio.run(download()) == original
