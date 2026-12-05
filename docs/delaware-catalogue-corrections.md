# Verified Delaware Superior catalogue corrections

Native-Code-First Review:
- Need: Ingest public signed Superior Court decisions whose authentic document and public catalogue disagree on the docket or decision date.
- Search: Reviewed `delpublicregister.Site._parse_page`, `delsuperct.Site` and `original_matches`, the native archive checkpoint, and the exact public-edition receipts in the source engine's opinion controller.
- Native option: Reuse the publisher adapter, public-original download rules, and the downstream native docket, date, privacy, storage, extraction and indexing checks.
- Gap: A conflict in the register prevents an independently verified PDF from reaching those checks with the correct case metadata.
- Decision: Read a bounded, operator-reviewed evidence file containing both publisher identities and the original's SHA-256. Recheck the listing and PDF bytes before the native checkpoint sees any corrected fields.
- Duplication check: The existing adapter remains the only writer route. The evidence file introduces no inference by caption alone, alternative scraping path or new index.

Root-Cause Review:
- Symptom: The public index lists court-authored decisions that the nightly adapter holds because the official PDF prints a different docket or decision date.
- Root cause: The catalogue supplies date and docket metadata to the pre-write identity gate. Publisher catalogue errors therefore break the exact identity invariant even when the unchanged official PDF independently establishes the correct identity.
- Evidence: A July 31 memorandum and two dated civil decisions expose inconsistent catalogue docket or day values. The exact official covers, native corpus preflight and publisher digest receipts bind each case.
- Scope: Public Superior Court originals with independently reviewed catalogue and PDF identities. Unreviewed conflicts, changed files, and restrictions continue to hold. Other catalogue entries continue processing when an exact receipt becomes stale.
- Fix strategy: Verify the current catalogue tuple and publisher bytes before replacing date or docket fields. The normal pre-write signed-cover and native docket checks still apply.
- Regression test: Test exact application, a changed PDF or caption, a publisher restriction, and malformed or writable evidence. Replay exact court originals and verify native search and reader after scoped intake.
- Blast radius: Reviewed public catalogue discrepancies only. Rollback removes the evidence setting and restores the earlier adapter pin under both writer locks. Existing provider checkpoints, vectors and sealed editions use the same paths.
