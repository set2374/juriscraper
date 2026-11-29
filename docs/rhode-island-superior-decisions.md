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

The register docket and PDF filename carry independent publisher identifiers.
Compare normalized docket identities before admitting a row. The filename can
carry one of a consolidated decision's docket numbers. If the identifiers
disagree, the source refuses to proceed unless a reviewed receipt ties the
reported value and the corrected caption docket to the exact original bytes.
A changed original invalidates the receipt.

The register's September 15, 2026 entry for
[Superior-PM-2023-0017.pdf](https://www.courts.ri.gov/Decisions/Superior-PM-2023-0017.pdf)
lists PM-2003-0017. The signed PDF caption and the publisher's case
identification page both state PM-2023-00017. The receipt resolves this
disagreement only for the SHA-256 of the reviewed PDF. EX131 proved that a
synthetic unreviewed mismatch and changed PDF bytes fail closed. The replay of
the complete recent register matches all 182 normalized identities with the
documented correction.

The 182 published PDFs have distinct SHA-256 values. Two different September 24
documents share docket WC-2021-0311 and the same date. The originals address
different motions and have separate publisher URLs. Keep both.
