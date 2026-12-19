import unittest
from datetime import date
from unittest.mock import AsyncMock, patch

from lxml.html import fromstring

from juriscraper.ClusterSite import ClusterSite
from juriscraper.opinions.united_states.state import txctapp1, txctapp5

PREFIX = "ctl00$ContentPlaceHolder1$"
DOC = PREFIX + "docSearch$"
FORM = f'<input name="{DOC}txtFrom" type="date">'


def page(n, total):
    more = (
        '<a id="ctl00_ContentPlaceHolder1_lnkNext" href="javascript:post()">Next</a>'
        if n < total else ""
    )
    return fromstring(f"""
        <div>{FORM}<input type="hidden" name="__VIEWSTATE" value="{n}">
        <div class="sr-summary"><div>Showing <b>{n}</b> to <b>{n}</b>
        of <b>{total}</b> documents</div></div>
        <table><tr class="sv2-doc-row {'sv2-alt' if n % 2 == 0 else ''}"><td>
        <a href="https://search.txcourts.gov/Case.aspx?cn=01-26-0000{n}-CV">01-26-0000{n}-CV</a>
        </td><td>12/17/2026</td></tr></table>{more}</div>
    """)


class TexasOpinionSearch(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.site = txctapp1.Site()
        self.site.start_date = self.site.end_date = date(2026, 12, 17)
        self.site.html = fromstring(FORM)
        self.site.add_case = AsyncMock()

    async def test_form_and_postback(self):
        site = self.site
        self.assertIn("&d=1", site.url)
        sent = []

        async def download():
            sent.append(dict(site.parameters))
            return page(len(sent), 2)

        with patch.object(ClusterSite, "_download", side_effect=download):
            await site._process_html()
        first, second = sent
        self.assertEqual(first[DOC + "txtFrom"], "2026-12-17")
        self.assertEqual(first[DOC + "txtTo"], "2026-12-17")
        self.assertEqual(first[DOC + "ddlCategory"], "Opinion")
        self.assertEqual(first[PREFIX + "chkListCourts$2"], "on")
        self.assertIn(DOC + "btnSearch", first)
        self.assertNotIn(DOC + "btnSearch", second)
        self.assertEqual(second["__EVENTTARGET"], PREFIX + "lnkNext")
        self.assertEqual(second["__VIEWSTATE"], "1")
        self.assertEqual(
            [call.args[2] for call in site.add_case.await_args_list],
            ["01-26-00001-CV", "01-26-00002-CV"],
        )

    async def test_repeated_page_fails(self):
        with patch.object(ClusterSite, "_download", return_value=page(1, 2)):
            with self.assertRaises(ValueError):
                await self.site._process_html()

    async def test_empty_requires_explicit_evidence(self):
        empty = fromstring('<div class="sr-summary"><div>No documents matched in court</div></div>')
        with patch.object(ClusterSite, "_download", return_value=empty):
            await self.site._process_html()
        self.site.html = fromstring(FORM)
        with patch.object(ClusterSite, "_download", return_value=fromstring(FORM)):
            with self.assertRaises(ValueError):
                await self.site._process_html()
        self.site.add_case.assert_not_awaited()

    async def test_release_grid_excludes_nested_documents(self):
        site = txctapp5.Site()
        site.html = fromstring("<div/>")
        site.get_release_dates = AsyncMock(return_value=[("12/17/2026", "release")])
        site._get_page = AsyncMock(return_value=fromstring("""
            <table id="ctl00_ContentPlaceHolder1_grdDocket" class="data-grid">
            <tr><th>Case Number</th></tr><tr><td>
            <a href="Case.aspx?cn=05-26-00001-CV">05-26-00001-CV</a>
            <table class="docGrid"><tr><td>Opinion</td><td>
            <a href="SearchMedia.aspx?MediaID=one">PDF</a></td></tr></table>
            </td><td>Example</td><td>Affirmed</td><td>Justice Jones</td></tr></table>
        """))
        site.add_case = AsyncMock()
        await site._process_html()
        site.add_case.assert_awaited_once()
        self.assertEqual(site.add_case.await_args.args[2], "05-26-00001-CV")
