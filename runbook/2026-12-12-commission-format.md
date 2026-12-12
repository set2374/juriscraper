# Arkansas Commission register and document formats

Native-Code-First Review:
- Need: Recognize printed claim headings, signed judicial titles and complete register captions without relaxing identity checks.
- Search: Reviewed the Commission and Full Commission sites, listing, COVER_CLAIMS, canonical_docket, identify_publisher_document, the publisher checkpoint, and the native worker's complete PDF extraction.
- Native option: Reuse the shared site and its existing exact claimant, claim set, tribunal, filing date and URL checks.
- Gap: A printed AWCC number sign requires an extra FILE token. A shortened chief judge title on a cover is rejected even if the same officer signs with the full title. Wrapped party names add a field before the claim label.
- Decision: Accept the standalone agency number symbol, require an exact name and role match in the closing signature for a shortened hearing line, and rejoin only unambiguous caption lines before the claim and date.
- Duplication check: One shared adapter. No alternate scraper, text writer, OCR generator or second ingestion routine.

Root-Cause Review:
- Symptom: Verified Commission documents remain absent and valid register rows are omitted before the original can be checked.
- Root cause: The adapter assumes one caption line, mandatory spacing after the versus abbreviation and a complete role on the first page. The label grammar requires the word FILE for the AWCC number symbol.
- Evidence: On EX131 the May 19 original for H301367 shows AWCC №. H406510 prints a shortened hearing title and closes with the same name and complete Chief Administrative Law Judge title on page 16. Two registers contain broken caption lines and joined abbreviations.
- Scope: Arkansas only. Unverified headings, contradictory parties, claim sets, signature names and filing dates remain on hold. The limited signature check never establishes Full Commission status.
- Fix strategy: Extend native field recognition at the source. Compare the named hearing officer to a signed order with the exact role at the end of the same original. Retain claim and date reconciliation, URL policy, rate limits and document checks.
- Regression test: Run positive and negative fixtures on EX131. Replay both register snapshots, four complete native extractions and the prior suite against pinned revisions. Require unchanged identities for all previously admitted register rows and preserve the two invalid month holds.
- Blast radius: Only the shared Arkansas source adapter. Use a reversible overlay and retain the preceding Connecticut release and the data checkpoints.

The first EX131 run recovered the two reviewed filings, but the nested markup counterexample exposed a separate text loss. Direct text nodes can omit a nested party, leaving an apparently complete three-field listing. Both captured registers use only line breaks inside the links. Reject other children before counting fields and require exactly one party separator.
