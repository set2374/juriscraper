# Read dates held in the printed judicial signature block

Native-Code-First Review:
- Need: Qualify public Lycoming decisions with a court date printed beside or immediately under the judge's signature.
- Search: Inspected the deployed native juriscraper/opinions/united_states/state/pactcompllycomi.py, existing tests/local/test_lycoming_trial_register.py, and the checksum-bound publisher PDFs and signature crops.
- Native option: Reuse the existing date parser, signature lookup, case-date agreement, court, docket, and privacy checks.
- Gap: The native regex recognizes an operative date formula or a date before the court signature heading. Older released orders also put the date in a named field beside or immediately after the issuing judge's name.
- Decision: Extend native signature-block date extraction using the existing date format and the publisher-listed signer's name.
- Duplication check: The existing qualification routine remains the sole evaluator of the final date, including its disagreement and provenance checks.

Root-Cause Review:
- Symptom: Four captured originals in pages 37–40 were held despite clear dates within their court signature blocks.
- Root cause: The underlying source grammar expected a same-line date before the court heading or an enumerated order-date phrase. The actual court layout prints the Date field in a neighboring cell or directly below the signer.
- Evidence: In the four verified original PDF crops the dates are May 21, 2010, February 9, 2011, and June 10, 2011. The two May decisions are independently docketed. Four separately sampled template paragraphs visibly leave the day field blank.
- Scope: The affected class is bounded Date fields attached to the full listed judicial signer immediately after By the Court. Body dates, distribution details, another signer, blank forms, and disagreement with another judicial date are counterexamples.
- Fix strategy: Extend the source signature grammar and use native conversion and exact agreement with the register and other signed dates. Preserve the caption, operative-docket and privacy rules.
- Regression test: tests/local/test_lycoming_trial_register.py exercises both observed signature layouts and refusals of ambiguous fields and date conflicts. EX131 replay compares the previously held original PDFs.
- Blast radius: The native Lycoming signature qualification is affected. The existing publisher roster, checkpoints, vector inventory, and scheduled provider state are preserved.
