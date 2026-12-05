# Delaware Superior Court published decisions

Native-Code-First Review:
- Need: Keep the Delaware Superior public decisions current across all official result pages, including new orders and prior-year revisions.
- Search: Checked juriscraper/opinions/united_states/state/delpublicregister.py, juriscraper/opinions/united_states/state/delaware.py, the installed EX131 native scraper package and document extraction endpoint, and the official form.
- Native option: Extend the existing Delaware register parser and use the native PDF document worker. Keep the existing Superior court identity, extraction, opinion writer, original checkpoint, and index.
- Gap: The Superior subclass reads the first publisher page only and leaves the rest of the revision-year register outside nightly discovery.
- Decision: Extend the existing native register to this court. Reuse its complete page accounting while verifying publisher access and new original identity.
- Duplication check: The same statewide register parser, court, worker, and nightly command produce the results. No parallel job, loader, or case index is added.

Root-Cause Review:
- Symptom: The native sweep reads 25 Superior entries and misses verified current and older decisions beyond its result window.
- Root cause: Its source configuration selects only the first page of a paged revision-year register. The original identity invariant also needs to survive known legacy URL spellings while refusing conflicting source copies.
- Evidence: EX131 captured 534 entries from revision year 2026 and 624 from 2025. The complete replay reproduces 1,158 official source URLs through thirteen pages. Production verified three newly recovered decisions and a restored original.
- Scope: The affected class is the Superior Court public opinions register, including its Complex Commercial Litigation Division. Family Court, Justice of the Peace and private docket records remain separate.
- Fix strategy: Follow each revision year using the existing publisher page and count contract. Conserve explicitly withheld documents and verify the court, docket and disposition date in each new original. Associate confirmed legacy URLs only by the same publisher document ID.
- Regression test: The unit tests cover docket and date conflicts, disclosure restrictions, exact URL aliases, and publisher refusal. The isolated EX131 archive replay tests exact publisher row conservation and rejects a missing last-page row.
- Blast radius: This changes the single existing Superior source. Previous source and controller bytes remain available for rollback under the provider and native writer locks. Keep all verified original files, privacy settings and promoted watermarks.

### Dates in the opening sentence of an order

Native-Code-First Review:
- Need: Recognize dates the court prints in the opening sentence of a public order.
- Search: Reviewed the native `original_matches` date checks, PDF extraction, and official originals already captured on EX131.
- Native option: Extend the existing first-page date check and continue using the native extractor, court and docket checks, and opinion writer.
- Gap: The verifier recognizes ordinal dates in closing language. It misses the same date when the order declares it in the opening sentence.
- Decision: Reuse the ordinal-date pattern for the court's two opening order forms.
- Duplication check: The same date verifier runs for all public Superior originals. No other parser or intake path is added.

Root-Cause Review:
- Symptom: The archive replay holds otherwise matching originals such as 400800, 399500, 399010, 398800, 396440 and 378310 as undated.
- Root cause: The supported first-page syntax is limited to standalone calendar dates and labeled dates. These signed orders give the disposition date in an ordinal opening sentence.
- Evidence: The first pages of the above originals show the register's date in `On this ... upon consideration of` under `ORDER` or in `This ... the Court enters/entered the following Order`. In 400020 and 400110 the labeled decision dates differ from the register date.
- Scope: Accept exact publisher dates in those two court-order forms within the first-page header. A historical fact, a date of submission, or an actual PDF/register date mismatch still requires review.
- Fix strategy: Add the two opening forms to the existing date check and retain all existing court, docket, privacy and date bounds.
- Regression test: Cover both forms, a later page with similar language, an unrelated ordinal date, and mismatched dates and dockets. EX131 replayed 256 captured originals. Six additional dates verified, twelve date holds remained, and every previously accepted original still passed.
- Blast radius: One additional date format in the Delaware Superior PDF identity check. No provider delta or opinion checkpoint changes.
