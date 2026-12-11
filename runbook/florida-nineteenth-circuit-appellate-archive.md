# Florida Nineteenth Judicial Circuit appellate archive

Native-Code-First Review:
- Need: Enumerate the complete court-published register, qualify new originals, and pass them to the existing nightly opinion scraper and writer.
- Search: Reviewed the active native sweep, `juriscraper/PublisherOriginalSite.py`, `juriscraper/opinions/united_states/state/flacirct8_archive.py`, `juriscraper/lib/utils.py`, the installed HTTPX and lxml clients, and the court browser's published pagination configuration. Neither repository contains a client for this publisher's paginated cards.
- Native option: Use PublisherOriginalSite for robots policy, paced HTTP transport, original-PDF verification, and Doctor extraction. Use the native scraper's original checkpoints, opinion writer, and search indexing for each registered county.
- Gap: The HTML links returned page one for all sixteen pages. Browser pagination returns the actual cards through the publicly advertised same-origin read endpoint. County, docket and filed date need to be bound to the PDF before native intake.
- Decision: Extend PublisherOriginalSite with the publisher's read-only pagination and the document identity check behind the existing native publisher adapter. Preverified historical identities use the exact publication receipt rather than weakening the new-document parser.
- Duplication check: This adds one shared publisher implementation used by existing county identities. It introduces no opinion writer, indexer, extraction process or schedule.

Root-Cause Review:
- Symptom: An HTML-only probe found fifteen cards. Complete publisher pagination yielded 232 cards and the verified backfill found 207 missing decisions.
- Root cause: The publisher pagination contract causes static page links to repeat the initial HTML, while the public widget requests pages with its configured read endpoint. A catalogue docket can be wrong, local docket numbers repeat across counties, and the catalogue year does not prove the filing date.
- Evidence: The Dec. 11 EX131 publisher capture reconciled sixteen pages, 228 distinct PDF addresses and two cards without the correct PDF. The native readback verified 220 decisions and 705 original pages.
- Scope: The affected scope is the court's public appellate opinion register and its four counties. It does not imply coverage of other public trial dispositions, and missing or held records remain unresolved.
- Fix strategy: Enforce the publisher pagination invariant by comparing the HTML with JSON page one, require a stable cardinality and unique post IDs on every page, and match any new PDF with the issuing county and filing identity. Bind reviewed PDF URLs, aliases and holds to immutable receipts.
- Regression test: The EX131 unit test suite exercises complete and repeated pages, changing publisher totals, robots denial, access challenges, cross-county docket collisions, missing page text, obsolete versions and conflicting filing dates on EX131.
- Blast radius: The only writer is the existing native scraper. Roll back by restoring the prior immutable scraper overlay. Provider watermarks and the vector corpus are independent of this source.

Deployment receipts are stored in the protected runtime packet beside the adapter. The packet carries the complete native docket for consolidated cases and binds index-private precedents to their existing native opinion ID and original checksum. The native checkpoint must preserve the index privacy flag and must refuse a mismatched receipt.
