# Arkansas Commission cover labels

Native-Code-First Review:
- Need: Match the Commission abbreviation AWCC before a printed claim number without weakening register verification.
- Search: Reviewed arkworkcompcom.py, its Full Commission subclass, COVER_CLAIMS, canonical_docket, the current cover tests and the EX131 publisher replay.
- Native option: Reuse the existing number-label alternatives and all downstream name, issuer, role, claim-set and filing-day checks.
- Gap: The source accepts WCC NO. and AWCC FILE № but the boundary before WCC rejects the longer Commission abbreviation when followed by NO.
- Decision: Permit the initial A only on the WCC label, keeping both word boundaries and the existing singular, plural and punctuation rules.
- Duplication check: Both registers continue to use one parser. No extra document extraction, download or intake path.

Root-Cause Review:
- Symptom: A Commission opinion remains held even though the public original and register agree on claim H207378 and October 9, 2026.
- Root cause: The source expression anchors the short WCC abbreviation at a word boundary. AWCC followed by NO. fails even with complete first-page text.
- Evidence: Public PDF SHA-256 b4571313b0dda2a97ba714f66ce0fa3acba0e653ccbc64c65fab4b04753084f8 has a scanned cover. The recovered cover prints AWCC NO.: H207378. The current adapter rejects that cover after OCR.
- Scope: The affected class is Arkansas Commission claim headings using AWCC NO. or NOS. This change does not supply OCR or accept uncertain dates, mismatched claimants or other agency labels.
- Fix strategy: Extend the existing issuer abbreviation in COVER_CLAIMS at the source while retaining the independent claim-number and identity checks.
- Regression test: Run the Arkansas unit tests and both versions of the local suite on EX131. Replay identical public source rows and covers against both builds. Confirm spelling and date disagreements still fail.
- Blast radius: Limited to that label in the shared Arkansas parser. Revert to the previously installed module to roll back. No schema, checkpoint, watermark or publication change.

```root-cause
Symptom: An explicit AWCC claim heading on an Arkansas opinion does not match a verified register row.
Reproduction: Use AWCC NO.: before a matching claim on an otherwise valid administrative law judge cover.
Source: The COVER_CLAIMS expression in arkworkcompcom.py accepts WCC but cannot start inside AWCC.
Why: The existing longer abbreviation requires a FILE prefix before the numero sign.
Fix: Permit AWCC in the existing WCC number-label branch without removing its leading word boundary.
Generalization: Handle both singular and plural labels on both registers while refusing lookalikes and conflicting identities.
```
