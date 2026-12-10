Reuse Review:
- Need: Apply the court's published request spacing to the already deployed dated archive.
- Search: Read juriscraper/AbstractSite.py, juriscraper/PublisherOriginalSite.py, and juriscraper/state/RequestManager.py. The installed HTTPX dependency exposes request and response event hooks, and Python's standard-library urllib.robotparser handles robots directives.
- Native option: Retain the installed HTTPX session, native listing and PDF methods, and stdlib Robots parser. PublisherOriginalSite has similar policy handling but opts out of the configured transport and changes native archive identity flags.
- Gap: This adapter uses the configured session for listing pages and PDFs, without consulting or applying the publisher's request interval at the HTTP boundary.
- Decision: Extend the existing archive adapter with an HTTPX request pacing hook and a robots preflight using the same configured session.
- Duplication check: The change adds no alternate source, transaction, publisher identity check, download pipeline, or scheduling service.

Root-Cause Review:
- Symptom: The dated archive had repeated read disconnects while opening linked PDFs during the ordinary nightly sweep.
- Root cause: The native catalogue and original-download paths have no common court request-spacing invariant, so the same adapter can send page and original requests back to back.
- Evidence: The court robots file advertises a 10-second interval. The paced production readback verified 26 original PDFs through the scheduled network route, including a recovered disconnect. The current adapter's session has no request timing hook.
- Scope: The affected path is the dated Tenth Circuit archive on the court's current origin. Access responses, off-origin redirects, and routes excluded by the robots policy are counterexamples to ordinary download and retry.
- Fix strategy: Apply the court policy at the existing HTTPX request boundary for catalogue pagination, original PDFs and original retries. Keep the existing metadata, proxy, and crawler retry architecture.
- Regression test: tests/local/test_ca10_archive_pacing.py provides integration test coverage for timing, a stricter advertised delay, archived PDF retries, explicit access responses, robots exclusion, and off-origin requests.
- Blast radius: The paced adapter will use more wall-clock time on busy publication weeks. Restore the previous source path under both ingest locks if production verification fails.
