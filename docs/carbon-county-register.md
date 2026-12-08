# Carbon County trial-opinion register

Native-Code-First Review:
- Need: Discover every public trial-opinion link in the county register and qualify its unpublished originals.
- Search: Inspected juriscraper/OpinionSiteLinear.py, juriscraper/AbstractSite.py and juriscraper/opinions/united_states/state/delsuperct.py. The installed upstream HTTP and HTML libraries provide site transport and parsing.
- Native option: Use the native site framework, HTTP session, and the source engine's document extraction.
- Gap: The county publishes a shared appellate and trial register without docket identity or consistent dates in its list.
- Decision: Extend the native site framework with a register parser and a verifier for the original caption and signed date.
- Duplication check: The site supplies identity only. The native source engine performs persistence, OCR, indexing, and search.

Root-Cause Review:
- Symptom: Published trial opinions were absent from the scheduled corpus.
- Root cause: The source inventory omitted the county register, and its catalogue contract does not provide docket metadata.
- Evidence: The frozen register includes 463 trial URLs and 78 appellate listings, with 19 trial opinions dated 2026.
- Scope: This source path accepts exact same-origin trial PDFs. Conflicting or undated labels, truncated docket fields, appellate listings, and access refusals remain unqualified.
- Fix strategy: Use the source register for URL identities and require the original court and docket before admission. Preserve retryable failures and stop on publisher refusal.
- Regression test: tests/local/test_carbon_trial_register.py passed five unit tests on EX131, including the full native parse entry point. The frozen-register replay reconciled the 463 authoritative links without requests to the court.
- Blast radius: One source module. The existing sweep and native publication checkpoint remain responsible for run state.

## Caption continuations

The live rehearsal found a plural docket label followed by two docket-only continuation fields. The caption reader retains all complete adjacent docket fields and holds a plural group when OCR cannot establish the full docket identity. A bounded party label after a docket is accepted only when the label contains no additional docket. This accommodates an OCR closing brace without ignoring a second case number.

This adapter extends the previously deployed `81fa2d662aa2aef53eb4e8248bc4a248e94ac819` source package. Its controller and state source registration stay at their reviewed revisions. To install, copy the active combined scraper package, replace only `pactcomplcarbon.py`, and point the native sweep to that copy under the two writer locks. Verify the complete docket sets and dates before enabling the existing trial-court row. To roll back, restore the prior package path and hold the scraper until the docket-identity checks pass.

The nine source tests passed on EX131. Five original court PDFs matched the production docket and filing date, including all three dockets in the continuation sample and both dockets in the OCR sample. The exact source, fixtures, and this installation procedure are available in this commit.

## Amended register labels

Native-Code-First Review:
- Need: Keep publisher-labelled amended opinions in the scheduled catalogue with their typed dates.
- Search: Inspected the date grammar, original-document qualification, linked publication checkpoint, and frozen public register.
- Native option: The existing Carbon adapter and the source engine's stored-original checkpoint already own the register and its verified PDF.
- Gap: The register can add an amendment marker after its date, which the existing date grammar rejects.
- Decision: Accept the observed terminal AMENDED marker and keep the edition in duplicate-label comparison.
- Duplication check: The existing register loop and linked archive verifier remain the only admission paths.

Root-Cause Review:
- Symptom: The court lists an amended Shanfelt decision on June 29, 2022, and the native sweep excludes the URL before it can verify the stored original.
- Root cause: The catalogue date pattern permits a docket annotation and punctuation after the date but has no edition field.
- Evidence: The court catalogue, prothonotary stamp, and appellate opinion establish the June filing. A separate August Shanfelt filing exposes a different gap, where the listed signing date precedes the stamped filing date.
- Scope: A terminal AMENDED marker qualifies the catalogue row. Unknown trailing marks, contradictory labels for the same URL, and unverified original identities remain on hold.
- Fix strategy: Extend the existing catalogue grammar and leave original date, docket, digest, and access checks in place.
- Regression test: Run the real catalogue parse on EX131 against synthetic amended, conflicting-edition and draft labels and the frozen official catalogue.
- Blast radius: The change affects only Carbon catalogue discovery. The rollout compares the deployed native inventory before switching the scraper overlay.

## Verified filing dates

Native-Code-First Review:
- Need: Retain accurately filed decisions when the publisher dates its archive with an incomplete label or the judge's date.
- Search: Inspected the source engine linked checkpoint, existing protected catalogue correction packets, and live Carbon archive evidence.
- Native option: Reuse the protected correction reader and the engine's existing stored-original digest enforcement.
- Gap: The linked archive cannot bind reviewed corrections to their stored and downloaded PDF bytes.
- Decision: Share the protected reader and apply scoped Carbon rows at their exact published label and verified original digest.
- Duplication check: The existing transport, qualification and checkpoint continue to own discovery, source restrictions, storage and publication.

Root-Cause Review:
- Symptom: Three searchable and readable Carbon originals cannot be recognized by the nightly archive checkpoint.
- Root cause: The catalogue omits a day for one original and shows a signing date before the independently verified filing date for two others.
- Evidence: The court original, clerk stamp or signed order and the appellate record independently bind each docket and filing date. The existing checkpoint reproduces the holds.
- Scope: Reviewed public originals bound to an exact URL, displayed label, docket, date and SHA-256. Wrong court headings, restricted text, changed documents and conflicting labels remain held.
- Fix strategy: Recover the archive identity from the protected reviewed packet. Require the same original digest on download and checkpoint reuse.
- Regression test: Exercise exact and changed catalogue labels, changed original bytes, court and access restrictions, and stored byte verification. Re-run Delaware correction coverage against the shared file check.
- Blast radius: Existing source configurations and automatic date rules stay in place wherever they have no matching correction. Roll back the adapter, verified packet and native controller together.
