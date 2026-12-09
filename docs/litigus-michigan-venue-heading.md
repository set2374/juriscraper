# Michigan publisher venue headings

Native-Code-First Review:
- Need: Verify the printed issuing court when PDFs use wide layout spacing or a Business Court heading.
- Search: Reviewed the Michigan catalogue and native original intake, court_from_header, CIRCUIT_HEADING and the original identity tests.
- Native option: Reuse identify_original and its existing court-ID, printed docket, date and direct-publication checks.
- Gap: PDF layout text uses multiple spaces inside Circuit Court, joins the state heading, or identifies the court in an official Business Court or Circuit venue line.
- Decision: Normalize horizontal spacing inside the existing caption inspection and recognize the anchored issuing-court form in the same verifier.
- Duplication check: The original verifier still supplies the only court decision. No fallback or parallel source exists.

Root-Cause Review:
- Symptom: Verified publisher originals with explicit venue captions remain excluded from the Michigan archive.
- Root cause: The publishing PDF layouts produce internal space variation and different issuing-court labels. The existing caption matcher expects literal typography.
- Evidence: Saved publisher receipts and originals show spaced Circuit Court in Wayne, joined STATEOFMICHIGAN in Muskegon, and a labelled Business Court venue in Livingston.
- Scope: Print-style venue headings in the first twelve caption lines. Ambiguous and foreign venues, ordinary references to another court, and conflicting source metadata remain held.
- Fix strategy: Normalize spacing while preserving line boundaries. Bind the explicit court label to a registered county and retain native cross-checks against the publisher listing and document.
- Regression test: Run the native original and engine checkpoint tests on EX131 and compare all captured qualified originals before and after. Include mismatched county, intra-caption conflict and foreign state controls.
- Blast radius: One verifier change. Restore the previous native scraper path for rollback. Preserve existing digest, filing-date, disposition, privacy and checkpoint safeguards.
