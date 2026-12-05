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
