# Rhode Island District Court public decisions

Native-Code-First Review:
- Need: Include the state District Court's published decisions in the regular judicial-source intake and keep the distinct federal and Superior Court identities.
- Search: Checked juriscraper/opinions/united_states/state/risuperct.py, juriscraper/lib/microservices_utils.py, native scraper inventory, and the installed Doctor dependency for text and OCR.
- Native option: Reuse the Rhode Island register pagination and strict PDF downloader, Doctor text and OCR, and native per-original ingest checkpoints.
- Gap: The state District Court lacks a registered Court and scraper. Its signed caption has separate docket labels, including consolidated and continued dockets, and its register can misstate the entered date.
- Decision: Extend the existing Rhode Island register adapter with the District filter and a signed District caption admission check. Reuse the native text and OCR service for the same PDF bytes.
- Duplication check: The adapter shares listing fetch and conservation, original retrieval and PDF validation, and native opinion and index writes with existing code.

Root-Cause Review:
- Symptom: The national inventory omitted the state District Court despite an official register holding recent and historical public decisions.
- Root cause: The source contract lacked a state Court identity and a District register adapter, so native source discovery could not enumerate the filings.
- Evidence: Two conserved official register pages list 761 unique PDF URLs, with 80 dated 2025 or 2026. The native registry query found the federal and Superior courts but no state District Court. The signed District PDFs demonstrate two docket year formats, consolidated captions, and a signed entry date that differs from the listing.
- Scope: The active District source reads the ordinary two-year publisher window, including distinct case dockets within consolidated orders. Historical recovery, source misbindings and any PDF that fails original corroboration remain separately accountable.
- Fix strategy: Add the state identity in the native registry and extend the shared Rhode Island source boundary to check the signed District heading and all reported dockets. Verify a known differing filing date against the entered order and the exact reviewed PDF digest.
- Regression test: The District and Superior unit suites, isolated Doctor replay of all 80 recent originals, and the negative court, docket and date fixtures run on EX131.
- Blast radius: The new source uses its own ID. Existing Superior behavior keeps its original media and caption rules. Activation requires the companion native court registry pin and should use the normal scheduled source and corpus checks.
