from datetime import date
import unittest

import httpx

from juriscraper.lib.exceptions import InvalidDocumentError
from juriscraper.opinions.united_states.federal_special.cavc_recent import Site


ORIGINAL = "https://efiling.uscourts.cavc.gov/docs1/012013279259"
ALIAS = "https://efiling.uscourts.cavc.gov/cmecf/servlet/TransportRoom?servlet=ShowDoc/012013279259"
PDF = b"%PDF-1.7\npublic court decision\n%%EOF"


class CavcRecentDownloadTest(unittest.IsolatedAsyncioTestCase):
    async def run_download(self, responses, url=ORIGINAL):
        site = Site()
        site.cases = [{"url": ORIGINAL}]
        seen = []

        def response(request):
            seen.append(str(request.url))
            status, headers, body = responses[str(request.url)]
            return httpx.Response(status, headers=headers, content=body, request=request)

        async with httpx.AsyncClient(transport=httpx.MockTransport(response), follow_redirects=False) as client:
            site.request["session"] = client
            try:
                result = await site.download_content(url)
            except (InvalidDocumentError, httpx.HTTPStatusError) as exc:
                return exc, seen
            return result, seen

    async def test_native_public_pdf_and_exact_redirect(self):
        pdf = (200, {"content-type": "application/pdf"}, PDF)
        body, seen = await self.run_download({ORIGINAL: pdf})
        self.assertEqual((body, seen), (PDF, [ORIGINAL]))
        body, seen = await self.run_download({
            ORIGINAL: (302, {"location": ALIAS}, b"<html>Redirect</html>"), ALIAS: pdf,
        })
        self.assertEqual((body, seen), (PDF, [ORIGINAL, ALIAS]))

    async def test_reject_other_redirects_and_access_denials(self):
        for target in (ALIAS.replace("012013279259", "012013279260"), "https://other.example/public.pdf", "http://127.0.0.1/", ALIAS+"&login=1"):
            with self.subTest(target=target):
                outcome, seen = await self.run_download({ORIGINAL: (302, {"location": target}, b"")})
                self.assertIsInstance(outcome, InvalidDocumentError)
                self.assertEqual(seen, [ORIGINAL])
        for status in (403,429):
            outcome, seen = await self.run_download({ORIGINAL:(status,{},b"refused")})
            self.assertIsInstance(outcome, httpx.HTTPStatusError)
            self.assertEqual(seen, [ORIGINAL])
        outcome, seen = await self.run_download({ORIGINAL:(302,{"location":ALIAS},b""),ALIAS:(302,{"location":"http://127.0.0.1/"},b"")})
        self.assertIsInstance(outcome,httpx.HTTPStatusError)
        self.assertEqual(seen,[ORIGINAL,ALIAS])
        outcome, seen = await self.run_download({}, "https://other.example/docs1/012013279259")
        self.assertIsInstance(outcome, InvalidDocumentError)
        self.assertEqual(seen, [])


class CavcRecentFilingDateTest(unittest.TestCase):
    def test_electronic_filing_stamps_support_filed_date(self):
        item = {"docket_numbers":"25-4255","case_dates":date(2026,12,15)}
        cover = "UNITED STATES COURT OF APPEALS FOR VETERANS CLAIMS\nNo. 25-4255\nMay not be cited as precedent\n"
        printed = cover+"DATED: December 15, 2026"
        self.assertEqual(Site.identify_publisher_document(item, printed), ("25-4255",item["case_dates"]))
        p1 = "Case: 25-4255 Page: 1 of 2 Filed: 12/15/2026\n" + cover
        p2 = "Case: 25-4255 Page: 2 of 2 Filed: 12/15/2026\nDATED: December 15, 2025"
        self.assertEqual(Site.identify_publisher_document(item,p1+"\f"+p2+"\f"),("25-4255",item["case_dates"]))
        for bad in (p1+"\f"+p2.replace("Page: 2","Page: 3"),p1+"\f"+p2.replace("12/15/2026","12/15/2025"),p1+"\f"+p2.replace("25-4255","25-4256"),p1,cover+"DATED: December 15, 2025"):
            with self.subTest(bad=bad):
                with self.assertRaises(InvalidDocumentError):
                    Site.identify_publisher_document(item,bad)
