# Fourth Circuit consolidated GovInfo mirrors

## Root-Cause Review

- Symptom: the Dec. 9 intake rejected the GovInfo mirror for 26-1315 even though the consolidated decision was indexed under 26-2072.
- Root cause: the matcher verified a court original against a stamped mirror. The engine had no equivalent comparison when both editions were stamped mirrors from distinct dockets in the same consolidated caption.
- Evidence: the four-page court original and both GovInfo editions match page for page after their independently validated ECF stamps are removed. The native record stores one of those editions.
- Scope: Fourth Circuit USCOURTS PDF mirrors. Conflicting dates, dockets, page order, filing sequence, or full text must still fail.
- Fix strategy: reuse the same stamp validation and page-word comparison for both mirror inputs, with independent stamped dockets and document numbers.
- Regression test: the existing direct-to-mirror tests and a sibling-mirror test with altered text, stamp docket, and page number counterexamples.
- Blast radius: the helper is used by the Fourth Circuit adapter. Roll back the matching engine consumer before rolling back the producer.

## Native-Code-First Review

- Need: verify two separately stamped copies of one decision.
- Search: reviewed the existing Fourth Circuit adapter and native source-engine edition resolver.
- Native option: the current exact page-text matcher and native duplicate check.
- Gap: the matching function treated one input as a court original.
- Decision: share the existing stamp and page validation for both sides.
- Duplication check: direct and sibling comparisons both use the same stamp validator. No new collector, writer, or index path.
