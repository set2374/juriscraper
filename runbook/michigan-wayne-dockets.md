# Michigan business court docket scans

Native-Code-First Review:
- Need: Identify Wayne opinions whose caption serial starts with scanned zeros or contains long dashes.
- Search: Reviewed the Michigan catalogue, filename_identity, expected_docket_keys, DOCKET_LABEL, printed_dockets, filing_date, identify_original, original PDF extractor, archive checkpoints and native edition checks. Compared all 15 outstanding 2022 Wayne originals with the court catalogue.
- Native option: Keep the existing Michigan parser, publisher file identity, caption verification, county check, date window, storage, indexing and checkpoints.
- Gap: The publisher extractor returns leading capital O characters and em dashes in the labelled serial. The ordinary numeric parser cannot read this representation.
- Decision: Use a caption-only fallback when the ordinary labelled docket is absent and a single six-place serial has an exact independent Wayne filename match. Verify the corrected label again through printed_dockets.
- Duplication check: No second extractor, docket database, service, catalogue rewrite, corpus rewrite or new matching path outside identify_original.

Root-Cause Review:
- Symptom: Ten confirmed 2022 orders needed supervised intake in Wayne. A subset has valid labelled dockets that the normal parser could not read.
- Root cause: The original and filename agree, but the OCR layer turns zero padding into letters and separators into em dashes. The correct number remains legible in the page image.
- Evidence: Twelve of fifteen captured Wayne originals failed a labelled docket check. The Dearing caption is 20-007440-CB in the image and 20—OO7440—CB in extraction. The March Dillon listing actually serves a February order with another number. Q2 has a different suffix and El-Khalil has transposed digits.
- Scope: One Wayne case label before the decision heading, complete six-place CB serial corroborated by the filename. Do not infer omitted digits, tolerate another year or suffix, read a narrative reference, or reinterpret consolidated numbers.
- Fix strategy: Keep all ordinary matches. For an unrecognised caption require an exact one-to-one comparison, then pass its normalized spelling through the ordinary docket and date checks. Preserve the original text.
- Regression test: Run Michigan and full offline suites on EX131 and compare all 1,880 stored links. Check held Wayne originals, earlier Macomb examples, conflicting numbers, court, date, draft and missing identity inputs.
- Blast radius: One isolated Michigan identity adapter. Restore the prior service path if needed. No changes to other courts, publisher access, state files or existing documents.
