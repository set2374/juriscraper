# Lycoming County legacy criminal docket captions

Native-Code-First Review:
- Need: Read the short year and serial printed on signed historical Lycoming criminal orders.
- Search: Reviewed the current Lycoming archive parser, its docket-family matcher, and the production source reconciliation of 500 frozen publisher PDFs.
- Native option: Reuse the short-number pattern and signed-order date and judge checks in the existing publisher parser.
- Gap: The legacy criminal branch recognizes serial followed by a four-digit year, while the historical criminal form prints the short year first.
- Decision: Extend the native parser under the explicit Commonwealth criminal caption. Retain the printed short year, and compare same-court short and full-year variants when the docket family is checked.
- Duplication check: The existing publisher scraper, native docket identity checks, and opinion ingestion remain the only production path.

Root-Cause Review:
- Symptom: Signed historical Lycoming County criminal decisions fail native verification despite printing a distinct docket number.
- Root cause: The source docket grammar assumes the long criminal series or the short civil series. A third historical layout puts the short year first inside an explicit criminal caption.
- Evidence: EX131 replay of 500 stored publisher originals resolved 64 held identities and retained the 33 identities previously verified by the native parser. Production exact-source recovery admitted 62 after the usual disclosure, duplicate, docket-family, and reader checks.
- Scope: The reviewed historical Lycoming criminal captions through 2006. Similar civil numbers, mixed captions, conflicting dispositions, restricted documents, other counties, and different serials are counterexamples.
- Fix strategy: Bind the short number to the Commonwealth criminal caption and validate order references within the same docket. Recognize the adjacent-line Lycoming court heading that was printed without a connective. Use the printed short year for identity and consider longer forms as possible docket claimants.
- Regression test: Lycoming register fixtures assert the parsed short number, conflicting docket and division rejection, policy hold, and exact alias boundaries. EX131 additionally ran native archive replay and PostgreSQL alias cases.
- Blast radius: The Lycoming source module only. Existing court policy, other scraper modules, provider watermarks, and vector inventory remain outside the change. Activation should bind to the tested revision and exact source offer.

## Release composition

The scheduled sweep resolves its source package through the highest-priority systemd drop-in. Its Michigan-labelled package is a combined release, with Lycoming signed-date and equity/mandamus caption support already present. Build this release by retaining that runtime package and registry and replacing only its Lycoming module with the verified fork revision. Compare the complete old and new scraper trees, check the signed-court-caption controls together, and preserve the old drop-in and package for rollback.
