from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

import httpx

from juriscraper.lib.html_utils import get_html_parsed_text
from juriscraper.opinions.united_states.federal_special.atrc import Site


def table(*rows, next_page=None):
    body = "".join(
        f"<tr><td>July 20, 2026</td><td>July 17, 2026</td><td>2026-TRC-1</td>"
        f'<td><a href="/opinions/{key}">{title}</a></td></tr>'
        for key, title in rows
    )
    navigation = (
        f'<nav aria-label="Pagination"><a rel="next" href="{next_page}">'
        "Next</a></nav>"
        if next_page else ""
    )
    return get_html_parsed_text(
        "<table><thead><tr><th>Posting Date</th></tr></thead><tbody>"
        + body + "</tbody></table>" + navigation
    )


def detail(title, filename):
    return get_html_parsed_text(
        f"<main><h1>{title}</h1><time>July 17, 2026</time><p>2026-TRC-1</p>"
        f'<a href="/sites/cst/atrc/files/documents/{filename}.pdf">PDF</a>'
        "</main>"
    )


class ATRCOrdersTest(IsolatedAsyncioTestCase):
    def setUp(self):
        self.site = Site()
        self.site.html = table(
            ("denied", "Order Denying Motion"),
            ("request", "Motion for Hearing"),
            next_page="?page=1",
        )

    async def test_follow_pager_and_keep_separate_same_day_orders(self):
        self.site._court_html = AsyncMock(
            side_effect=[
                detail("Order Denying Motion", "denied"),
                table(("granted", "Order Granting Motion")),
                detail("Order Granting Motion", "granted"),
            ]
        )
        await self.site._process_html()
        self.assertEqual(len(self.site.cases), 2)
        self.assertEqual(
            [row["summary"] for row in self.site.cases],
            ["Order Denying Motion", "Order Granting Motion"],
        )
        self.assertEqual({row["docket"] for row in self.site.cases}, {"2026-TRC-1"})
        self.assertEqual({row["date"] for row in self.site.cases}, {"2026-07-17"})
        self.assertEqual(self.site._court_html.await_count, 3)

    async def test_refuse_title_conflict_before_further_requests(self):
        self.site._court_html = AsyncMock(
            return_value=detail("Order Granting Motion", "granted")
        )
        with self.assertRaisesRegex(ValueError, "title disagrees"):
            await self.site._process_html()
        self.site._court_html.assert_awaited_once()

    async def test_stop_at_access_refusal(self):
        self.site._court_html = AsyncMock(side_effect=PermissionError("refused"))
        with self.assertRaises(PermissionError):
            await self.site._process_html()
        self.site._court_html.assert_awaited_once()

    async def test_native_download_canonicalizes_the_same_official_link(self):
        site = self.site
        pages = {
            site.url: table(("denied", "Order Denying Motion")),
            site.base_url + "/opinions/denied": detail("Order Denying Motion", "denied"),
        }

        def fetch(request):
            from lxml.html import tostring

            return httpx.Response(
                200, content=tostring(pages[str(request.url)]),
                headers={"Content-Type": "text/html"},
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(fetch)) as client:
            site.request["session"] = client
            await site.parse()
        self.assertEqual(len(site), 1)
        self.assertEqual(site[0]["docket_numbers"], "2026-TRC-1")

    async def test_wrong_origin_is_rejected_before_request(self):
        self.site.html.xpath("//tbody/tr[1]//a")[0].set(
            "href", "https://court.example/opinions/denied"
        )
        self.site._court_html = AsyncMock()
        with self.assertRaisesRegex(ValueError, "inconsistent metadata"):
            await self.site._process_html()
        self.site._court_html.assert_not_awaited()
