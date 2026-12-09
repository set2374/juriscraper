# Michigan consolidated caption columns

Native-Code-First Review:
- Need: Preserve every docket printed in a formally consolidated court caption.
- Search: Reviewed the Michigan printed_dockets and identify_original helpers, original checkpoints, and the native archive family comparison.
- Native option: Reuse the existing docket regex, issuer verification, docket spelling and checkpoint path.
- Gap: One official PDF layout prints both case numbers in a right-hand column with the consolidation label between them. The second number has no separate Case No. label.
- Decision: Read the explicitly marked caption column in the existing verifier. Require aligned number-only rows on either side of the marker and a docket corroborated by the catalogue or filename.
- Duplication check: The new rule supplies printed docket evidence to the existing identity and intake logic.

Root-Cause Review:
- Symptom: The 2023 Macomb order was held because its extracted docket omitted the second case expressly listed in its consolidated caption.
- Root cause: The qualifier only accepts numbers preceded by separate docket labels. The number-only column labels the relationship with Consolidated with.
- Evidence: Original SHA-256 79859dde354491f2efcae4273028d3926406c4bbc956523c17b4691297cfa114 contains both numbers at column 85, before the Opinion and Order heading. The native family already carries these exact two docket numbers.
- Scope: A single linked number in the same caption column as the corroborated pair. Misaligned numbers, ambiguous columns, unmarked pairs, and later body references cannot add a docket.
- Fix strategy: Read the qualified field before the decision heading and pass both printed dockets to the established verification and family resolver.
- Regression test: Run EX131 original and native engine suites plus a replay of captured publisher originals. Verify the exact Macomb docket pair and bound only the intended result.
- Blast radius: One Michigan verifier change. Existing archive, docket privacy, date and same-day edition checks stay in force. Roll back the pinned scraper path if necessary.
