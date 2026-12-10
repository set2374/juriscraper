# Michigan state caption with spaced letters

Native-Code-First Review:
- Need: recognise the issuing state when the PDF text layer inserts whitespace inside a standalone caption line.
- Search: inspected `juriscraper/opinions/united_states/state/michigan_business_identity.py`, `tests/local/test_michigan_business_identity.py`, `pyproject.toml` and the installed extractor's exact layout output.
- Native option: extend the existing `court_from_header` state gate and reuse the unambiguous circuit, docket and filing-date checks.
- Gap: extracted Ottawa originals contain a standalone state caption with white space between letters, followed by express county and numbered circuit evidence.
- Decision: extend the existing parser to recognise the exact state heading on its own top-caption line after stripping whitespace. Keep the downstream native checks.
- Duplication check: the change feeds the existing court resolver and does not add a PDF, case, or edition intake path.

Root-Cause Review:
- Symptom: two Ottawa Business Court originals from the public catalogue were held as unmatched courts.
- Root cause: the first-page text layer split letters within the standalone state heading. The state gate returned before it parsed the explicit original circuit and county evidence.
- Evidence: `venue-hold-diagnostic.json` and both archived originals show one docket, the 20th Circuit and Ottawa County. The filing stamps establish August 24 and August 20, 2026, respectively.
- Scope: exact letter-spaced state captions at the top of the first page. Foreign states, prose mentioning Michigan, other issuers, conflicted circuit evidence and damaged characters remain held.
- Fix strategy: normalize only whitespace in the bounded caption line while preserving the existing exact docket, heading, date and issuing-court invariants.
- Regression test: the unit test exercises split lettering plus foreign-state, venue, prose and conflict counterexamples. Compare old and new results across captured public originals on EX131 before activation.
- Blast radius: one covered verifier module, with no change to scraper routes, scope, privacy, or watermarks. Restore the previous pinned overlay to roll back.

The source file is maintained in the separate public scraper fork. Activate it only with the corresponding source link, immutable EX131 evidence, and the existing locked systemd overlay procedure.
