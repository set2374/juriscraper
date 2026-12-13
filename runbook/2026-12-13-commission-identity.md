# Arkansas Commission identity review

Native-Code-First Review:
- Need: Verify the Commission's own filing date, claim set and repeated page headings before automatic publication.
- Search: Reviewed PublisherOriginalSite, the native linked PDF extractor, both Arkansas sites, their fixtures and the reviewed upload ledger.
- Native option: Continue using the existing register parser, canonical_docket, filed_date, shared identity check and REVIEW_HOLDS.
- Gap: Three primary captions use unrecognized labels. The current check can select a reference from the body and ignores later page identifiers.
- Decision: Extend the shared adapter and the existing path ledger. Examine only standalone running headers on later pages.
- Duplication check: No new extractor, publication path, service, database or checkpoint.

Root-Cause Review:
- Symptom: Three signed orders failed qualification. Two more stored documents had inconsistent running headers despite cover agreement.
- Root cause: Unbounded label searches can match earlier decisions quoted in an order. Flattening all lines drops the page boundary needed to distinguish a running header from a citation.
- Evidence: December 12 saved register and originals G708582, H109553 with H305845 and H200157. The 522-document screen found H4063002 against H406302 and H204953 against H204853, plus two previously reviewed conflicts.
- Scope: Both registers, exact uploads and repeated claim headings. A different order in the same claim, a citation in prose and a header repeating a subset of joint claims are distinct.
- Fix strategy: Use the first filing heading, its preceding claim block and the issuing role. Compare subsequent page identifiers to the verified set. Retain the two conflicting originals for manual review and exclude their URLs from checkpoint credit.
- Regression test: Exercise signed order variants, disputed headers on unlisted paths, conflicting cover data, body references, joint claims and sibling URLs. Replay both saved registers and stored text on EX131 against the previous release.
- Blast radius: One module in the isolated native scraper. Revert the new service path to the preceding overlay if needed. No edits to stored texts, assignments, vectors or watermarks.

## Additional verified captions

- Evidence: Offline comparison against stored originals also found both four-claim McNair orders (multiple caption blocks), Meadors (dismissal heading) and McCrary (abbreviated commission and matching signed ALJ). All four were already stored.
- Gap: The original parser took the first block only. A slash could terminate a parsed number early. A shortened commission name requires separate corroboration.
- Decision: Bind every repeated claim block to the register claimant and compare the complete set. Recognize the exact dismissal heading. Require a matching hearing officer and signed order for the abbreviated AWCC heading. Preserve the existing chief judge exception separately.
- Regression test: Include different claimants, partial lists, mixed labels, date errors and mismatched or missing signatures. Check all stored texts including aliases and compare link credit separately from document recognition.
