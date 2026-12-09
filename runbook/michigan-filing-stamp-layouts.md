# Michigan Business Court filing-stamp and session layouts

## Root-Cause Review

- Symptom: 57 archived PDFs cleared the decision, circuit and docket checks but did not clear date verification in two December 9 cohorts.
- Root cause: the date parser assumed a time followed split electronic stamps and did not recognize separately stamped right columns, dated closing lines naming the cover judge, or several documented filing-date layouts in session recitals.
- Evidence: exact publisher PDF and extraction receipts for the Michigan archive cohorts. Examples include the Macomb electronic stamp with a date alone, Kent received-and-filed columns signed in the 17th Circuit, and Wayne/Oakland session lines with extraction-dependent spaces or parentheses.
- Scope: date evidence remains bounded by the verified publisher catalogue, circuit, labelled docket, decision heading and existing seven-day issue-to-listing limit. Unbound dates, a different same-day signatory, conflicting circuits, future dates and ambiguous dates remain held.
- Fix strategy: extend the existing date-evidence grammar in the Michigan original qualifier while retaining the issuing-court and docket gates.
- Regression test: exact and malformed electronic stamp, court-specific received stamp, matching and conflicting cover/closing judge, date punctuation, OCR-split session words, and case-body date counterexamples.
- Blast radius: this updates only the Michigan public-archive qualifier. Rollback restores the preceding scraper file and leaves existing written rows and checkpoints intact.

## Native-Code-First Review

- Need: recognize verified dates in genuine Michigan signed opinions.
- Search: examined the existing Michigan qualifier, direct original bytes, existing court-site adapter, and EX131 regression fixtures.
- Native option: source date qualifier, scoped document identity checks, native writer, and original-digest checkpoint.
- Gap: recurring court layouts fell outside the date-evidence grammar.
- Decision: extend the grammar at the existing verification boundary.
- Duplication check: collection, PDF extraction, docket resolution and indexing continue through the existing pipeline.
