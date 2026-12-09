from datetime import date
import re
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock

from httpx import MockTransport, Response

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.lib.importer import build_module_list
from juriscraper.opinions.united_states.state.michigan_business_catalogue import (
    ORIGIN,
    Site,
    catalogue_row,
    document_url,
    partition_catalogue,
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
    def test_docket_family_catches_aliases_without_crediting_other_cases(self):
        pattern = Site.publisher_docket_family("W-24-000219-CB, 23-00674-CK")
        python_pattern = re.compile(
            pattern.replace("[:space:]", r"\s").replace("[:alnum:]", "A-Za-z0-9"),
            re.I,
        )
        for alias in ("24-219-CB", "W-2024_000219_CB", "2024 – 00219 – CB",
                      "2023-674-CK", "2022-199-CB and 2024-219-CB"):
            with self.subTest(alias=alias):
                self.assertIsNotNone(python_pattern.search(alias))
        for unrelated in ("2024-2190-CB", "2025-219-CB", "2024-219-CBB",
                          "2024-1219-CB", "2024-219-CK", "2023-674-CB"):
            with self.subTest(unrelated=unrelated):
                self.assertIsNone(python_pattern.search(unrelated))
        with self.assertRaisesRegex(InvalidDocumentError, "complete docket tokens"):
            Site.publisher_docket_family("2024-219-CB, unidentified")

    def test_state_sweep_discovers_exactly_one_michigan_business_catalogue(self):
        module = Site.__module__
        self.assertEqual(
            build_module_list("juriscraper.opinions.united_states.state").count(module),
            1,
        )
        self.assertEqual(Site().court_id.rsplit(".", 1)[-1], "micirct_business_catalogue")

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

    async def test_original_negotiates_pdf_without_changing_catalogue_headers(self):
        listing = item(1)
        original = catalogue_row(listing)["url"]
        snapshot = page(1, [listing], total=1)
        pdf = b"%PDF-1.7\npublic court order fixture"
        replies = iter([
            Response(200, content=pdf, headers={"Content-Type": "application/pdf"}),
            Response(200, json={"message": "unexpected JSON"}),
            Response(403),
            Response(200, content=pdf, headers={
                "Content-Type": "application/pdf", "X-Robots-Tag": "noindex",
            }),
        ])

        def respond(request):
            if request.url.path == "/robots.txt":
                return Response(200, text="User-agent: *\nDisallow:\n")
            if str(request.url) == original:
                if request.headers.get_list("accept") != ["application/pdf"]:
                    return Response(200, json={"message": "PDF was not negotiated"})
                return next(replies)
            self.assertEqual(request.headers.get_list("accept"), ["application/json"])
            return Response(200, json=snapshot)

        async with Site(transport=MockTransport(respond)) as source:
            source.request_delay = 0
            self.assertEqual(await source.read_page(1), snapshot)
            self.assertEqual(await source.download_content(original), pdf)
            with self.assertRaisesRegex(ValueError, "unexpected document content"):
                await source.download_content(original)
            with self.assertRaisesRegex(ValueError, "publisher declined"):
                await source.download_content(original)
            with self.assertRaisesRegex(InvalidDocumentError, "restricts indexing"):
                await source.download_content(original)
            self.assertEqual(await source.read_page(1), snapshot)

    async def test_partitions_one_statewide_roster_and_retains_every_hold(self):
        first = catalogue_row(item(1, docket=None))
        second = catalogue_row(item(2))
        wayne_url = second["url"].replace("/c06-", "/c03-")
        second = dict(second, circuit=3, url=wayne_url)
        shared = catalogue_row(item(3))
        conflicted = dict(shared, docket="2026-220748-CB")
        untagged = dict(catalogue_row(item(4)), circuit=None)
        undated = catalogue_row(item(5, filed=None))
        no_caption = dict(catalogue_row(item(6)), name=" ")
        no_url = dict(catalogue_row(item(7)), url=None)
        bad_docket = dict(catalogue_row(item(8)), docket=220747)
        rows = [first, second, shared, conflicted, untagged, undated, no_caption, no_url, bad_docket]

        circuits, holds = partition_catalogue(rows)
        self.assertEqual(circuits, {6: [first], 3: [second]})
        self.assertEqual(holds, [
            ("shared_locator", shared), ("shared_locator", conflicted),
            ("unresolved_circuit", untagged), ("missing_listing_date", undated),
            ("missing_caption", no_caption), ("unverified_locator", no_url),
            ("malformed_listing_docket", bad_docket),
        ])

        async with Site() as source:
            source.read_page = AsyncMock()
            for circuit, batch in circuits.items():
                await source.bind_circuit(circuit, batch)
                self.assertEqual(source.court_id.split(".")[-1], f"micirct{circuit}_business_catalogue")
                self.assertEqual(len(source), 1)
                record = source[0]
                self.assertEqual(record["case_dates"], date(2026, 12, 2))
                self.assertEqual(record["docket_numbers"], batch[0]["docket"] or "")
                self.assertEqual(record["download_urls"], batch[0]["url"])
                self.assertEqual(record["precedential_statuses"], "Unpublished")
            source.read_page.assert_not_awaited()
            with self.assertRaisesRegex(ValueError, "one verified circuit"):
                await source.bind_circuit(6, [first, second])
            with self.assertRaisesRegex(ValueError, "distinct original locators"):
                await source.bind_circuit(6, [first, first])

    async def test_native_binding_requires_an_exact_locator_date_and_pdf_court(self):
        raw = item(1, docket=None)
        raw["url"] = "/4aabbc/siteassets/business-court-opinions/c06-2026-000173-cb.pdf"
        row = catalogue_row(raw)
        text = (
            "STATE OF MICHIGAN\nIN THE CIRCUIT COURT FOR THE COUNTY OF OAKLAND\n"
            "Example v Example\nCase No. 26-000173-CB\nOPINION AND ORDER\n"
            "At a session of said Court, held in Oakland County, Michigan, "
            "on this 2nd day of December, 2026.\n"
        )
        async with Site() as source:
            await source.bind_circuit(6, [row])
            record = source[0]
            self.assertEqual(source.identify_publisher_document(record, text), ("26-000173-CB", date(2026, 12, 2)))
            for changed in (
                dict(record, download_urls=record["download_urls"] + "?variant=1"),
                dict(record, case_dates=date(2026, 12, 3)),
            ):
                with self.assertRaisesRegex(InvalidDocumentError, "bound catalogue row"):
                    source.identify_publisher_document(changed, text)
            with self.assertRaisesRegex(InvalidDocumentError, "court"):
                source.identify_publisher_document(record, text.replace("OAKLAND", "WAYNE"))

    async def test_checkpoint_needs_a_supported_issue_day_and_every_listed_docket(self):
        raw = item(1, docket="26-000173-CB and 26-000347_CB")
        raw["url"] = "/4aabbc/siteassets/business-court-opinions/c06-2026-000173-cb.pdf"
        row = catalogue_row(raw)
        url = row["url"]
        native_docket = "2026-173-CB, 26-000347-CB"
        async with Site() as source:
            await source.bind_circuit(6, [row])
            self.assertTrue(source.publisher_checkpoint_matches(url, native_docket, row["catalogue_date"]))
            self.assertTrue(source.publisher_checkpoint_matches(url, native_docket, date(2026, 11, 25)))
            for u, docket, day in (
                (url, native_docket, date(2026, 12, 3)),
                (url, native_docket, date(2026, 11, 24)),
                (url, "26-000173-CB", row["catalogue_date"]),
                (url, native_docket + ", 26-209912-CB", row["catalogue_date"]),
                (url + "?fake=1", native_docket, row["catalogue_date"]),
            ):
                with self.subTest(docket=docket, day=day):
                    self.assertFalse(source.publisher_checkpoint_matches(u, docket, day))
            conflict = dict(row, docket="26-000187-CB")
            await source.bind_circuit(6, [conflict])
            self.assertFalse(source.publisher_checkpoint_matches(url, native_docket, row["catalogue_date"]))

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

    async def test_court_facets_recover_a_row_missing_in_both_sort_orders(self):
        oakland = "Oakland County - C06"
        kent = "Kent County - C17"
        kent_row = item(3)
        kent_row["url"] = kent_row["url"].replace("/c06-", "/c17-")

        def with_facet(payload, selected=()):
            return dict(payload, facets=[{
                "queryStringKey": "court", "facets": [kent, oakland],
                "selectedFacets": list(selected),
            }])

        first = with_facet(page(1, [item(1), item(2)]))
        last = page(2, [item(2)])
        reverse = (
            page(1, [item(2), item(2)], sort="Oldest"),
            page(2, [item(1)], sort="Oldest"),
        )
        oakland_only = with_facet(page(1, [item(1), item(2)], total=2), [oakland])
        kent_only = with_facet(page(1, [kent_row], total=1), [kent])
        recovered = await self.collect(first, last, *reverse, oakland_only, kent_only, first, last)
        self.assertEqual({row["circuit"] for row in recovered}, {6, 17})
        self.assertEqual(len({row["url"] for row in recovered}), 3)

    async def test_court_facet_boundaries_and_filter_application(self):
        label = "Oakland County - C06"
        async with Site() as source:
            source.read_page = AsyncMock(side_effect=(
                dict(page(1, [item(1, filed="2026-12-03T05:00:00+00:00"), item(2)]),
                     facets=[{"queryStringKey": "court", "selectedFacets": [label]}]),
                dict(page(2, [item(3)]), facets=[
                    {"queryStringKey": "court", "selectedFacets": [label]}
                ]),
            ))
            self.assertEqual(await source.read_court_day(label, date(2026, 12, 2)), [item(2), item(3)])
            source.read_page = AsyncMock(return_value=page(1, [item(1)], total=1))
            with self.assertRaisesRegex(ValueError, "did not apply its court facet"):
                await source.read_court_day(label, date(2026, 12, 2))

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
