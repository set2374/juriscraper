# Massachusetts single-justice decisions

The Supreme Judicial Court clerk publishes a separate [public final-decision register](https://sjcsinglejusticearchive.com/). The source module consumes its standard GET search form, checks the publisher's total and numbered pages, and preserves every distinct document identity. Exact display labels and decision dates are kept with the records. The court's name and docket remain those of the Massachusetts Supreme Judicial Court.

The catalog uses zero padding, abbreviated years, stray spaces, and letters in numeric fields. The adapter normalizes the supported docket syntax. Five entries with truncated docket numbers or conflicting years use exact original-document proofs. The proofs bind the original catalog fields and complete PDF digest. Two dates that precede their docket year match the signed PDFs and are retained as shown. One archive date differs from the year on the signed original, which controls. New inconsistencies stop the source run for review.

On EX131, the native downloader and parser replayed all 55 publisher pages and retained 5,403 distinct document identities covering 5,386 docket numbers. They verified the five original-document digests and downloaded a real PDF that the publisher labels as `text`. Fixtures also reject external destinations, missing results, conflicting dates and non-PDF bodies. The module is in the native state source list. The production Library release must pin the compatible native checkpoint controller before activation. A native backscrape with explicit dates supplies a bounded canary. The ordinary nightly source reads all catalog pages.

Native-Code-First Review:
- Need: ingest public final single-justice decisions that are separate from the existing Massachusetts full-bench releases.
- Search: checked native mass.py, massappct.py, state scraper enumeration, OpinionSiteLinear and its downloader, native Court and opinion intake, and the Library's national source inventory.
- Native option: extend the isolated source package with a Massachusetts module using OpinionSiteLinear and the existing Massachusetts Supreme Judicial Court identity. Reuse native docket, PDF extraction, citation, indexing, and coverage paths.
- Gap: the native package has no adapter for the clerk's separate, paginated final decision inventory.
- Decision: extend the native OpinionSiteLinear source package with the archive adapter. Require an exact, complete publisher enumeration and retain the native PDF and docket handling. Stage original ingestion independently from the catalog audit.
- Duplication check: the full-bench site and clerk register publish distinct decision sets. No Library-side scraper or independent ingestion system is needed.

Root-Cause Review:
- Symptom: a public clerk archive lists 5,403 decisions, while production has no Massachusetts docket beginning SJ- and none of the ten newest sampled docket numbers.
- Root cause: the source routing has no adapter for the clerk's archive. The native Massachusetts source consumes the Reporter of Decisions' full-bench releases, which omit the entire single-justice publication class.
- Evidence: live GET evidence for the central register, exact publisher page 2 and last page, an official PDF bearing the first docket, and an exact production docket query.
- Scope: the affected class is the clerk's publicly released final single-justice decisions. The full-bench path and impounded cases are unaffected. Several decisions within one docket can have different official document identities.
- Fix strategy: add the missing source through the native adapter and preserve distinct publisher identities plus docket, author and decision date. Verify catalog and PDF content before admitting data.
- Regression test: test real archived pages and count conservation, duplicate dockets with distinct documents, broken pagination, identity mismatch, and mislabeled HTML versus genuine PDFs on EX131.
- Blast radius: separate source module for the existing SJC identity, with a versioned rollback and no provider checkpoint or LitigusAI change.
