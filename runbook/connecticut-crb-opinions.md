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
## Historic rows in the modern register

The publisher's signed articles confirm three items withheld at catalogue parsing.
The modern register can contain a leftover empty anchor before a decision title,
space-delimited docket components, and a missing letter in September. Its unused
table templates also expose empty date, docket and claim fields with a dummy link.
Ignore those demonstrably empty nodes and normalize the observed register spellings
before applying the existing strict signed-article identity check. Two real captions
or a printed date or docket that disagrees with the article still require review.

## Register caption identity

Native-Code-First Review:
- Need: Compare an original caption with both its register and its parsed record.
- Search: Reviewed AbstractSite._clean_attributes, lib.utils.clean_attribute, the Connecticut listing, article_text and identify_publisher_document.
- Native option: Reuse the native case_names transformation on the publisher caption when comparing with the parsed item.
- Gap: The parsed name receives native formatting while the original text retains its printed punctuation.
- Decision: Bind the unmodified caption to the exact register URL before applying the existing transformation for the second comparison.
- Duplication check: No new name normalizer or alternate ingestion path. Keep the existing heading and body parser unchanged.

Root-Cause Review:
- Symptom: Two genuine Board captions failed validation after the HTML download succeeded.
- Root cause: Native parsing normalizes the register name before emitting a row. A subsequent comparison expected that normalized field to retain the raw apostrophe.
- Evidence: The installed register replay shows native edits for six rows including two rejected captions with curly apostrophes. The raw headings for both matched their listings.
- Scope: Board names affected by native formatting only. A different heading, missing register entry, substituted title, missing tribunal, inconsistent date or docket still fails.
- Fix strategy: Validate the source spelling against its listing, then compare only the derived case name against native output. Preserve source bytes and all remaining checks.
- Regression test: Use the actual parsed fixture with a typographic apostrophe, confirm article identity and reject substituted titles, unrelated records and original heading changes. Replay the held articles and current register on EX131.
- Blast radius: One source adapter. Revert by restoring the prior overlay path. No changes to publisher access, pacing, checkpoints or status labels.

## Review proceedings in Board articles

Native-Code-First Review:
- Need: Recognize the Board's published language for consolidated petitions, wrapped lines, formal appeals and remand orders.
- Search: Inspected the Connecticut register, article_text, printable, rendered_text, dates_and_dockets, the archive adapter and the native publisher checkpoint.
- Native option: Extend the proceeding check inside identify_publisher_document and retain the existing article bytes and register comparison.
- Gap: A single literal phrase misses plural forms, hard line breaks and two other Board document formats.
- Decision: Apply bounded format checks to the original body. Require a panel hearing and opinion heading for the appeal form. Require a labelled remand URL, order heading and operative disposition for a remand.
- Duplication check: No added fetch, alternate parser, name normalization or independent writer. Publication still uses the native checks.

Root-Cause Review:
- Symptom: Nine Connecticut Board articles with matching captions, docket lists and dates failed the proceeding check.
- Root cause: Literal substring matching assumes a singular phrase on one line in every kind of decision.
- Evidence: The December 12 register replay isolated three split phrases, four plural phrases, one appeal hearing recital and one remand order. Four separate date or caption conflicts remain held.
- Scope: Only this Board's HTML articles. A generic appeal reference, remand citation, near-match or inconsistent identity is insufficient.
- Fix strategy: Tolerate whitespace between words and the plural form. Bind other forms to independent hearing or order evidence. Preserve the full original and exact listing identity.
- Regression test: On EX131 run positive and negative fixtures and replay all thirteen held documents, the full register and prior published examples. Require unchanged caption and date holds.
- Blast radius: One state adapter on the opinion sweep. Restore the previous module path to roll back. No data migration, access change, coverage waiver or cursor change.
