# Shared publisher originals

Native-Code-First Review:
- Need: Keep both HTML opinions and original PDFs usable through the installed nightly register.
- Search: Compared juriscraper/PublisherOriginalSite.py at 0a17d27d and 43d4dbe5, the Connecticut article adapter, the Florida archive callers and the complete installed module inventory.
- Native option: Reuse the existing Connecticut media-aware download and Florida page extraction methods in the shared transport.
- Gap: A PDF-only version of the transport replaced the media-aware version when the Florida archive added page extraction.
- Decision: Extend the current source with the reviewed publisher document path and media dispatch functions from 0a17d27d. Retain PDF recognition and extraction unchanged.
- Duplication check: Both formats use one native request path with the same publisher permissions, pacing, response bounds and no-index checks.

Root-Cause Review:
- Symptom: The Connecticut Board register is present but fails before resolving any original.
- Root cause: The shared source contract reverted to requiring pdf_path even for a publisher using publisher_document_path and HTML.
- Evidence: The EX131 read-only path check raised AttributeError at archive_contains_url. The previous and active source differ in PublisherOriginalSite.py even with the same register entries.
- Scope: This affects HTML publishers and potential future mixed releases. The PDF path and malformed responses are counterexamples that must retain their checks.
- Fix strategy: Compose both source contracts in the common adapter and use the declared media type for both request and response validation.
- Regression test: Exercise HTML path restrictions, content negotiation, wrong media, no-index and invalid PDF bytes with mock transport. Rehearse the installed register with real retained Connecticut articles alongside Florida archive tests on EX131.
- Blast radius: Restore the prior overlay binding to revert. Keep the complete source registry, controller, court flags, checkpoints and database unchanged during promotion.
