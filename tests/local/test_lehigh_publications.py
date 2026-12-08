from datetime import date
from html import escape
import unittest
from urllib.parse import parse_qs
from unittest.mock import patch

import httpx

from juriscraper.lib import lehigh_publications as lehigh

START = date(2026, 10, 1)
END = date(2026, 12, 7)
FORM = '<form id="mainSearchForm"><input name="SessionID" value="public-form-token"></form>'
ROW = """
<div class="list-group-item p-4 border-bottom">
<a class="opinion-title-link" href="{href}">Public v. Example</a>
<div><strong>Docket:</strong> 2024-C-1512</div>
<div><strong>Judge:</strong> J. Brian Johnson</div>
<div><strong>Filed:</strong> Sep 17, 2026</div>
<div><strong>Posted:</strong> Dec 1, 2026</div>
</div>
"""
PATHS = {
    1: "/opinions/PDFs/OPS99/LCCPA_OP_123.pdf",
    2: "/opinions/PDFs/OPS99/LCCPA_OP_456.pdf",
}


def result_page(message, paths=(), start=START, end=END):
    rows = "".join(ROW.format(href=escape(path)) for path in paths)
    return (
        '<div class="opinion-system-container">'
        f'<div class="border shadow-sm p-3 fw-bold text-secondary w-100">{message}</div>'
        f'<span class="badge bg-white">Body or Caption Contains: {lehigh.QUERY}</span>'
        f'<span class="badge bg-white">Posting Date: {start} to {end}</span>'
        f"{rows}{FORM}</div>"
    )


class TestLehighPublications(unittest.IsolatedAsyncioTestCase):
    def page(self, body):
        return httpx.Response(200, headers={"content-type": "text/html; charset=UTF-8"}, text=body)

    async def test_posting_window_returns_late_filings_and_keeps_distinct_originals(self):
        observed = []

        async def publisher(request):
            if request.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nDisallow: /private/")
            if request.method == "GET":
                return self.page(FORM)
            submitted = parse_qs(request.content.decode(), keep_blank_values=True)
            observed.append(submitted)
            offset = int(submitted["startingmatch"][0])
            page = offset + 1
            return self.page(result_page(
                f"Displaying matches {page} to {page} of 2 documents found, sorted by posting date - most recent first.",
                [PATHS[page]],
            ))

        with patch.object(lehigh, "PAGE_SIZE", 1):
            async with lehigh.LehighPublications(transport=httpx.MockTransport(publisher)) as site:
                site.request_delay = 0
                rows = await site.discover(START, END)

        self.assertEqual([params["startingmatch"] for params in observed], [["0"], ["1"]])
        self.assertEqual([params["ui_date_type"] for params in observed], [["posting"], ["posting"]])
        self.assertEqual([params["SessionID"] for params in observed], [["public-form-token"]] * 2)
        self.assertEqual([row["date"] for row in rows], [date(2026, 9, 17)] * 2)
        self.assertEqual([row["posted"] for row in rows], [date(2026, 12, 1)] * 2)
        self.assertEqual(len({row["docket"] for row in rows}), 1)
        self.assertEqual(len({row["url"] for row in rows}), 2)

    async def test_explicit_no_results_and_invalid_result_pages(self):
        async with lehigh.LehighPublications() as site:
            empty = site.checked_document(self.page(result_page("No matches found. Refine search.")))
            self.assertEqual(site.read_page(empty, START, END, 0), (0, []))
            message = "One matching document found."
            one = site.checked_document(self.page(result_page(message, [PATHS[1]])))
            total, rows = site.read_page(one, START, END, 0)
            self.assertEqual(total, 1)
            self.assertEqual(rows[0]["url"], site.origin + PATHS[1])
            for malformed in (
                result_page(message),
                result_page(message, ["https://example.org/opinion.pdf"]),
                result_page(message, [PATHS[1]], date(2026, 9, 1)),
            ):
                with self.assertRaises(ValueError):
                    site.read_page(site.checked_document(self.page(malformed)), START, END, 0)

    async def test_publisher_access_response_stops_without_retrying(self):
        observed = []

        async def publisher(request):
            observed.append(request.method)
            if request.url.path == "/robots.txt":
                return httpx.Response(200, text="User-agent: *\nDisallow:")
            if request.method == "GET":
                return self.page(FORM)
            return httpx.Response(403, text="Access denied")

        async with lehigh.LehighPublications(transport=httpx.MockTransport(publisher)) as site:
            site.request_delay = 0
            with self.assertRaisesRegex(ValueError, "publisher declined the request"):
                await site.discover(START, END)
        self.assertEqual(observed, ["GET", "GET", "POST"])
