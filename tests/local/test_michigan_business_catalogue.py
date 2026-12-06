from datetime import date
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock

from juriscraper.opinions.united_states.state.michigan_business_catalogue import (
    ORIGIN,
    Site,
    catalogue_row,
    document_url,
)


def item(number, docket="2026-220747-CB", filed="2026-12-02T05:00:00+00:00"):
    return {
        "url": f"/4adb1d/siteassets/business-court-opinions/c06-cb(December 2,{number}).pdf",
        "caseName": "Example v Example",
        "title": "Order on Pending Motion",
        "caseNumber": docket,
        "pleadingOrderDate": filed,
    }


def page(number, items, *, total=3, per_page=2, sort="Newest"):
    pages = (total + per_page - 1) // per_page
    return {
        "currentPage": number,
        "totalResults": total,
        "totalPages": pages,
        "pageSize": per_page,
        "hasMoreResults": False,
        "resultCount": len(items),
        "searchItems": items,
        "selectedSortOption": sort,
    }


class MichiganCatalogueRowTests(TestCase):
    def test_missing_identifiers_remain_visible_to_qualification(self):
        listing = item(1, docket=None)
        listing["url"] = "/4a65ad/siteassets/business-court-opinions/c-44-order.pdf"
        record = catalogue_row(listing)
        self.assertEqual(record["circuit"], 44)
        self.assertIsNone(record["docket"])
        self.assertEqual(record["publisher_path"], listing["url"])

    def test_unknown_court_or_source_url_remains_unroutable(self):
        listing = item(1)
        for path in (
            "//untrusted.invalid/4a65ad/siteassets/business-court-opinions/c06-order.pdf",
            "/4a65ad/siteassets/business-court-opinions/c06%2fother.pdf",
            "/4a65ad/siteassets/business-court-opinions/c06%5cother.pdf",
            "/4a65ad/siteassets/business-court-opinions/c06-order.pdf?other=1",
        ):
            with self.subTest(path=path):
                listing["url"] = path
                record = catalogue_row(listing)
                self.assertIsNone(record["url"])
                self.assertIsNone(record["circuit"])
        listing["url"] = "/4a65ad/siteassets/business-court-opinions/untagged-order.pdf"
        self.assertEqual(document_url(listing["url"]), ORIGIN + listing["url"])
        self.assertIsNone(catalogue_row(listing)["circuit"])

    def test_known_alternate_directories_require_business_opinion_filename(self):
        catalog = "/49021c/siteassets/case-documents/uploads/opinions/final/coa/"
        row = item(1)
        row["url"] = catalog + "c03-2024-001453-cb(january29,2026).pdf"
        parsed = catalogue_row(row)
        self.assertEqual(parsed["circuit"], 3)
        self.assertTrue(Site().archive_contains_url(parsed["url"]))
        self.assertIsNone(document_url(catalog + "appellate-document.pdf"))
        self.assertFalse(Site().archive_contains_url(ORIGIN + catalog + "appellate-document.pdf"))

    def test_uses_michigan_calendar_day_and_requires_timezone(self):
        record = catalogue_row(item(1, filed="2026-12-03T04:45:00+00:00"))
        self.assertEqual(record["catalogue_date"], date(2026, 12, 2))
        with self.assertRaisesRegex(ValueError, "timezone"):
            catalogue_row(item(1, filed="2026-12-03T04:45:00"))


class MichiganCatalogueSnapshotTests(IsolatedAsyncioTestCase):
    async def collect(self, *pages):
        async with Site() as source:
            source.read_page = AsyncMock(side_effect=pages)
            return await source.collect()

    async def test_preserves_separate_same_day_originals_and_untagged_rows(self):
        first = page(1, [item(1), item(2)])
        untagged = item(3, docket=None, filed=None)
        untagged["url"] = "/siteassets/business-court-opinions/untagged.pdf"
        last = page(2, [untagged])
        result = await self.collect(first, last, first, last)
        self.assertEqual(len(result), 3)
        self.assertNotEqual(result[0]["url"], result[1]["url"])
        self.assertEqual(result[0]["docket"], result[1]["docket"])
        self.assertIsNone(result[2]["circuit"])
        self.assertIsNone(result[2]["catalogue_date"])

    async def test_rejects_a_truncated_or_wrong_page(self):
        first = page(1, [item(1), item(2)])
        for bad in (page(2, []), page(1, [item(3)])):
            with self.subTest(page=bad), self.assertRaisesRegex(ValueError, "complete requested page"):
                await self.collect(first, bad)

    async def test_rejects_count_drift_or_endpoint_failure_before_promotion(self):
        first = page(1, [item(1), item(2)])
        with self.assertRaisesRegex(ValueError, "changed"):
            await self.collect(first, page(2, [item(3), item(4)], total=4))
        with self.assertRaisesRegex(ValueError, "JSON object"):
            await self.collect("<html>Not a catalogue</html>")

    async def test_checks_both_boundary_pages_after_complete_traversal(self):
        first = page(1, [item(1), item(2)])
        last = page(2, [item(3)])
        for latest in (
            (page(1, [item(4), item(2)]), last),
            (first, page(2, [item(4)])),
        ):
            with self.subTest(pages=latest), self.assertRaisesRegex(ValueError, "boundary moved"):
                await self.collect(first, last, *latest)

    async def test_rejects_out_of_order_timestamps(self):
        first = page(1, [item(1), item(2, filed="2026-12-01T05:00:00+00:00")])
        last = page(2, [item(3)])
        with self.assertRaisesRegex(ValueError, "out-of-order"):
            await self.collect(first, last, first, last)

    async def test_recovers_distinct_rows_from_reverse_sorted_date_ties(self):
        newest = item(1, filed="2026-12-03T05:00:00+00:00")
        oldest = item(6, filed="2026-12-01T05:00:00+00:00")
        first = page(1, [newest, item(2)], total=6)
        middle = page(2, [item(2), item(3)], total=6)
        last = page(3, [item(4), oldest], total=6)
        reverse = (
            page(1, [oldest, item(5)], total=6, sort="Oldest"),
            page(2, [item(4), item(3)], total=6, sort="Oldest"),
            page(3, [item(2), newest], total=6, sort="Oldest"),
        )
        recovered = await self.collect(first, middle, last, *reverse, first, last)
        self.assertEqual(len({row["url"] for row in recovered}), 6)

    async def test_unresolved_duplicate_date_tie_fails_closed(self):
        first = page(1, [item(1), item(2)])
        last = page(2, [item(2)])
        reverse = (
            page(1, [item(2), item(2)], sort="Oldest"),
            page(2, [item(1)], sort="Oldest"),
        )
        with self.assertRaisesRegex(ValueError, "unresolved page ties"):
            await self.collect(first, last, *reverse)

    async def test_repeated_url_with_a_distinct_source_record_stays_distinct(self):
        same_url_other_docket = dict(item(1), caseNumber="2026-220748-CB")
        first = page(1, [item(1), same_url_other_docket])
        last = page(2, [item(2)])
        result = await self.collect(first, last, first, last)
        self.assertEqual(len(result), 3)
        self.assertEqual(result[0]["url"], result[1]["url"])
        self.assertNotEqual(result[0]["docket"], result[1]["docket"])

    async def test_single_page_needs_one_boundary_recheck(self):
        only = page(1, [item(1)], total=1)
        async with Site() as source:
            source.read_page = AsyncMock(side_effect=(only, only))
            self.assertEqual(len(await source.collect()), 1)
            self.assertEqual([call.args for call in source.read_page.await_args_list], [(1,), (1,)])
