# Extend the existing Connecticut Board PDF archive source

Native-Code-First Review:
- Need: Bring the surviving Commission PDF registers into the same native opinion intake used by the existing Board archive.
- Search: Reviewed both Connecticut Board site classes, the publisher-original transport and checkpoint, the native module discovery and docket-edition gate, and frozen Commission menus.
- Native option: Extend the existing archive site. Keep its bounded transport, edition query, claimant, tribunal, docket and date checks and native storage path.
- Gap: The working annual archive menu identifies only 2013–2019. Verified individual 2020–2022 pages and the separate release list expose additional decisions. A newer aggregate index appears in search but returned 404 when fetched directly.
- Decision: Keep the working annual menu and fetch the three publisher case-name pages and the exact release-list endpoint through the existing transport. Accept the publisher's second PDF path and release subdirectories. Release rows can describe a PDF in a different posting year and still require an exact date from its signed cover.
- Duplication check: Retain one existing archive scraper and its existing court. Include it in the existing native opinion source registry. No alternate download, writer, or scheduler.

Root-Cause Review:
- Symptom: Official Connecticut Board PDF decisions absent from the HTML catalogue have no coverage path on the deployed HTML-only scraper.
- Root cause: The source archive's seven-year discovery boundary preceded the later PDF index and the independent historical release list. The official sites use different list tags, path layouts, and filing and posting dates.
- Evidence: The December 15 frozen publisher capture contains public PDF rows from 2013–2022 and the older releases page. That page records docket 6537 under July 19, 2024 but links to a decision dated May 20, 2025, already stored under the latter date.
- Scope: The seven existing annual indexes, three confirmed additional annual indexes, and the publisher's older releases page. The earlier 1993–2012 host remains unresolved and the production HTML cadence and visibility policy stay in force.
- Fix strategy: Admit only the verified publisher routes and revision query; reuse exact cover qualification and conflicting-edition holds. Treat year agreement as a constraint on annual rows and use exact decision date on the release rows regardless of posting folder.
- Regression test: Exercise all supported routes, rejection of mismatched annual years and exact publisher URLs, same-case different-date PDF editions, and the 6537 wrong-date counterexample on EX131.
- Blast radius: Native discovery uses the existing Connecticut Board court and the existing bounded review rotation. Cross-format same-day editions still fail closed at the native docket gate and are reported as unresolved. The census identifies the new source as a selected appellate archive. The source fork accepts no production writes through this change until separately deployed.
