# Arkansas Commission claim labels

Native-Code-First Review:
- Need: Verify the claim number when a Commission cover prints the numero sign after CLAIM.
- Search: Checked arkworkcompcom, its Full Commission subclass, the catalogue parser, canonical_docket, filed_date and the existing Commission cover tests.
- Native option: Extend COVER_CLAIMS and keep its claim list, date, issuing body and claimant comparisons.
- Gap: The label accepts the numero sign after AWCC FILE only. Dates in day-first order already work.
- Decision: Recognize CLAIM followed by the numero sign as a label for the existing claim list.
- Duplication check: The two sources still share one identifier, one listing parser and one checkpoint path.

Root-Cause Review:
- Symptom: The December 11 sweep rejected a listed November 3 administrative opinion.
- Root cause: The label grammar does not recognize the printed CLAIM № prefix.
- Evidence: The register and original H600775 agree on date and claim. The original SHA-256 is 02b5d0b35e7a2d89a6e8eb5a8b2f38583db56e3280ea8c4129f095644a230fbb.
- Scope: Arkansas Commission covers using that explicit label. Unrelated numero signs, mismatched claims and mismatched dates must remain ineligible.
- Fix strategy: Add the explicit label to the existing anchored alternatives, preserving the shared comparisons.
- Regression test: Exercise matching and conflicting synthetic covers on EX131, then replay the publisher register and original with the same qualifier.
- Blast radius: Only the Arkansas module changes. Keep earlier overlay and source receipts for rollback. No new court, schedule or watermark.

```root-cause
Symptom: A public Commission opinion fails issuer and claim verification.
Reproduction: Use CLAIM № on an otherwise valid day-first Commission cover.
Source: The COVER_CLAIMS expression in arkworkcompcom.py restricts the spelling of the claim label.
Why: The existing numero sign alternative requires an AWCC FILE prefix.
Fix: Admit the label only with the existing claim-number grammar and verify against the listing.
Generalization: Cover the published label on any Commission claim while rejecting date or identity disagreements.
```
