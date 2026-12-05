from datetime import date
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch

from httpx import AsyncClient, HTTPStatusError, MockTransport, Response
from lxml.html import fromstring

from juriscraper.opinions.united_states.state.utahbizct import ORDERS, Site


def row(docket, sequence, filename):
    return (
        f'<p><a href="{ORDERS}{filename}.pdf">Test v. Example</a>, '
        f"Case No. {docket}, Filed May 15, 2026, 2026 Doc Seq {sequence}</p>"
    )


class UtahBusinessOrdersTest(IsolatedAsyncioTestCase):
    async def test_preserves_same_day_orders_and_counts_every_unverified_row(self):
        site = Site()
        self.addAsyncCleanup(site.request["session"].aclose)
        year = fromstring(
            "<select id='bc'><option value='bc/index.php'>2026 (Current)</option></select>"
        )
        catalogue = fromstring(
            "<h2>Business and Chancery Court Orders By Date - 2026</h2>"
            + row("260200004-CF", 1, "order")
            + row("260200013-CN", 2, "order")
            + row("260200004-CF", 3, "second-order")
            + row("260200004-CF", 4, "duplicate")
            + row("260200004-CF", 5, "other-duplicate")
        )
        fetch = AsyncMock(side_effect=[b"order", b"second", b"same", b"same"])
        text = "UTAH BUSINESS AND CHANCERY COURT\nCase No. 260200004\nSigned May 15, 2026"
        with (
            patch.object(site, "_download", AsyncMock(return_value=year)),
            patch.object(site, "_get_html_tree_by_url", AsyncMock(return_value=catalogue)),
            patch.object(site, "_publisher_original", fetch),
            patch.object(site, "_original_text", AsyncMock(return_value=text)),
            patch("juriscraper.opinions.united_states.state.utahbizct.asyncio.sleep", new_callable=AsyncMock),
        ):
            await site.parse()
        self.assertEqual(fetch.await_count, 4)
        self.assertEqual(site.docket_numbers, ("260200004-CF", "260200004-CF"))
        self.assertEqual(site.case_dates, (date(2026, 5, 15),) * 2)
        self.assertEqual(set(site.download_urls), {ORDERS + "order.pdf", ORDERS + "second-order.pdf"})
        self.assertEqual(site.publisher_original_hold_count, 3)

    async def test_denial_and_redirect_are_not_counted_as_missing_originals(self):
        site = Site()
        await site.request["session"].aclose()
        for status, headers in ((403, {}), (302, {"location": "https://example.org/"})):
            transport = MockTransport(lambda request: Response(status, headers=headers))
            async with AsyncClient(transport=transport, follow_redirects=True) as session:
                site.request["session"] = session
                with (
                    patch("juriscraper.opinions.united_states.state.utahbizct.asyncio.sleep", new_callable=AsyncMock),
                    self.assertRaises(HTTPStatusError) as error,
                ):
                    await site._publisher_original(ORDERS + "public.pdf")
                self.assertEqual(error.exception.response.status_code, status)
