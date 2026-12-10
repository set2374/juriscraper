# Arkansas Workers’ Compensation Commission opinions

Native-Code-First Review:
- Need: discover and qualify the official ALJ and Full Commission opinions on each sweep.
- Search: inspected juriscraper/PublisherOriginalSite.py and the installed upstream worker at cl/scrapers/management/commands/cl_scrape_opinions.py, including its linked-original intake and checkpoint.
- Native option: extend the installed Juriscraper publisher adapter, using the existing transport, document extraction, OCR, docket reconciliation, and native storage.
- Gap: no registered adapter reads the Commission’s two official catalogues or checks their filing labels against original covers.
- Decision: extend the shared publisher adapter for both catalogues. Keep existing privacy and checkpoint rules in force.
- Duplication check: the adapter adds catalogue and cover parsing only. Existing transport and Library ingestion remain authoritative.

Root Cause Review:
- Symptom: the active Arkansas Commission court had zero production opinions and two public catalogues absent from the sweep.
- Root cause: the source engine had no adapter for these Commission opinions.
- Evidence: 373 dated catalogue rows for 2026 before URL deduplication, seven original PDFs ingested and verified byte-for-byte, and two December conflicts where the official cover dates differ from the catalogue dates.
- Scope: the affected class includes all official PDFs linked by the ALJ and Full Commission catalogues, including joint claim numbers. A counterexample is a listing whose original names another issuing body, gives a conflicting date, or uses an unrelated origin.
- Fix strategy: apply the identity invariant at the publisher source. Compare the original and register on court, claim numbers, filing date, and claimant before the engine’s linked-original reconciliation. Retain one stable identity for a joint claim set and report a conflicting URL without dropping unrelated URLs. Use the engine’s existing SHA-256 checkpoint witness for the seven already verified official originals.
- Regression test: the fixture and unit test in tests/local/test_arkansas_commission_opinions.py cover the row layouts, shared-claim orders, roster/date conflicts, wrong captions, unofficial links, and explicit unpublished designation.
- Blast radius: the two new modules only. The existing linked-original checkpoint currently recognizes a narrower source and publication status than the verified pilot, so the adapter requires a separately verified native checkpoint change before activation.
