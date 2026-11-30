# Rhode Island Superior Court caption identity

Native-Code-First Review:
- Need: Prevent a register entry from assigning unrelated parties to a signed Rhode Island Superior Court PDF.
- Search: Checked juriscraper/AbstractSite.py, juriscraper/lib/microservices_utils.py, the installed parser dependencies, and the native scraper and Doctor handlers. The deployed scraper lacks a PDF parser, and the existing Doctor image uses Poppler.
- Native option: Reuse the source adapter's original download validation and Doctor's existing PDF text extraction service.
- Gap: The register date and docket can agree with the PDF while the listed caption names neither party.
- Decision: Extend the Superior Court adapter at original download and call Doctor before returning a comparable original to native ingestion.
- Duplication check: The source continues to use the native downloader, PDF extractor, opinion writer, and indexer.

Root-Cause Review:
- Symptom: Two indexed Superior Court dispositions displayed unrelated case titles from the official register.
- Root cause: The source contract accepts authoritative registry metadata after docket reconciliation, which leaves the PDF's party names unchecked.
- Evidence: Retained PDF and live record hashes matched for 11-0449.pdf and 19-0445.pdf, while both registry party lists disagreed with the first-page court caption.
- Scope: Affected cases have a first-page adversarial caption with distinctive parties. Shortened single-party titles and indeterminate captions remain eligible.
- Fix strategy: Check the source contract at original download. Extract the existing PDF text through the local native service and reject a strong disagreement before normal and docket-receipt originals reach ingestion.
- Regression test: The EX131 unittest and integration fixture cover both downloader paths, truncated and indeterminate captions, extraction errors, and sealed public PDFs.
- Blast radius: Rhode Island Superior Court admission only. Matching originals are returned byte for byte and existing extraction and checkpoint machinery remains authoritative.
