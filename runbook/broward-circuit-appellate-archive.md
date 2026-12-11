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

## Review of filing dates and editions

Native-Code-First Review:
- Need: Recover decisions held because the catalogue publication date differs from the filed date or PDF extraction splits the filing stamp.
- Search: Checked the protected correction reader in `juriscraper/lib/utils.py`, its Carbon implementation in `juriscraper/opinions/united_states/state/pactcomplcarbon.py`, and the installed Doctor extraction endpoint and native writer on EX131.
- Native option: Reuse the existing correction reader, source transport, full-page extraction, storage and checkpoint pipeline.
- Gap: Broward uses publication dates in the catalogue and places the filed date in the PDF. Extracted court headings and month or day digits can contain embedded whitespace or a line hyphen.
- Decision: Extend the existing original qualifier to normalize those filing-stamp layouts and use checksum-bound corrections for documented date conflicts.
- Duplication check: The scheduler, storage, duplicate matching and indexing remain in the existing native pipeline.

Root-Cause Review:
- Symptom: The first sweep held nine Broward originals for date or edition identity.
- Root cause: The source catalogue date sometimes described a different publication event. The normal parser also missed filing stamps with split characters.
- Evidence: The exact archived PDF digests and the court's e-file stamps bind eight orders to verified filing dates. The November 21, 2024 amended order expressly withdraws the August 22 order in the same docket.
- Scope: The affected class is public Broward appellate orders bound to the listed URL, docket and original bytes. Changed editions, unverifiable dates, privacy holds and withdrawn opinions continue to require review.
- Fix strategy: Extend the source-level date and court-heading parser. For a date conflict, bind the override to the verified catalogue docket, date and original SHA-256. Hold the expressly withdrawn edition from public search.
- Regression test: `tests/local/test_broward_appellate_archive.py` covers normalized dates, malformed timestamps, different dockets, changed PDF digests and withdrawn records. The EX131 replay verifies all 137 catalogue entries and binds the eight eligible originals.
- Blast radius: One already registered source and its correction evidence. Rollback restores the previous scraper pin and preserves existing public records and native checkpoints.

## Reviewed reading copies

Native-Code-First Review:
- Need: Admit ten catalogued orders with driver identifiers while retaining the complete court opinion and a verifiable publisher identity.
- Search: Reviewed `PublisherOriginalSite.download_content`, `read_catalogue_correction_packet` in `juriscraper/lib/utils.py`, the protected Lehigh receipt reader, the native EX131 opinion writer, and installed Doctor extraction. Checked PDF redaction in installed Library tooling and verified its handling of image layers on EX131.
- Native option: Reuse the publisher download and correction packet, existing opinion qualifier, original PDF writer, and native index and checkpoints. Use a published PDF redaction library for offline qualification.
- Gap: No native source hook provides an approved reading copy bound to the publisher edition. Redacting selectable text alone can leave the same identifier visible in the embedded image.
- Decision: Extend this adapter to accept a protected, digest-bound reading copy after revalidating the live original. Keep redaction and original custody offline.
- Duplication check: No second crawler, production redaction service, index writer, or search route.

Root-Cause Review:
- Symptom: The source's privacy rule held ten public rulings for driver's license numbers.
- Root cause: The court PDF text layers and rendered content, including embedded images, contain the identifiers. The existing intake path stores the downloaded bytes.
- Evidence: EX131 qualified all ten copies. Page counts, normalized nonidentifier text, pixels outside redaction boxes, decoded reachable PDF objects, and independent Poppler extracts and rendered views were checked against the exact original digests.
- Scope: The affected class is the ten specifically reviewed public Broward originals. Unreviewed PDFs, including changed editions and the withdrawn order, retain the existing identity and privacy holds.
- Fix strategy: Bind the source URL and verified docket and date to the original and redacted SHA-256. Reject missing, unsafe, or different reading copies before the native writer. Preserve untouched originals offline and continue to check the full reading copy through Doctor.
- Regression test: The Broward source tests cover descriptor integrity, the successful selection path, and failures for missing, replaced or changed original or reading-copy bytes. The EX131 replay verifies the full catalogue and validates the exact ten reading copies.
- Blast radius: One existing source and the reviewed cohort. Keep the prior overlay for rollback and use the existing resumable native checkpoint for indexing.

## Withdrawn edition accounting

Native-Code-First Review:
- Need: Reconcile an expressly withdrawn Broward edition without marking the court's completed source sweep as failed.
- Search: Checked the Broward adapter's reviewed correction reader and download flow, `PublisherOriginalSite.download_content`, and `parse_and_scrape_site` in the installed native engine.
- Native option: The existing transport enforces publisher access and checks the bytes against the reviewed correction packet. The native command already fails on unresolved holds.
- Gap: The Broward adapter counted one reviewed withdrawal as an unresolved original on every sweep.
- Decision: Reconcile a withdrawn catalogue row only after the docket, date, and current publisher PDF match the recorded edition. Changed and unverifiable originals remain unresolved.
- Duplication check: The existing download and hash verification perform the comparison. No new scheduler, publication state, or global failure-handling path.

Root-Cause Review:
- Symptom: The Broward sweep wrote all ten newly eligible decisions but exited with a failure for the publisher-withdrawn edition.
- Root cause: The adapter reported both the known disposition and unknown originals through the same blocking count.
- Evidence: EX131 logged ten approved reading-copy writes and exactly one remaining publisher row held. The cited amended order expressly withdraws the earlier edition and the correction packet binds it to that edition.
- Scope: The affected class is checksum-reviewed withdrawals in the public Broward register. A matching URL with changed bytes, unrelated dockets, and unexpected dates still cause an unresolved hold.
- Fix strategy: Account for exact withdrawals separately after native publisher fetch and digest verification. Keep them excluded from ingestion and count all other unresolved records normally.
- Regression test: The Broward unit tests check matching and changed bytes, revised catalogue dates, and different dockets. The complete saved catalogue replay verifies the archived withdrawal against its original bytes.
- Blast radius: One source adapter. Existing records and later scheduled source processing retain their native checkpoints.
