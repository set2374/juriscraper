# Seventh Circuit nonprecedential feed

Native-Code-First Review:
- Need: Import the Seventh Circuit's published nonprecedential dispositions from the rolling feed.
- Search: Read `juriscraper/opinions/united_states/federal_appellate/ca7.py`, `juriscraper/PublisherOriginalSite.py`, the deployed native full-crawl controller, the current RSS feed and publisher PDFs.
- Native option: Keep the published adapter and reuse its RSS metadata parser. Use the existing PublisherOriginalSite allowlist, robots, pacing, PDF-size and content-type checks and the native full-crawl, digest, extraction, privacy and indexing flow.
- Gap: The native CA7 adapter requests opinions only. Nonprecedential exports need classification and a verified court response prefix removed before storage.
- Decision: Register the new publication stream in the existing native scraper inventory. Only the permitted CA7 document URL can use its override for the exact CGI prefix. Reuse full crawl and exact bytes so consolidated case rows do not add duplicate opinions.
- Duplication check: No second scheduled task, crawler, database writer, or index. The published adaptor remains its same source identity.

Root-Cause Review:
- Symptom: A healthy scheduled Seventh Circuit source missed a class of court-published decisions.
- Root cause: OpsOnly=yes selects published opinions. The all-decisions feed uses fnOp and npDp in the court's own links. The RSS timestamp describes upload. Four November 18 decisions were uploaded November 19, and the PDFs corroborate November 18. The wrapper is per docket URL, while the underlying PDF can be identical across docket and author-role listings.
- Evidence: 71 public RSS rows, 46 nonprecedential document links, 42 original PDFs, and 31 unique originals absent by exact current native PDF, URL, and same-day docket evidence.
- Scope: The affected class is Seventh Circuit nonprecedential rows in the rolling archive. Published opinions and other jurisdictions are outside this path. The source may publish separate authored/concurrence records and consolidated docket aliases. Exact source bytes are the document identity.
- Fix strategy: Bind feed type, docket and issuer date to query metadata, compare the bounded publisher wrapper and remove exactly that envelope. Fall back to native per-source failure on unexpected responses. Use native all-feed traversal and byte deduplication.
- Regression test: `tests/local/test_ca7_nonprecedential_feed.py` is the unit test for mixed feeds, invalid types/dockets/links, repeated and distinct source URLs, author/concurrence rows, envelope mismatches, denied publisher responses, unchanged published behavior, and captured source-to-native reconciliation.
- Blast radius: Additional native court module only. Verify each artifact and prohibit lossy guessed status. Roll back to the preceding immutable native package and retain already qualified documents and checkpoints.

## Dated archive

Native-Code-First Review:
- Need: Reconcile court decisions outside the rolling RSS window using the court's date search.
- Search: Inspected `juriscraper/opinions/united_states/federal_appellate/ca7_u.py`, `juriscraper/lib/importer.py`, `juriscraper/lib/date_utils.py`, `juriscraper/PublisherOriginalSite.py`, the court's date form, and captured result pages.
- Native option: Extend the existing Seventh Circuit source through the native backscrape date windows and the existing guarded PDF reader.
- Gap: The court's RSS action ignores supplied dates. Its HTML results form honors the bounded date range and reports a count.
- Decision: Use the official dated HTML results in the existing native backscrape hook. Match counts, docket, date, link type and explicit date bounds before admitting any entries.
- Duplication check: The archive uses the same source identifier, original PDF handling, full-crawl duplicate check, corpus writer, extraction and privacy policy as the rolling feed.

Root-Cause Review:
- Symptom: The October 26 through November 3 archive yielded 18 nonprecedential original decisions that were absent from the rolling source and native corpus.
- Root cause: Publisher RSS always returns a rolling horizon regardless of the dated filters. The court's separate date form is the native historical publication index.
- Evidence: The frozen date-form response declared 24 rows, including 18 dispositions, five published opinions, and one correcting rehearing order. All 18 disposition PDF covers match the dated docket metadata and their digests were absent from the production corpus.
- Scope: The affected class is the Seventh Circuit nonprecedential archive. The nightly RSS path remains supported, while published and correcting document links are excluded from this intake.
- Fix strategy: Use the underlying dated publication form and the native weekly interval builder. Compare the whole page with the declared count, keep each verified decision URL, and use native digest deduplication across reruns.
- Regression test: The EX131 unit test `tests/local/test_ca7_nonprecedential_feed.py` covers date bounds, incomplete result counts, publication-type controls and genuine empty dates. Frozen production fixtures cover 18 dated dispositions and 46 rolling dispositions.
- Blast radius: The extra path activates only for a native backscrape with an explicit beginning and end. Restore the prior package to roll back while retaining verified archival PDFs, index privacy and provider watermarks.
