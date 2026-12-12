# Arkansas Commission original review holds

Native-Code-First Review:
- Need: Carry documented review exceptions into each native run before a PDF can enter the importer.
- Search: Inspected PublisherOriginalSite, both Commission sites, the existing pilot receipt mapping, the Lehigh duplicate receipt logic, native work selection, stored-original checkpoints and the supervised Arkansas qualification routine.
- Native option: Use the shared registry parser, existing publisher_original_hold_count, native checkpoint matcher and InvalidDocumentError. Keep reviewed document identities in the same versioned adapter as the pilot digests.
- Gap: The register and cover can agree while another page or later order contradicts them. The dated review export is external to the automatic path. A retry can admit a known exception.
- Decision: Include an immutable snapshot of reviewed upload paths by reason. Keep every parseable row in the census and remove held paths from native work selection before the download limit. Reject direct document qualification and checkpoint credit for the same paths. Refresh this data from the current review export when decisions are resolved or added.
- Duplication check: No new intake, scheduler, writer, state store or classifier. The two registers share the existing source adapter.

Root-Cause Review:
- Symptom: Six originals on the review list passed automatic document checks. Four more passed offline. Repeated rejection also consumes the rotating download allowance.
- Root cause: A manual review decision never reached the register's work queue. Cover text alone cannot resolve amended editions, a given name standing in for a surname, conflicting page headers or catalogue dates.
- Evidence: The December 12 production review export has SHA-256 417e6345524e7bb9123a695c6d31107e980892e8c9006958a034be3c04f4e5e2. Both previous builds accepted ten of seventeen offline documents. Twelve additional rows were rejected live. The Full Commission January 9, 2024 original whose SHA-256 is 078c02e0538491bd156157bd64c91ec18cd807187335780bd2ff7315d9ebd34e has a separate register and cover surname conflict.
- Scope: The exact reviewed uploads in both registers, including www aliases and equivalent path encoding. Different releases for the same claim stay eligible. Unknown future conflicts still require review. Do not infer corrections from filenames.
- Fix strategy: Apply the review decisions before work selection, during direct qualification and when considering stored originals. Keep the discovery count, report holds explicitly and leave the stored text and index unchanged.
- Regression test: On EX131 use synthetic hold paths, same-claim siblings, both registers and all-held pages. Compare captured registers, exact review decisions, six stored conflicts, remaining document replays, positive controls and the unmodified local test suite.
- Blast radius: Arkansas intake only. Roll back the one-module overlay to the previous native sweep path. This does not withdraw already searchable editions, change a document or change a provider checkpoint.
