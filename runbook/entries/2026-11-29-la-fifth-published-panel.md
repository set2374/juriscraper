# Reconcile the complete Louisiana Fifth Circuit Latest Decisions panel

Reuse Review:
- Need: retry an older public decision on a bounded panel even when newer originals already exist.
- Search: native Louisiana Fifth Circuit parser, native duplicate checker, and native published-original controller used for Delaware, Rhode Island, and Massachusetts.
- Native option: the existing full-crawl opt-in checks all publisher rows, and the existing published-original checkpoint holds already matched stored originals.
- Gap: the current adapter opts in to neither native behavior. The source controller treats a duplicate followed by an earlier date as enough evidence to stop and can then save that panel hash.
- Decision: enable both native controls on the existing bounded Latest Decisions adapter. Preserve the normal public homepage, parsing, and original-document transport.
- Duplication check: no secondary adapter, endpoint, download loop, extraction job, or citation provider is introduced.

Root-Cause Review:
- Symptom: the November 28 sweep appeared successful with 26 rows even though one current opinion remained missing from the Library.
- Root cause: an invalid PDF response first prevented intake. Later duplicate detection stopped before the missing older day, and the unchanged-hash shortcut hid the partially processed panel.
- Evidence: November 24 production journal shows the source PDF returning HTML; November 25 and 26 journals stop after newer duplicate dates; November 28 aborts by hash. The exact 26 current official publisher rows were reconciled with production. The only absent original has now returned verifiable PDF content.
- Scope: all published decision documents in the bounded homepage panel, including writ dispositions and opinions. Historical search, court identity, and the source-protected search form are outside this change.
- Fix strategy: use the native all-row and checkpoint flags. Exact matches are skipped with identity checks, missing originals are attempted, and a newly unavailable PDF remains visible as a failure.
- Regression test: exercise the exact native controller on EX131 with synthetic earlier missing and later duplicate rows, and parse the full captured 26-document panel with the candidate adapter.
- Blast radius: one existing adapter over its bounded homepage list; exact checkpoints avoid refetching covered PDFs. Revert the dependency pin to restore prior scraper behavior.
