# Connecticut Compensation Review Board PDF archive

Reuse Review:
- Need: Import public 2013–2019 Board archive originals that are absent from the recent HTML catalogue.
- Search: Compare `state/connworkcompcom.py`, the deployed `PublisherOriginalSite.py`, the native `cl_scrape_opinions.py` linked-document workflow, the lxml and HTTPX dependencies in `pyproject.toml`, and the exact published annual registers.
- Native option: The publisher transport enforces access policy, throttling, content type and size. The engine handles stable edition checkpoints, original extraction, deduplication, indexing, and index privacy.
- Gap: The historic catalogue links to seven annual menus and versioned PDF originals. More than one catalogue entry can identify the same consolidated PDF.
- Decision: Extend the native linked-document adapter for the archived scope and reuse the modern Board identity primitives. Invoke the archive explicitly for the backfill and leave recent publications to the existing scheduled source.
- Duplication check: Both sources feed the same court identity and standard original-document intake. The archive uses no independent downloader, database writer, or scheduler.

Root Cause Review:
- Symptom: The Board published historic opinions as signed PDF links outside the newer HTML register.
- Root cause: The publisher uses a different public URL schema and places multiple docket rows on a consolidated original.
- Evidence: Seven verified annual registers contain 354 rows and 353 PDF URLs. The six exact pilot PDFs include an original whose two docket numbers match the two catalogue entries.
- Scope: This class covers the public 2013–2019 paths with a publisher-supplied edition query. The recent HTML path runs independently, and earlier archives use a separate source that requires operator review.
- Fix strategy: Enforce the invariant that published annual rows and PDF covers describe the same dated document before native ingestion. Combine compatible distinct dockets and hold conflicting, invalid, or unconfirmed editions.
- Regression test: Replay all seven retained registers and the six independently verified originals on EX131. Test disallowed URL revisions and deliberately contradictory identity.
- Blast radius: One optional native source feeding the existing Board court. Preserve trusted existing editions and use the standard readback and parity checks before claiming coverage.

The first live sample also showed two verified publisher formats. Short signed
Board orders use a standalone `ORDER` or `REMAND ORDER` heading in place of
the appearances block. Some catalogue dockets pad a numeric component with a
leading zero even when the same component appears unpadded on the signed cover.
Bind these formats to the same strict tribunal, claimant, docket and filing
date checks. Reconcile both forms of a numeric docket before comparing the
edition, while holding changes to its numeric values or filing date.
