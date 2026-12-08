# Lehigh County public posting discovery

Native-Code-First Review:

- Need: Collect public opinion links by posting date so the nightly process can catch opinions uploaded long after filing.
- Search: Reviewed `juriscraper/PublisherOriginalSite.py`, `juriscraper/AbstractSite.py`, and `juriscraper/opinions/united_states/state/pactcomplcarbon.py` and their installed httpx and lxml dependencies on EX131. Inspected the Lehigh public search form. The production registry has a Lehigh court row and no matching scheduled scraper.
- Native option: Reuse the existing transport for the public form GET, robots policy, pacing, access-denial handling, and validation of court-hosted PDF locations. Use the native PDF qualification, checkpoints, and ingestion when the controller is wired.
- Gap: The court requires a keyword search through a public POST form, reports different result counts for zero, one, and multiple matches, and returns paginated listings. The existing archive adapters use different publisher protocols.
- Decision: Extend the native transport with a source-specific discovery adapter to the scraper fork. Retain each PDF link separately so the next stage can verify the court, docket, judge, date, and any same-day companion orders against the document.
- Duplication check: No independent writer, corpus parser, report process, or checkpoint store is introduced.

Root-Cause Review:

- Symptom: A recent-filing window missed Lehigh orders added recently to the court website.
- Root cause: The publisher's source data model uses independent posting and filing date fields. At least three documents posted at the end of November or start of December were filed in September. Two documents on one docket on the same date concern different rulings.
- Evidence: Bounded filing-date search returned 12 links. The same date range searched by posting date returned 15 links, including the three September filings. Public results explicitly enumerate pages. The court returns an explicit no-match notice and a singular notice as separate formats.
- Scope: The affected class is matching public Lehigh postings. The keyword index cannot establish coverage of every issuance or every PDF in the court archive.
- Fix strategy: Apply the publisher source invariant by querying posting dates, confirming the echoed filters and result ranges, verifying the count over every page, and preserving distinct original URLs. Reject changes in total count, repeated links, or redirects and refusals.
- Regression test: The EX131 test in `tests/local/test_lehigh_publications.py` exercises late filings, distinct original URLs on the same docket, pagination, empty and singular responses, scope mismatches, and publisher refusals. Recorded public responses check the three-page result against the single-page result.
- Blast radius: The adapter is callable for discovery. It has no effect on the scheduled sweep until the controller and its coverage report are wired to this source.
