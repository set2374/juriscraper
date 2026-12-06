Native-Code-First Review:
- Need: Follow the full public business-opinion catalogue in the existing native source runtime.
- Search: Checked the official search page client, `juriscraper/opinions/united_states/state/mich.py`, `juriscraper/PublisherOriginalSite.py`, `juriscraper/AbstractSite.py` with the HTTPX dependency declared in `pyproject.toml`, and the deployed source engine's `cl/scrapers/management/commands/cl_scrape_opinions.py`.
- Native option: Native robots-aware HTTP, publication classification, registry IDs, and document intake.
- Gap: The existing Michigan paths cover appellate opinions. Court filters in the business register omit a record, and one document has both a nonstandard circuit filename and missing catalogue docket.
- Decision: Extend the native publisher source class for the statewide JSON catalogue. Retain every listed row, the publisher archive URL and the candidate circuit for subsequent PDF qualification.
- Duplication check: Reuse native transport. Add neither a separate polling service nor an opinion writer.

Root-Cause Review:
- Symptom: Nineteen verified missing originals across four circuits were repaired manually, and the recurring sweep has no statewide business-court source.
- Root cause: The source is a different public indexed collection with fixed pagination. Every available court facet selected still omits a listed row.
- Evidence: The December 6 source receipt showed 4,620 rows unfiltered and 4,619 with all 17 choices. The exact originals show court, date and docket can require independent confirmation.
- Scope: The affected class includes all pages of the public statewide business-opinion catalogue, including untagged rows and same-day orders. The scope excludes other Michigan court inventories and does not file opinions with missing or contradictory identity.
- Fix strategy: Enumerate the unfiltered catalogue, verify page identity, cardinality and ordering, retain source data for qualification, and detect changes while paging.
- Regression test: The `tests/local/test_michigan_business_catalogue.py` regression tests cover uncategorized rows, page drift, malformed responses, distinct same-day originals and unsafe paths. Run them on EX131 and replay captured public catalogue pages there.
- Blast radius: External source fork adapter only. New scheduling and circuit assignment require separate activation evidence. Provider and native-vector state are outside the discovery path.

The live JSON returns `hasMoreResults: false` even on page 1 of 578. The public results component uses `totalPages` and `currentPage` for pagination. Validate those fields with the page size, row count, and statewide total.

The live scan repeated identical rows across pages 20 and 21 and pages 35 and 36. Each repeat sits at a page boundary within one decision date. The source's `Oldest` sort exposes other members of the same judicial date group. For each affected date, reconcile the repeated rows against the reverse ordering and require the group to have the reported number of distinct catalogue rows. Preserve records with a shared URL and different docket information. Reject a snapshot if a duplicated date group cannot be conserved.
