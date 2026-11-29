# Reconcile the complete Louisiana Fifth Circuit Latest Decisions panel

Reuse Review:
- Need: retry an older public decision on a bounded panel even when newer originals already exist.
- Search: native Louisiana Fifth Circuit parser, native duplicate checker, and native published-original controller used for Delaware, Rhode Island, and Massachusetts.
- Native option: the existing full-crawl opt-in checks every publisher row and retains the existing content-hash duplicate check.
- Gap: the current adapter does not opt in to the native full crawl. The source controller treats a duplicate followed by an earlier date as enough evidence to stop and can then save that panel hash.
- Decision: enable the native full crawl on the bounded Latest Decisions adapter. Production preflight found 45 existing opinions across 25 covered publisher URLs and missing stored file paths for five provider rows. The strict unique-original checkpoint rejects that shape. Exact publisher PDF digests matched at least one existing intended opinion for each covered URL.
- Duplication check: no secondary adapter, endpoint, download loop, extraction job, or citation provider is introduced.

Root-Cause Review:
- Symptom: the November 28 sweep appeared successful with 26 rows even though one current opinion remained missing from the Library.
- Root cause: an invalid PDF response first prevented intake. Later duplicate detection stopped before the missing older day, and the unchanged-hash shortcut hid the partially processed panel.
- Evidence: November 24 production journal shows the source PDF returning HTML; November 25 and 26 journals stop after newer duplicate dates; November 28 aborts by hash. The exact 26 current official publisher rows were reconciled with production. The only absent original has now returned verifiable PDF content.
- Scope: all published decision documents in the bounded homepage panel, including writ dispositions and opinions. Historical search, court identity, and the source-protected search form are outside this change.
- Fix strategy: use the native all-row flag. Keep normal content-digest deduplication and invalid-document reporting.
- Regression test: exercise the exact native controller on EX131 with synthetic earlier missing and later duplicate rows, and parse the full captured 26-document panel with the candidate adapter.
- Blast radius: one existing adapter over its bounded homepage list; the court's public panel is bounded to the last 14 days. A full crawl checks original bytes on each sweep. Revert the dependency pin to restore prior scraper behavior.
