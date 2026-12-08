# Lycoming County public trial decisions

Native-Code-First Review:
- Need: collect newly published Lycoming County decisions through the native sweep.
- Search: inspected `juriscraper/opinions/united_states/state/pactcomplcarbon.py`, `juriscraper/OpinionSiteLinear.py`, and the installed upstream controller `cl/scrapers/management/commands/cl_scrape_opinions.py` on EX131. Checked `pyproject.toml` and the installed httpx and lxml packages already exercised by the EX131 Carbon test image.
- Native option: share Carbon County's existing paced publisher-original transport, preserve its source-specific parsing, and reuse native linked-original docket matching, checkpoints, extraction and indexing.
- Gap: the Lycoming publisher has a distinct paginated roster and signed trial PDF layouts. Production had no decisions dated in 2026 under its existing native court ID.
- Decision: extend the native archive transport and identity hook with the Lycoming-specific roster and signed-original parser, retaining Carbon's transport and parsing behavior.
- Duplication check: this change adds no parallel writer, standalone monitoring process, corpus parser service, or independent checkpoint.

Root-Cause Review:
- Symptom: the latest census did not account for Lycoming's published current decisions.
- Root cause: the native source inventory excludes a present `pactcompllycomi` court row because the scraper registry has no matching module. Neither provider deltas nor unrelated Pennsylvania appellate sources establish county opinion coverage.
- Evidence: exactly 89 dated 2026 decisions across the captured listing and adjacent page. Native intake and API verified 27. Signed papers exposed a wrong listing judge, wrapped caption dockets and distinct same-day companion orders.
- Scope: Lycoming Court of Common Pleas archive. Exact original identity is required. Disagreements and policy markers remain visible as holds. The current automatic path covers the recent publisher posting window, with older review handled through native replay.
- Fix strategy: restore the source registry invariant by connecting the court ID to its publisher roster through `OpinionSiteLinear`, binding each original to its full caption docket and corroborated signing metadata before native checkpoints advance.
- Regression test: The unit test suites `tests/local/test_lycoming_trial_register.py` and `tests/local/test_carbon_trial_register.py` exercise pagination, scope and source denial, continued dockets, date and judge mismatch, policy markers and the pre-existing Carbon parser. EX131 also replays the exact publisher HTML.
- Blast radius: native public trial source module and shared mechanical PDF transport. Existing Carbon and related court identities are preserved; rollback restores the prior source package and disables only the Lycoming source.

## Docket conflicts in the signed disposition

The June 26 Bond register original has three caption dockets, but the signed disposition names a fourth docket in a ruling on the defendant's motions. The text elsewhere repeatedly names a numerically adjacent caption docket. The caption-only identity parser could ingest this paper and silently omit the conflicting disposition docket.

The document parser reuses its existing docket grammar and normalization to compare dockets explicitly covered by the dated disposition against the caption. It stops when the signed order names an unsupported docket. Docket mentions in the opinion body remain outside this check and the new check does not add docket identities by inference. An unresolved paper stays eligible for review through the existing publisher checkpoint.

The EX131 unit test covers an extra order docket, wrapped docket references, several known caption dockets referenced together, and an unrelated motion discussed earlier. The deployed native extraction service separately checks the Bond original and the existing clear originals. Only the Lycoming parser and its verification test change. Rollback restores the preceding combined source package.

## Docket-label punctuation and a dated disposition

Native-Code-First Review:
- Need: Recognize two ordinary publication layouts so future Lycoming filings reach the native intake path.
- Search: Reviewed the Lycoming caption and order expressions, the shared publisher-original transport, and the native archived-document witnesses.
- Native option: Reuse the existing docket grammar, signed disposition binding and registry date agreement.
- Gap: The current expressions hold the colon after a numbered caption label and a terminal disposition introduced by "Accordingly, this".
- Decision: Extend only the Lycoming expressions. Reuse the colon rule when examining explicit disposition dockets.
- Duplication check: No new source, writer, renderer, monitor or checkpoint.

Root-Cause Review:
- Symptom: Two authentic Lycoming court documents require manual review despite complete captions and explicit order dates.
- Root cause: The caption expression requires the docket immediately after the numbered label or a period. The disposition date expression encodes only the "And now" opening and its line anchor misses headings directly after a PDF page break.
- Evidence: In the archived source test, the numbered civil caption with a colon fails docket binding, and the dated "Accordingly" ruling fails date binding. A conventional order parses and a fourth unsupported disposition docket is held.
- Scope: Lycoming caption labels and dated dispositive openings. The same bounded docket grammar, filing-date agreement, judge corroboration and policy selectors still apply.
- Fix strategy: Normalize PDF page breaks to line breaks. Accept a colon after a numbered docket label and the specific "Accordingly, this" date opening. Apply the existing unsupported-docket check to colons in numbered disposition references.
- Regression test: Synthetic format variants and exact archived court originals exercise both accepted forms, the normal control and the conflicting docket hold.
- Blast radius: Only the Lycoming parser changes. The combined native source receipt and retained prior overlay support immediate rollback.

## Public Orphans' Court estate dockets

Native-Code-First Review:

- Need: Bind a court-published estate ruling to the printed Orphans' Court docket before native ingestion.
- Search: Checked the Lycoming source's caption, docket, and disposition checks and the shared publisher family matcher and native same-day safeguard.
- Native option: Extend the existing caption grammar and family matcher. Keep the source-engine writer and index path.
- Gap: The current grammar recognizes civil and criminal series but has no county-bearing OC format.
- Decision: Admit the observed county-bearing format in a Lycoming Orphans' Court estate caption. Preserve the printed docket, identifier boundaries, and all filing and signature checks.
- Duplication check: No new discovery or writer is needed. The family matcher can flag a differently zero-padded estate serial for identity review.

Root-Cause Review:

- Symptom: The December 8 source sweep rejected a signed public estate ruling for an unrecognized docket identity.
- Root cause: The printed OC docket was outside the native civil and criminal grammar. The older manual archive pass also treated the entire Wills and Estates category as sensitive.
- Evidence: The signed original and the publisher register agree on the filing date and issuing judge. The PDF identifies Orphans' Court Division, an estate caption, and the county and docket in the same heading.
- Scope: County-bearing estate dockets in the published Orphans' Court estate-caption layout. Other Orphans' Court matters, protected proceedings, wrong-county numbers, mixed series and conflicting disposition dockets remain holds.
- Fix strategy: Extend the source's docket grammar and keep separate court-division and estate-caption checks. Leave the publisher's original bytes and the native access and duplicate safeguards in place.
- Regression test: EX131 exercises the estate format, alternate zero padding, conflicting counties and dockets, and sensitive or unsupported captions. Replay the exact published PDF against the deployed baseline and exact candidate.
- Blast radius: Lycoming source qualification only. Restore the previous exact package pin for rollback.
