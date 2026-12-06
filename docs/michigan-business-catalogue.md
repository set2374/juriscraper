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

## Publisher identity

Native-Code-First Review:
- Need: Bind each business decision to its correct circuit, docket, and operative date before entering the native docket and opinion writer.
- Search: Inspected the deployed source engine's cl/scrapers/management/commands/cl_scrape_opinions.py and the existing source patterns in juriscraper/opinions/united_states/state/pactcomplcarbon.py and juriscraper/opinions/united_states/state/delsuperct.py. Verified the native HTTPX dependency in pyproject.toml and installed document extraction in the EX131 source-engine container.
- Native option: Reuse the native PublisherOriginalSite transport, document extraction, and publisher identity verification before running the existing native opinion writer.
- Gap: Most Michigan archive links omit the catalogue docket. Publisher filename layouts vary and some reused paths are filed under another area of the same website.
- Decision: Extend the catalogue adapter’s identity evidence with the recognized publisher filename variants and a source-specific title-page and signature check.
- Duplication check: For Michigan only, interpret the court’s actual published roster and PDF headings. Reuse the native engine for exact document extraction, durable checkpoints, and corpus writes.

Root-Cause Review:
- Symptom: 3,563 of the 4,620 distinct catalogue rows have no docket field, and the current intake cannot bind those originals automatically.
- Root cause: The source search interface lists public orders with sparse metadata and court-specific filenames. A date, circuit, or docket string seen in a body paragraph can also refer to another proceeding.
- Evidence: The frozen statewide catalogue and sampled court originals include leading zeros, omitted century, several circuit-prefix spellings, and conflicting date or related-case notations. The Michigan Supreme Court business-judge assignment order dated March 6, 2025 independently binds numbered circuits to counties.
- Scope: The affected class includes public Michigan Business Court decisions with matching court heading, docket evidence, and an attributable date. The scope excludes inconsistent captions, foreign docket references, draft orders, and ambiguous printed dates.
- Fix strategy: Enforce the source identity contract with a bounded first-page court and case heading and an exact date from a docket stamp, issuance recital, or signed end matter. The filename supplies corroboration when the record omits a docket.
- Regression test: The regression test fixture suite in tests/local/test_michigan_business_identity.py covers filename spellings, surviving case numbers, multiple cases, conflicting courts, mismatched dates, and body-only evidence. Replay live frozen originals on EX131.
- Blast radius: Qualification reads the publisher original and records explicit holds for incomplete evidence. Production application and recurring activation depend on the existing native access and identity checks. Provider state and historical vectors stay outside this path.

The live pilot includes filed Macomb originals with a clerk stamp split across lines, St. Clair title pages with a local docket prefix, and Ingham order titles in a side column. Interpret the evidenced structural formats with the existing document extraction contract. A changed docket serial or a different signed day remains a hold.

Three statewide catalogue links point to PDFs in the same official host's approved forms or appeals asset directories. Keep the alternate directories limited to recognizable circuit and docket filenames and require the same original-specific proof to qualify them. The signature date must appear on the signature line or in the adjacent signature block on the same page.

The exact PDF text replay also shows clerk captions between the filing stamp and time, a three-line Kent received stamp, and Wayne case labels with a printed zero or a split serial. Normalize the labelled serial without allowing body references or correcting a numerical disagreement.

## Native court batches

Native-Code-First Review:
- Need: Route one statewide catalogue snapshot into court-specific native ingestion batches without repeatedly polling the same publisher.
- Search: Checked AbstractSite.parse, OpinionSiteLinear, PublisherOriginalSite, native cl_scrape_opinions.scrape_court and its published_original_checkpoint, and the Carbon County document-identified archive.
- Native option: Populate OpinionSiteLinear cases once per court and let the native parser set the standard fields. Reuse the native original checkpoint and court/document writer.
- Gap: The native controller binds one court at a time and requires unique locators within each publisher checkpoint. The statewide source includes listings with insufficient metadata, which have to remain visible outside the writer's per-court batches.
- Decision: Partition the validated catalogue once, retain explicitly held rows, and bind each known circuit's rows to the existing native source interface. Use exact original-PDF identity for docket and date.
- Duplication check: This adapter does not create its own database writer, archive storage, process scheduler, or resume ledger.

Root-Cause Review:
- Symptom: The unfiltered statewide gather has no court-specific input for the native original checkpoint.
- Root cause: These records come from one publisher query even though native ingestion requires the docket court before running the document qualification path.
- Evidence: The 4,620-row source has multiple numbered circuits, absent circuit or caption hints, and at least one undated entry. Native checkpoint identity is keyed by one original URL.
- Scope: A verified Michigan catalogue snapshot, including unroutable and conflicting listings. Circuit hints are routing evidence only.
- Fix strategy: Retain every source row as a unique candidate or an explicit hold, then pass each homogeneous circuit through OpinionSiteLinear and verify its PDF against the bound circuit and the original listing.
- Regression test: Partition tests require every row be accounted for, exclude conflicting shared URLs, exercise native parsing, and verify that a cross-circuit original cannot enter the writer. Replay the frozen public roster on EX131.
- Blast radius: External source adapter and tests. The existing engine owns publication and checkpoint policy. The sweep must explicitly consume the circuit batches before this source can run nightly.
