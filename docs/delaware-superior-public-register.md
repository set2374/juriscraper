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

### Literal docket numbers on the register and the original

Native-Code-First Review:
- Need: Match literal judgment-docket and criminal identifiers already published in both the Superior register and signed files.
- Search: Reviewed `CASE_NUMBER`, `original_matches`, `publisher_docket_family`, and the EX131 original-PDF archive.
- Native option: Extend the shared token pattern in the existing adapter. Keep the current native case identity, database family check and writer.
- Gap: The current alternatives recognize civil-style numbers and ten digits. They exclude the documented J docket format, legacy DI numbers, and criminal suffixes.
- Decision: Recognize the three verified forms without rewriting their values. Keep slash-separated suffixes in a single identity token.
- Duplication check: The PDF verification and native docket-family check still use the same token list.

Root-Cause Review:
- Symptom: Exact originals are held because their docket numbers have a format the verifier cannot tokenize.
- Root cause: The verifier assumes each number has one of two fixed shapes. The docket-family expression also treats a slash as a separator, which would let a suffix be mistaken for a combined identifier.
- Evidence: PDFs and register rows for 396930 and 389670 have J dockets. 400060 and 374600 use the legacy DI form. 397690, 398990 and 375540 use literal criminal suffixes. Counterexamples 401270 and 394710 differ from the PDF numbers, and 395090 presents a conflicting combined form.
- Scope: Keep literal publisher identifiers. Different digits, missing suffixes, forms expanded by inference, and genuine PDF/register disagreements remain held.
- Fix strategy: Add the documented literal patterns and treat a slash as part of a criminal number when matching docket families. Retain existing court, date, privacy and same-day edition checks.
- Regression test: Cover judgment, legacy and suffixed literals, and demonstrate that a published suffixed or combined ID does not match a partial ID. EX131 replayed 256 captured originals. Eight additional originals qualified, seven docket holds remained, and every previously accepted original still passed.
- Blast radius: The source adapter only. Database IDs, source URLs and provider watermarks do not change.

### Alternate Superior Court headings

Native-Code-First Review:

- Need: Recognize the court's alternate caption wording in its own signed decisions.
- Search: Reviewed the existing `COURT` check, `original_matches`, and the EX131 copy of the official Superior register and PDFs.
- Native option: Extend the existing court identity pattern, with the same verified register, docket, date and privacy checks.
- Gap: The same court uses both `Superior Court of Delaware` and `Superior Court for the State of Delaware`. The existing pattern accepts only the `of the State of Delaware` form and its variant without `the`.
- Decision: Add the two literal forms published by the court. A county name must not satisfy the state court check.
- Duplication check: The existing PDF identity verifier remains the only source of the original's qualification.

Root-Cause Review:

- Symptom: The intake holds otherwise exact original 400360 because it uses `IN AND FOR THE SUPERIOR COURT OF DELAWARE`.
- Root cause: The court verifier treats one set of caption words as the court's only title.
- Evidence: Captured originals 400360, 396710, and 391760 use the shorter form. Originals 395900, 387660, and 383200 use `for the State of Delaware`.
- Scope: Accept affirmative Superior Court of Delaware headings. Chancery, a county court outside Delaware, and cases with conflicting docket numbers, dates, or privacy restrictions remain outside this change.
- Fix strategy: Match both published forms in the existing court check and keep all other conditions for deciding whether an original may be loaded.
- Regression test: EX131 passed ten targeted tests and replayed 256 signed originals. Four additional originals passed the identity check, and all 231 previously qualified originals still passed. The controls cover a same-named county, a different court citing the Delaware Superior Court, and docket and date conflicts.
- Blast radius: The single Delaware Superior source's identity check. No change to publisher access, file ownership, or provider watermarks.

### Issuance dates in signed order layouts

Native-Code-First Review:
- Need: Qualify matching public originals with a decision date in their signed order layout.
- Search: Reviewed `delsuperct.original_matches`, the native document extractor, public-register date fields and post-qualification docket binding.
- Native option: Reuse the current native original verifier, publisher controls, and ingestion guard.
- Gap: The source prints an issued-on label, places the calendar date between its ordering clause and signature, or puts the date in the opening of a signed request order.
- Decision: Extend the exact-date predicates only at those positions, keeping the court, docket, publisher and case-family guards.
- Duplication check: No independent parser, loader or downloader.

Root-Cause Review:
- Symptom: Delaware originals with matching docket and date were held because their dates were outside the recognized issuance shapes.
- Root cause: The source identity invariant treated regular colon-marked dates and a limited subset of ordinal sentences as the only evidence of issuance.
- Evidence: EX131 audit `delaware-publisher-order-evidence.BwDF8kx8` records original bytes and the printed issue dates, with catalogue-date disagreements distinguished from format mismatches.
- Scope: Issued-on title lines, ordered-and-signed final page dates, and signed request-order openings. The existing restrictions and docket and date conflicts still fail closed.
- Fix strategy: Recognize exact date markers in their source positions while retaining independent docket and court evidence.
- Regression test: The unit tests cover all three layouts, wrong dates, background mentions, appendix placement and unsigned requests.
- Blast radius: The Delaware adapter alone. Runtime rollback restores its previous package under the sweep and provider locks.

### Consolidated captions and public redacted editions

Native-Code-First Review:
- Need: Qualify decisions whose case caption spans pages and redacted public orders with the documented shortened court heading.
- Search: Reviewed `delsuperct.original_matches`, the native PDF text service, publisher edition checks and the same-day docket guard.
- Native option: Use the existing source-verification function, exact issue date, docket matcher, publisher download and archive writer.
- Gap: Issuance metadata can follow court-formatted caption continuation pages. The public redaction template can omit the word Court from the otherwise fixed heading.
- Decision: Extend the existing signature of each format. Require fully recognized caption pages followed by issue metadata and an order title. Require the public-edition legend for the shortened heading.
- Duplication check: No secondary publication scanner, order writer, or date source.

Root-Cause Review:
- Symptom: The current archive source holds a consolidated opinion and four redacted orders whose docket, public copy and decision dates have been verified.
- Root cause: The source identity invariant requires a recognized heading and assumes the decision metadata precedes the first page break. The publisher uses two structured multipage caption forms and a fixed redaction variant.
- Evidence: EX131 `delaware-caption-layouts.ASeXSuiY` records the live publisher, native extraction and docket-policy results for six matching originals.
- Scope: Formal Delaware Superior caption pages with issue metadata within the first four pages and the documented public redaction heading. Restricted or ambiguous docket families remain held.
- Fix strategy: Match source format and exact date sequence without processing later body, exhibits or conflicting docket ids. Retain the native publication controller's archive and case-family policy.
- Regression test: Unit tests cover split redaction legends, conflicting courts or dates, and body and exhibit negatives. EX131 compares the six authenticated originals with the current adapter.
- Blast radius: Replacing the Delaware module preserves the combined package, checkpoints, privacy decisions and provider watermarks.
