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

## Stored docket and original reconciliation

Native-Code-First Review:
- Need: Keep a repeated publisher decision from opening a parallel native docket, and give the original checkpoint a source-specific identity test.
- Search: Read `juriscraper/PublisherOriginalSite.py` at publisher_docket_family, `juriscraper/opinions/united_states/state/michigan_business_identity.py` at printed_dockets and identify_original, and the isolated engine's `cl/scrapers/management/commands/cl_scrape_opinions.py` at published_original_checkpoint and check_archive_docket_edition.
- Native option: Reuse the original checkpoint, court-scoped docket-family lookup, and exact native writer.
- Gap: The native family pattern assumes the same year and serial strings, and the linked checkpoint permits a date difference for publishers whose register gives a different day.
- Decision: Extend Michigan's candidate-family pattern and expose the catalogue's existing verified number keys and exact day to the native checkpoint.
- Duplication check: The broader family is only a conflict search. The engine still owns the docket binding, duplicate check, stored archive digests, privacy and writes.

Root-Cause Review:
- Symptom: Variants in otherwise matching Michigan dockets can escape the native docket-family query, and date or docket drift could receive checkpoint credit at a known URL.
- Root cause: The official catalogue, PDF filenames and printed court captions represent equivalent docket fields with different centuries, padding, delimiters and locals. The generic URL-led checkpoint lacks Michigan's exact-date and documented docket rules.
- Evidence: The Dec. 6 frozen official roster yielded 647 catalogue/filename year-spelling changes, 92 serial-padding changes and court-printed prefixes such as St. Clair's W. Production contains a consolidated Oakland docket with the same two numbers joined differently in the register.
- Scope: The affected class is recognized Michigan docket tokens and consolidated lists within one issuing court. Counterexamples include different years, nonmatching classes, partial serials, contradictory catalogue/filename keys, and ambiguous alternate spellings.
- Fix strategy: Use the existing verified docket-key representation to generate a conservative native candidate search over both database number fields. Preserve the literal original for the writer. Apply exact source-day and complete matching docket-key checks before crediting a stored URL.
- Regression test: The Michigan catalogue tests exercise same-family variants and negative cases. An isolated EX131 PostgreSQL replay tests its actual regex dialect, and the linked publisher tests verify the native checkpoint and existing archive behavior.
- Blast radius: This only applies to the Michigan Business Court adapter when launched through the paired native controller. Ambiguous stored families remain explicit identity holds.

## Docket typography in original captions

Native-Code-First Review:
- Need: Recognize docket numbers in Michigan Business Court PDFs when native text extraction retains the original punctuation or spacing.
- Search: Reviewed the existing publisher docket labels, number keys, and court and date qualification in `michigan_business_identity.py`. Compared those rules with archived title pages and their catalogue records.
- Native option: Extend the existing first-page docket reader and keep the current publisher verification and native docket-family lookup.
- Gap: The source includes em dashes, a Wayne County text rendering of `Case No.1`, and a Muskegon County caption with a space separating the year and number.
- Decision: Extend the existing separator and caption rules. Restrict the space delimiter to labelled first-page docket recognition.
- Duplication check: The existing lookup and writer still receive the same normalized docket form and the same court and filing-date evidence.

Root-Cause Review:
- Symptom: Public Michigan decisions are held even though their printed dockets match the catalogue and publisher filename numerically.
- Root cause: The native label and delimiter expressions omit the three PDF text layouts, so the existing exact-key matcher never sees the matching docket.
- Evidence: The Dec. 6 archived 2026 originals show the patterns in title pages 047, 125 and 262. Before the change, EX131 reproduced each hold with synthetic captions using the same syntax.
- Scope: Michigan Business Court title-page docket text. Unlabelled numbers, different numeric keys, mismatched classes, wrong courts and contradictory dates remain subject to the same qualification.
- Fix strategy: Recognize the documented label and docket delimiters before requiring the existing source agreement. Continue returning the same normalized form for downstream storage.
- Regression test: Check all three layouts, invalid labels, unbound references, numeric mismatches and a missing final class separator. Replay the archived original PDFs against both source revisions.
- Blast radius: Source parsing only. The native checkpoint and production release remain independently controlled by the archive admission workflow.

## Wayne County filing stamps

Native-Code-First Review:
- Need: Read the filing date in the Wayne County clerk's vertical stamp when the normal document text omits it.
- Search: Compared native text extraction, first-page OCR, the signed title pages, and the existing linked-publisher checkpoint.
- Native option: Reuse the source engine's linked-publisher intake and Doctor's existing single-page bitonal conversion and OCR.
- Gap: The normal text output can break the rotated stamp across characters and lines even when it extracts the rest of the order.
- Decision: Allow a bounded page-one OCR retry after the native text independently binds the circuit and docket. Interpret just the observed leading Wayne stamp layouts.
- Duplication check: The original PDF, body-text extraction, privacy handling, native docket binding and checkpoint remain in the existing writer.

Root-Cause Review:
- Symptom: Wayne Circuit orders with dates in readable filing stamps remain pending in the nightly catalogue.
- Root cause: The ordinary extraction treats the date as rotated marginal text. Other text in the order prevents the empty-document OCR branch from running.
- Evidence: The December 6 archived replay includes visually verified docket, clerk and time in the stamp, a nearby date that conflicts with the catalogue, and OCR outputs with incomplete labels.
- Scope: Michigan's Wayne Circuit originals with matched title-page identity. Require the same complete docket and catalogue date in a recognized clerk stamp.
- Fix strategy: Mark the missing-date result as eligible for source-specific OCR. Preserve the original native text for the title-page identity check. Accept the OCR evidence only after the same source adapter verifies the issuer, exact day, time and docket.
- Regression test: Check both stamp line orders and reject a conflicting date, wrong issuer, wrong docket, invalid clock time and a body reference.
- Blast radius: The configured Wayne source only. Existing filings continue to use matching native archival checkpoints.
