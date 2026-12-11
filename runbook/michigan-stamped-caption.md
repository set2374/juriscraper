# Michigan stamped trial decisions

Native-Code-First Review:
- Need: Recover signed opinions whose PDF text layer corrupts an otherwise legible venue or title.
- Search: Examined the current Michigan catalogue, identify_original, court_from_header, printed_dockets, filename_identity and filing_date alongside native page extraction.
- Native option: Reuse the current publisher adapter, county table, court heading and docket parsers, issue-date verification and checkpoint writer.
- Gap: A top-of-page county stamp, labelled case number and independent circuit heading can all agree even when an embedded OCR state line is defective.
- Decision: Extend the existing identity checks for this corroborated layout only. Recognize complete scanned opinion titles and amended decisions within that same layout.
- Duplication check: No new parser service, OCR pipeline, source route, database or separate job. No alteration of extracted text.

Root-Cause Review:
- Symptom: A recent Michigan decision and older decisions were withheld despite readable covers.
- Root cause: Court identification requires an intact or letter-spaced state line. Title recognition assumes an intact first word. Embedded PDF text can distort the letters and segment the words.
- Evidence: The December 11 capture accounted for 4,629 entries with one open original among 49 recent routed entries. Native extraction and independent cover OCR disagree on text glyphs while agreeing on the issuing circuit. The January 23 listing has a distinct issue-date conflict.
- Scope: Require the printed county stamp, standalone matching circuit, unambiguous case number, matching publisher metadata and a bounded state line. A cited court in body text, a missing stamp, an inconsistent docket, proposed language or mismatched date remains insufficient.
- Fix strategy: Use the already extracted page evidence to confirm the court before recognizing the bounded scan layout. Keep signature, date, docket, status and privacy checks.
- Regression test: Replay the four held 2026 originals for that circuit, exact and damaged captions, complete and partial titles, conflicting court and file data, and prior Michigan fixtures on EX131.
- Blast radius: Limited to the Michigan identity module in the isolated source overlay. Restore the previous service binding to revert. Retain original PDFs and all checkpoints.
