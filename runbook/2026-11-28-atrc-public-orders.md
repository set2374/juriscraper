# Alien Terrorist Removal Court public orders

Native-Code-First Review:

- Need: Ingest public judicial orders from the court's official docket register.
- Search: Read `juriscraper/opinions/united_states/federal_special/fisc.py`, `juriscraper/AbstractSite.py`, and the installed Juriscraper 4.0.4 package on EX131 at d0bb6415675bf5c05419552266fe2939cfcba505, plus native controller and provider responses.
- Native option: Reuse `OpinionSiteLinear`, the existing async HTTP session, and the native opinion, docket, PDF and OCR pipeline.
- Gap: The Library and upstream provider have no court record or opinion channel for this docket register. Its rows include party submissions as well as judicial orders.
- Decision: Extend the existing federal special-court package with a source adapter for signed judicial opinion and order titles. Archive and test exact title and PDF resolution across page boundaries.
- Duplication check: The existing native scraper controller, docket APIs, PDF extraction and indexing own writes. The source adapter only emits native opinion metadata.

Root-Cause Review:

- Symptom: The national and local production evidence shows no Library holding for this court, even though the official public register contains 17 judicial order PDFs.
- Root cause: The official source is a paginated, mixed court register. The native package omits a court adapter and the source engine lacks its court identity.
- Evidence: The official register and EX131 `atrc-first-party-audit.WaV8pw/decision-proofs.json` conserve 17 distinct PDFs across three register pages. The local court table and provider exact Court and opinion lookups returned no entries.
- Scope: Court-authored public judicial documents for the docket identity class, including several same-day orders. Counterexamples include party motions, notices, exhibits, docket reports and nonpublic material.
- Fix strategy: Extend the source adapter contract to follow the official pager, corroborate signed-document metadata on the unique detail page, and pass the native supported docket, filing date and PDF URL to the existing ingestion pipeline.
- Regression test: The unit tests in `tests/local/test_atrc_orders.py` cover pagination, identity mismatch, same-day siblings and refusal. The archived EX131 HTML fixtures verify exact PDF resolution for each of the 17 current published judicial orders.
- Blast radius: The native source adapter does not create a second court pipeline or alter provider watermarks. Deployment of its court identity and full-text OCR needs a separately reviewed native release.

The native controller enables a full crawl for this bounded register because
every published order can share one case name, and older entries can be posted
out of filing-date order. The adapter preserves verified register metadata
while the native extraction worker continues OCR, citation extraction, and
indexing.
