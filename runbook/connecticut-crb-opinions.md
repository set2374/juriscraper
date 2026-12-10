# Connecticut Compensation Review Board opinions

Native-Code-First Review:
- Need: resume the Board's current official opinion register on each sweep while conserving the opinion text.
- Search: inspected juriscraper/PublisherOriginalSite.py, juriscraper/lib/importer.py, and the installed source-engine dispatcher at cl/scrapers/management/commands/cl_scrape_opinions.py. Confirmed the existing Juriscraper transport provides robots, crawl delay, archive confinement, controlled downloads, and response-size checks.
- Native option: extend the installed publisher adapter for HTML negotiation and reuse the engine's linked-original checkpoints and native opinion ingestion.
- Gap: the Board publishes its current originals as HTML articles instead of PDFs. The official caption, tribunal, docket and filing date must bind the article to its archival listing.
- Decision: extend the existing publisher adapter and linked-original path. The source parser extracts the full article body, including footnotes, without executing or storing its site markup as opinion text.
- Duplication check: the adapter adds only the Board's source identity and article extraction. Existing transport, registration, court indexing, and privacy rules still apply.

Root-Cause Review:
- Symptom: the live court registry showed zero Connecticut Board dockets while the official current register linked nine 2026 opinions.
- Root cause: the state registry had no adapter and the installed linked-original transport and ingestion contract assumed PDF.
- Evidence: the nine public articles matched their official register on case caption, docket set, tribunal, and filing date. Production reader checks compared the indexed opinion text with the complete, normalized source article.
- Scope: all supported Board opinions on the current official register. A counterexample is a conflicting filing date, mismatched published docket, or non-opinion HTML. Earlier archive sources and unpublished orders require separate evidence.
- Fix strategy: enforce the identity invariant at the official publisher source by binding the full article and register on the court, caption, docket set, and filing date before invoking the existing published-original archive and privacy path.
- Regression test: the fixture and native collection test in tests/local/test_connecticut_crb_opinions.py cover scheduler discovery, complete text including footnotes, and rejected identity and markup.
- Blast radius: the new Connecticut source is the HTML caller. Existing PDF adapters keep their MIME and PDF checks. A publisher revision remains a reported hold until its identity and content are reconciled.
