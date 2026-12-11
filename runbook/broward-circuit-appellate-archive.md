# Broward circuit appellate archive

Native-Code-First Review:
- Need: Discover and ingest Broward Circuit appellate decisions on each scheduled sweep.
- Search: Reviewed `juriscraper/PublisherOriginalSite.py`, `juriscraper/OpinionSiteLinear.py`, `juriscraper/opinions/united_states/state/flacirct11mia.py`, and `juriscraper/opinions/united_states/state/delsuperct.py`. Checked dependencies in `pyproject.toml` and the installed Doctor extraction endpoint in `/code/doctor/views.py` on EX131.
- Native option: Reuse the protected publisher transport, Doctor PDF extraction, and the engine's original writer and checkpoints.
- Gap: The publisher's initial HTML has year folders. The browser retrieves the complete decision table only when a reader selects a folder.
- Decision: Extend the existing publisher archive adapter with the public year-folder request and PDF identity checks before invoking the native writer.
- Duplication check: The adapter uses the existing opinion pipeline for term extraction, storage, indexing, duplicate handling, and restart recovery.

Root-Cause Review:
- Symptom: The Library had no Broward circuit decisions after 1982 while the official archive had 137 entries across 2021 through 2026.
- Root cause: The Broward adapter and its entry in the native state module registry were absent from the sweep. The publisher's annual document tables require the same read request used by the public browser interface.
- Evidence: EX131 captured 137 live publication links across six annual tables and replayed the full catalogue. Original checks verified 23 decisions from 2025 and 13 from 2026. Two 2026 files contained personal license identifiers.
- Scope: The affected class is Broward circuit appellate opinions linked from the public annual archive. The checks cover every listed year and distinguish inaccessible, incomplete, ambiguous, and restricted records.
- Fix strategy: Register the public source through the native state module list, extend the archive parser, and apply the existing original-verification invariant to court heading, docket, filing stamp, and page extraction. The archive provides no precedential designation.
- Regression test: `tests/local/test_broward_appellate_archive.py` covers formatted and compact dockets, mismatched case metadata, private identifiers, denial, and partial tables. The EX131 replay fixture exercises six annual responses and published originals from 2025 and 2026.
- Blast radius: This adds one source for Broward Circuit. The previous active scraper pin remains the rollback point. Scheduled activation requires verification against the deployed court and existing intake checkpoints.
