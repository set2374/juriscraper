from datetime import date
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from juriscraper.opinions.united_states.federal_appellate import (
    ca9_catalogue_p,
    ca9_catalogue_u,
)


def decision(number, filed, kind="opinions", suffix=""):
    return {
        "case_name": "Parties v. Parties",
        "case_num": number,
        "short_date": filed.strftime("%m/%d/%Y"),
        "file_name": (
            f"https://cdn.ca9.uscourts.gov/datastore/{kind}/{filed:%Y/%m/%d}/"
            f"{number}{suffix}.pdf"
        ),
    }


def page(rows, cursor=None, *, kind="opinions", has_next=None):
    return {
        kind: rows,
        "pagination": {
            "page_size": 25,
            "has_next": bool(cursor) if has_next is None else has_next,
            "next_cursor": cursor,
        },
    }


class NinthCircuitCatalogueTest(IsolatedAsyncioTestCase):
    def site(self, kind="opinions"):
        module = ca9_catalogue_p if kind == "opinions" else ca9_catalogue_u
        site = module.Site()
        site.cutoff = date(2026, 11, 28)
        site.today = date(2026, 12, 5)
        return site

    async def test_keeps_older_page_decisions_despite_date_inversions(self):
        site = self.site()
        # A recently filed decision can follow an older publisher row.
        site.html = page([decision("25-100", date(2026, 11, 26))], "opaque+first=")
        following = [
            page([decision("25-101", date(2026, 12, 1))], "second"),
            page([decision("25-102", date(2026, 11, 23))], "third"),
            page([decision("25-103", date(2026, 11, 24))], "fourth"),
        ]
        requested = []

        async def retrieve():
            requested.append(site.url)
            return following.pop(0)

        with patch.object(site, "_download", new=retrieve):
            await site._process_html()
        self.assertEqual(
            requested,
            [f"{site.catalogue}?cursor={c}" for c in ("opaque%2Bfirst%3D", "second", "third")],
        )
        self.assertEqual([row["docket"] for row in site.cases], ["25-101"])
        self.assertEqual(site.url, site.catalogue)

    async def test_distinct_same_day_orders_keep_edition_and_docket(self):
        site = self.site("memoranda")
        kind = site.stream
        filed = date(2026, 12, 3)
        site.html = page(
            [
                decision("25-100", filed, kind),
                decision("25-100", filed, kind, "_02_Order"),
            ],
            kind=kind,
        )
        await site._process_html()
        self.assertEqual(len(site.cases), 2)
        self.assertEqual({row["docket"] for row in site.cases}, {"25-100"})
        self.assertEqual({row["status"] for row in site.cases}, {"Unpublished"})
        self.assertNotEqual(site.cases[0]["url"], site.cases[1]["url"])

    async def test_cursor_loop_and_duplicate_urls_fail_closed(self):
        first = decision("25-100", date(2026, 12, 3))
        for other, message in (
            (page([first], "next"), "repeated a PDF"),
            (page([decision("25-101", date(2026, 12, 3))], "next"), "did not advance"),
            (page([], "new-cursor"), "Empty continuation"),
        ):
            site = self.site()
            site.html = page([first], "next")
            with patch.object(site, "_download", new=AsyncMock(return_value=other)):
                with self.assertRaisesRegex(ValueError, message):
                    await site._process_html()
            self.assertEqual(site.url, site.catalogue)

    async def test_page_budget_does_not_report_partial_catalogue_success(self):
        site = self.site()
        site.html = page([decision("25-100", date(2026, 12, 3))], "next")
        with patch.object(ca9_catalogue_p, "MAX_PAGES", 1):
            with self.assertRaisesRegex(ValueError, "exceeded its page budget"):
                await site._process_html()

    async def test_catalogue_does_not_follow_redirected_or_refused_responses(self):
        for headers, target in (
            ({"retry-after": "120"}, None),
            ({"x-amzn-waf-action": "challenge"}, None),
            ({}, "https://example.com"),
        ):
            site = self.site()
            site.request["response"] = SimpleNamespace(
                url=target or site.url, history=[], headers=headers
            )
            with patch.object(
                ca9_catalogue_p.ca9_p.Site, "_download", new=AsyncMock(return_value={})
            ):
                with self.assertRaisesRegex(ValueError, "unverified response"):
                    await site._download()

    async def test_current_row_requires_same_court_stream_docket_and_date(self):
        site = self.site()
        row = decision("25-100", date(2026, 12, 3))
        row["case_num"] = "25-101"
        site.html = page([row])
        with self.assertRaisesRegex(ValueError, "disagrees"):
            await site._process_html()
