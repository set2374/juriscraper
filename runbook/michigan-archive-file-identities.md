# Michigan Business Court archive filenames

## Root-Cause Review

- Symptom: the statewide publisher roster includes historical PDF links the native collector held for an unresolved circuit. The stored-copy checkpoint also held a known Oakland decision with a compact docket filename.
- Root cause: the publisher used several filename templates before its current naming convention, including a date-and-docket label, a documented opinion prefix, different separators, and an omitted separator before a full four-digit docket year.
- Evidence: the December 9 production roster retained the literal publisher paths and their former routing outcomes. The native checkpoint recorded the April 19, 2017 Oakland locator separately.
- Scope: only supported Business Court filename forms with recognizable circuit and docket syntax. The issuing court and the printed case number in the original remain independent requirements. Ambiguous case numbers, titles without a circuit and draft labels remain held.
- Fix strategy: extend the existing pathname parser and reuse the exact printed-docket and court checks. Reuse the previously reviewed normalization for full-year compact dockets.
- Regression test: filename variants, wrong printed dockets, a conflicting issuing circuit and ambiguous prefixes. Replay all captured December 9 listings for conservation.
- Blast radius: changes the Michigan archive router and its original-copy checkpoint. Roll back the scraper overlay without disturbing existing receipts or other library sources.

## Native-Code-First Review

- Need: corroborate an existing Michigan docket in historical publisher filenames.
- Search: reviewed the existing filename and caption parser, native original checkpoint, archived listings, and prior compact-docket patch.
- Native option: use filename hints followed by independent Michigan original identity verification.
- Gap: known publisher filename templates escaped the native parser.
- Decision: extend the input grammar and retain the existing archive, date, court, and written-docket checks.
- Duplication check: catalogue resolution, document extraction, native writing and indexing use the current pipeline.
