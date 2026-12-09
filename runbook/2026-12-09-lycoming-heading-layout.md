# Recognize Pennsylvania abbreviations and two-column Lycoming captions

Native-Code-First Review:
- Need: Recover public Lycoming decisions with valid signed identities whose captions use alternate headings and legacy criminal docket labels.
- Search: Inspected the active fork's juriscraper/opinions/united_states/state/pactcompllycomi.py, tests/local/test_lycoming_trial_register.py, and exact publisher PDF text from the prior EX131 archive intake.
- Native option: Reuse the existing caption parser, docket normalization, privacy markers, and signature and date qualification.
- Gap: The native court-heading matcher recognizes a full state name in a standalone heading. The publisher originals also use PA, put the issuing court in the right column of split captions, and print serial-year dockets without a CR prefix alongside a Criminal Division field.
- Decision: Extend the native matcher to bind explicit Pennsylvania column and abbreviation variants and to normalize a numbered serial-year docket when the caption identifies both the Commonwealth and Criminal Division.
- Duplication check: The same native qualification function continues to decide the court, docket, operative date, and issuing judge. The archive collector and corpus writer reuse that function.

Root-Cause Review:
- Symptom: Archive pages 37–40 had 42 court-heading and 91 docket-identity rejections from PDFs that carried extractable text.
- Root cause: The underlying caption grammar encoded the spelled-out state, a standalone title, and an explicit CR prefix. Court-issued forms use Pennsylvania's abbreviation, a colon before the authority column, and a serial-year notation under a Criminal Division field.
- Evidence: Checksum-verified signed originals show both heading formats. Seventy-three docket rejects include a numbered serial-year docket with a Commonwealth caption and an explicit criminal field. A read-only database query found typed records for two of 45 legacy docket coordinates identified in that scope.
- Scope: The affected class is pre-disposition Lycoming Common Pleas captions with a Pennsylvania state field. Legacy printed dockets require a Commonwealth caption and an explicit criminal field. Foreign counties, ambiguous stream indicators, conflicting operative docket references, and text after the opinion heading are counterexamples.
- Fix strategy: Extend the source caption grammar and require neighboring anchored court and county cells in split headings. Normalize the demonstrated serial-year format to a criminal docket only with explicit stream corroboration. Keep exact numeric boundaries and reuse the county-specific typed docket family for already held records.
- Regression test: Extend tests/local/test_lycoming_trial_register.py for abbreviation, tabular headings, criminal aliases, operative-docket mismatches, foreign counties, and missing stream evidence. Compare read-only results on captured originals on EX131.
- Blast radius: The Lycoming native qualification is affected. Revert the source fork path to roll back the matcher. No database schema or ingestion watermark changes.
