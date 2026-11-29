# Rhode Island Superior Court decisions

Reuse Review:

- Need: Load the Superior Court dispositions published in the Judiciary’s Opinions, Decisions, and Orders register.
- Search: Reviewed `juriscraper/opinions/united_states/state/ri.py`, `juriscraper/OpinionSiteLinear.py`, the installed EX131 source-engine site-packages and active source inventory, and the public register. Only the Supreme Court filter is registered in the native scraper list.
- Native option: Use the Judiciary's SharePoint Search REST endpoint and the existing OpinionSiteLinear transport, normalization and native original/checkpoint ingestion.
- Gap: The Supreme Court connector sends a court-specific SharePoint query and caps the result at 50. The independent register returned 182 complete-metadata Superior Court entries for 2025–26 at the time of review.
- Decision: Extend the registered native opinion source list with a narrow source adapter that pages the Superior Court filter and rejects partial or mixed-court results.
- Duplication check: This decision feed is disjoint from the existing Supreme Court feed. Fetching, downloading, indexing, and retry handling remain native.

Root-Cause Review:

- Symptom: No native source covers the active risuperct ID. Read-only corpus parity found no exact or docket/date match for the 182 recent entries.
- Root cause: The shared publication page keeps court identity and disposition type in the SharePoint query. The only registered Rhode Island source selects Supreme Court materials exclusively.
- Evidence: The same public endpoint returned 2,464 distinct Superior Court PDF URLs over five pages. The bounded 2025–26 query returned the same 182 URLs as the unbounded listing for those years.
- Scope: The affected class includes all published Superior Court opinions, decisions and published orders dated in the current and previous year. Supreme Court opinions and administrative orders are counterexamples. Seventy-three older or undated records have no register date, and 27 archive rows lack a docket number. This feed does not adjudicate older source metadata, administrative orders or unpublished docket activity.
- Fix strategy: Enforce the source invariant that court identity, disposition type and publisher date agree for every row and that all pages reconcile to the source-reported count. Use the documented stable document sort. Require page conservation, a recognized official PDF URL and complete metadata for each admitted row.
- Regression test: The EX131 unit tests in `tests/local/test_risuperct.py` exercise pagination, changed counts, duplicate URLs, wrong court or type, and incomplete metadata. The EX131 replay matches all 182 exact recent register URLs, dates and normalized docket numbers.
- Blast radius: The separate Superior Court adapter extends the native nightly source list. Remove it from the deployed pin to roll back. Existing opinion originals stay available under the native checkpoint.
