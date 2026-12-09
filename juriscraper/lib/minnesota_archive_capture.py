"""Collect a native Minnesota opinion roster and its originals before the writer lock."""

import argparse
import asyncio
import json
import re
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from juriscraper.lib.network_utils import add_delay

CAPTURE_ENVIRONMENT = "LITIGUS_MN_ARCHIVE_CAPTURE"
MAX_ORIGINAL_BYTES = 24 * 1024 * 1024
MAX_CAPTURE_AGE = timedelta(hours=12)


def original_urls(cases, source):
    urls = [case["url"] for case in cases]
    prefix = rf"/law-library(?:-stat)?/archive/{source}/"
    for url in urls:
        parsed = urlsplit(url)
        if (
            (parsed.scheme, parsed.netloc) != ("https", "mn.gov")
            or parsed.query
            or parsed.fragment
            or not re.fullmatch(prefix + r"\d{4}/[a-zA-Z0-9._-]+\.pdf", parsed.path, re.I)
        ):
            raise ValueError(f"Minnesota archive capture has an invalid {source} original URL")
    if not urls or len(set(urls)) != len(urls):
        raise ValueError(f"Minnesota archive capture has an empty or repeated {source} roster")
    return urls


def original_file(directory, url):
    return directory / f"{sha256(url.encode()).hexdigest()}.pdf"


def original_digest(data):
    if (
        not isinstance(data, bytes)
        or not data.startswith(b"%PDF-")
        or len(data) > MAX_ORIGINAL_BYTES
    ):
        raise ValueError("Minnesota archive original did not pass the bounded PDF check")
    return sha256(data).hexdigest()


class Capture:
    def __init__(self, root, source, now):
        self.directory = root / source
        manifest = json.loads((self.directory / "manifest.json").read_text())
        captured = datetime.fromisoformat(manifest["captured_at"])
        if (
            manifest["source"] != source
            or captured.tzinfo != UTC
            or captured.hour >= 12
            or not timedelta() <= now - captured <= MAX_CAPTURE_AGE
        ):
            raise ValueError(f"Minnesota archive capture does not belong to this {source} sweep")
        self.cases = manifest["cases"]
        self.digests = manifest["sha256"]
        if self.digests.keys() != set(original_urls(self.cases, source)):
            raise ValueError(f"Minnesota archive capture is incomplete for {source}")
        for url in self.digests:
            self.read_original(url)

    def read_original(self, url):
        expected = self.digests[url]
        with original_file(self.directory, url).open("rb") as original:
            data = original.read(MAX_ORIGINAL_BYTES + 1)
        if original_digest(data) != expected:
            raise ValueError("Minnesota archive capture original digest changed")
        return data


async def collect_source(site, root):
    async def check_request(request):
        if not site._within_visit_window():
            raise ValueError("Minnesota archive collection exceeded the publisher visit window")
        if (request.url.scheme, request.url.host, request.url.port) != ("https", "mn.gov", None):
            raise ValueError("Minnesota archive collection received an off-origin request")

    async def check_response(response):
        headers = response.headers
        if (
            response.status_code in (401, 403, 429)
            or "cf-mitigated" in headers
            or "retry-after" in headers
            or re.search(r"\b(?:noindex|none)\b", headers.get("x-robots-tag", ""), re.I)
        ):
            raise ValueError("Minnesota archive publisher declined collection")

    session = site.request["session"]
    session.event_hooks["request"].append(check_request)
    session.event_hooks["response"].append(check_response)
    site = await site.parse()
    urls = original_urls(site.cases, site.court_query)
    with TemporaryDirectory(dir=root) as temporary:
        directory = Path(temporary) / site.court_query
        directory.mkdir()
        digests = {}
        for url in urls:
            await add_delay(site.request_delay + 1, deviation=1)
            data = await site.download_content(url, doctor_is_available=False)
            digests[url] = original_digest(data)
            original_file(directory, url).write_bytes(data)
        captured = datetime.now(UTC)
        if captured.hour >= 12:
            raise ValueError("Minnesota archive collection exceeded the publisher visit window")
        manifest = {
            "source": site.court_query,
            "captured_at": captured.isoformat(),
            "cases": site.cases,
            "sha256": digests,
        }
        (directory / "manifest.json").write_text(json.dumps(manifest) + "\n")
        directory.rename(root / site.court_query)
    return len(urls)


async def collect(root):
    from juriscraper.opinions.united_states.state import minn, minnctapp_p, minnctapp_u

    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    now = datetime.now(UTC)
    for module in (minn, minnctapp_p, minnctapp_u):
        prior = root / module.Site.court_query
        if prior.exists():
            capture = Capture(root, module.Site.court_query, now)
            count = len(capture.cases)
        else:
            async with module.Site() as site:
                count = await collect_source(site, root)
        print(json.dumps({"source": module.Site.court_query, "captured": count}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    asyncio.run(collect(parser.parse_args().directory))
