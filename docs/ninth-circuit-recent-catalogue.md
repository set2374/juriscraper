# Ninth Circuit recent decision catalogue

Native-Code-First Review:
- Need: Reconcile decisions that move past the court's 25-result RSS lists, including filings during high-volume days and interrupted sweeps.
- Search: Inspected juriscraper/opinions/united_states/federal_appellate/ca9_p.py, juriscraper/opinions/united_states/federal_appellate/ca10_archive.py, juriscraper/AbstractSite.py, the installed Juriscraper package in the EX131 container's site-packages, its HTTPX response objects, and the Next-page requests in both official court listings.
- Native option: The existing asynchronous native opinion loader supports JSON responses, reusable site parsing, the established CA9 metadata extraction and native document indexing.
- Gap: RSS has no older-page cursor. Comparing official paginated listings against the Library found ten distinct missing decisions that neither complete RSS traversal nor the public export sample exposed.
- Decision: Extend the existing Ninth Circuit site with two narrow catalogue sources. Use the court's exact opaque cursor and public document links, with seven days of overlap and a bounded page limit.
- Duplication check: The sources reuse the native loader and indexer. The separate publisher channel extends recovery past the bounded current feeds and lets RSS still publish during a catalogue failure.

Root-Cause Review:
- Symptom: The complete current feeds were accounted for, while a later page of the court's own register still showed gaps.
- Root cause: The source interface limits both RSS streams to 25 results. A busy day or interruption can move filed documents past that interface before ingestion.
- Evidence: Fifteen captured pages of the official catalogue contained 253 entries within a month. Exact comparison and cover verification found eleven missing links for ten decisions, including a consolidated memorandum published under two docket links.
- Scope: The affected class is the two official CA9 decision catalogues within the rolling window. Dates can be mildly out of order, multiple official PDF filenames can document different orders on one docket, and the window is a recovery horizon rather than a claim of complete historical availability.
- Fix strategy: Repair the source coverage invariant by following the publisher's cursor, conserving exact decision URLs, checking dated docket/status metadata, and requiring two fully older pages or an explicit end. Reject truncated, looping or malformed responses.
- Regression test: The native catalogue test covers older-page overflow, out-of-order dates, suffixed orders, same-day distinct PDFs, cursor loops, access refusals and premature empty pages. Exact production replay also compares the catalogue with both RSS streams before deployment.
- Blast radius: Two new source identities map to the existing CA9 court. The two RSS source modules keep their independent schedules and status. Revert the package pin for rollback and restore the preceding active native controller.
