# Michigan archived order dates

Native-Code-First Review:
- Need: Recover signed-order dates when PDF text extraction inserts signature marks and separates the printed judge or the clerk stamp.
- Search: Reviewed filing_date, has_publisher_date, publisher original qualification, current archive checkpoint and captured Michigan originals.
- Native option: Reuse the existing filing-date verifier and its exact date range, issuing court, printed docket and publisher checks.
- Gap: A dated signature layout can put a graphic mark before the same printed judge from the cover. A clerk imprint can split FILED or omit the apostrophe in RECD.
- Decision: Extend the archive date layouts with court-bound stamped dates and exact dates beside the independently matched judge. Keep the heading, date-window and identity controls.
- Duplication check: No separate date parser, inferred dates or replacement ingest path.

Root-Cause Review:
- Symptom: Qualifying archived orders from Kent, Muskegon and Ottawa remain held because their date typography does not match the existing templates.
- Root cause: The footer matcher assumes adjacent text lines. The clerk pattern assumes contiguous lettering or a fixed abbreviation.
- Evidence: Original 734fad47e9 has the exact labelled date, a signature artifact and the same judge as its cover. Original ba2ed09b95 has the labelled date and a signed title separated by an underscore line. Original ac8900a9be has a split FILED token and matching numbered circuit.
- Scope: Exact date sequences in verified originals. A different signer, unrelated intervening text, an unrelated court stamp, an ambiguous date and a date outside the existing window remain held.
- Fix strategy: Match the existing cover judge against a bounded signature block. Match a split filing stamp only when its next lines repeat the named issuer and verified circuit.
- Regression test: Run the original qualification and native checkpoint suites, then replay saved publisher PDFs and require the previously qualified identities to remain identical.
- Blast radius: Only the focused Michigan original verifier changes. Roll back its exact pinned overlay. Preserve publication watermarks, index, privacy and archive documentation checks.
