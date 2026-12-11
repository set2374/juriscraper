# Florida Eighth Judicial Circuit appellate archive

Native-Code-First Review:
- Need: Collect new decisions from the complete published appellate register during the existing nightly native sweep, preserving county, docket, and date.
- Search: Checked `PublisherOriginalSite`, the Broward adapter, the protected catalogue correction reader in `juriscraper/lib/utils.py`, the installed native publisher checkpoint, and the production Doctor extraction endpoint on EX131. Reviewed the publisher's HTML and all 70 available originals.
- Native option: Keep the native robots and download controls, namespace lookup, duplicate detection, storage, indexing, and source-run reporting. Use the existing Doctor extraction endpoint for new PDFs.
- Gap: The native registry has no adapter for this shared six-county register. The catalogue has month-level dates, and four listed county or docket values disagree with the orders.
- Decision: Extend the existing publisher adapter to parse the one register and dispatch by the registered county identity. Preserve exact reviewed historical originals through the protected correction packet. Qualify subsequent originals against their court, docket, and e-file stamp before writing.
- Duplication check: The county modules share the same parser and the same native intake path. No new scheduler, opinion writer, extraction service, or database.

Root-Cause Review:
- Symptom: 67 of the 70 opinions in the official register were missing until the December 11 archive replay, and the nightly sweep still had no first-party intake for later releases.
- Root cause: The source contract supplies a shared month-based catalogue for six venue identities. The native checkpoint invariant requires matching court, docket, and date, which the catalogue alone cannot establish.
- Evidence: The public catalogue yielded 70 different PDFs on EX131. Signed pages, clerk stamps, and first-page case blocks established four county or docket corrections. Native readback preserved all 161 physical pages and verified all 70 search and reader records.
- Scope: The affected class is public Eighth Circuit appellate PDFs from the court register. A county with no listed opinions can report a successful check. Changed originals, unverified dates, protected content, and missing reviewed entries are unresolved. Other trial work and any orders outside this register remain outside this source's scope.
- Fix strategy: Match the protected receipts to the catalogue and canonical county docket. For a new publication, require complete extraction and corroborating court, case-number block, and e-file date. Preserve the original file bytes and the native checkpoint across reruns.
- Regression test: The regression tests in `tests/local/test_eighth_circuit_appellate_archive.py` cover a new e-filed release, malformed metadata, changed bytes, a missing archive entry, sensitive text, and an empty county partition. A saved publisher fixture covers the complete catalogue and all 70 original digests.
- Blast radius: One court register and six existing county records. The source inventory labels this an appellate archive. Activation keeps the existing provider watermarks, vector inventory, and prior scraper overlay intact.
