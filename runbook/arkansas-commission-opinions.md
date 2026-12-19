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

### December 19 public source identity recovery

The installed prior reviewed module SHA-256 is `8c3185213f4aa81624bd0441c9c287bb0fa0e34ed5081d52a25937d228b70c49` (see the installed native manifest for the exact hash). The source work includes the active filing-date spacing normalization and the new verified source identity corrections. Two exact public originals independently establish the need. One prints a month with a single omitted letter, with matching official register date and dated source filename. Another prints the exact issuing authority without a space after the possessive apostrophe. A third contains a conflicting claim header on every continuation page and remains held.

Native-Code-First Review:
- Need: admit official Commission decisions where the source identity is corroborated despite narrowly proven source typographical differences.
- Search: `juriscraper/opinions/united_states/state/arkworkcompcom.py`, existing `filed_date`, `identify_publisher_document`, `publisher_filing_matches`, `tests/local/test_arkansas_commission_opinions.py`, the installed native Juriscraper package and native Doctor extraction APIs.
- Native option: extend the existing source filing-date parser and exact issuer qualification in the native module; Python standard library `datetime`, `re`, and URL parser already supply the necessary capabilities.
- Gap: a single omitted month letter or missing apostrophe whitespace causes otherwise verified Commission originals to be rejected before exact claim, register date and document checks.
- Decision: retain ordinary date parsing and accept a single-letter omission only when unambiguous against all months and the official listed numeric date and publisher filename concur. Permit missing whitespace in the exact issuing authority phrase. All docket, claimant and continuation-page identity checks remain in the native qualifier.
- Duplication check: only the existing native source parser is extended; no separate scraper, download, checker or ingestion pipeline is introduced.

Root-Cause Review:
- Symptom: qualified public Commission decisions were rejected and remained in the bounded missing-original backlog after every native selection was exercised.
- Root cause: the source qualification invariant assumed perfect month spelling and an exact apostrophe spacing despite independent official publisher identity and date corroboration.
- Evidence: `juriscraper/opinions/united_states/state/arkworkcompcom.py`, actual EX131 public publisher source and isolated native Doctor extraction at `/var/tmp/litigus-arkansas-physical-identity-dec19.m3XZNafi/source-ledger.json`. Exact ordinary and physical extraction from two publisher originals qualifies after the narrow fix; the contradictory continuation header remains rejected.
- Scope: a one-letter-omitted month uniquely identifies the official register month with exact numeric date and dated publisher filename, and the exact issuing authority phrase can omit apostrophe whitespace. Wrong dates, names, claim numbers, ambiguous months and conflicting continuation headers still fail.
- Fix strategy: source-level correction to the native filing date and issuer qualification functions, reusing the existing source identity and document completeness invariant.
- Regression test: `tests/local/test_arkansas_commission_opinions.py` covers the positive source class, mismatched date/name/claim and missing filename corroboration, plus continuation header conflict. Isolated EX131 41 tests passed, and actual source ordinary/physical replay passed the two qualified documents while preserving the third hold.
- Blast radius: Commission native source qualification only. No changes to publisher request pacing, native indexes, access flags, watermark promotion or sealed source holds.
