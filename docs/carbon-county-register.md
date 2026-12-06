# Carbon County trial-opinion register

Native-Code-First Review:
- Need: Discover every public trial-opinion link in the county register and qualify its unpublished originals.
- Search: Inspected juriscraper/OpinionSiteLinear.py, juriscraper/AbstractSite.py and juriscraper/opinions/united_states/state/delsuperct.py. The installed upstream HTTP and HTML libraries provide site transport and parsing.
- Native option: Use the native site framework, HTTP session, and the source engine's document extraction.
- Gap: The county publishes a shared appellate and trial register without docket identity or consistent dates in its list.
- Decision: Extend the native site framework with a register parser and a verifier for the original caption and signed date.
- Duplication check: The site supplies identity only. The native source engine performs persistence, OCR, indexing, and search.

Root-Cause Review:
- Symptom: Published trial opinions were absent from the scheduled corpus.
- Root cause: The source inventory omitted the county register, and its catalogue contract does not provide docket metadata.
- Evidence: The frozen register includes 463 trial URLs and 78 appellate listings, with 19 trial opinions dated 2026.
- Scope: This source path accepts exact same-origin trial PDFs. Conflicting or undated labels, truncated docket fields, appellate listings, and access refusals remain unqualified.
- Fix strategy: Use the source register for URL identities and require the original court and docket before admission. Preserve retryable failures and stop on publisher refusal.
- Regression test: tests/local/test_carbon_trial_register.py passed five unit tests on EX131, including the full native parse entry point. The frozen-register replay reconciled the 463 authoritative links without requests to the court.
- Blast radius: One source module. The existing sweep and native publication checkpoint remain responsible for run state.

## Caption continuations

The live rehearsal found a plural docket label followed by two docket-only continuation fields. The caption reader retains all complete adjacent docket fields and holds a plural group when OCR cannot establish the full docket identity. A bounded party label after a docket is accepted only when the label contains no additional docket. This accommodates an OCR closing brace without ignoring a second case number.

This adapter extends the previously deployed `81fa2d662aa2aef53eb4e8248bc4a248e94ac819` source package. Its controller and state source registration stay at their reviewed revisions. To install, copy the active combined scraper package, replace only `pactcomplcarbon.py`, and point the native sweep to that copy under the two writer locks. Verify the complete docket sets and dates before enabling the existing trial-court row. To roll back, restore the prior package path and hold the scraper until the docket-identity checks pass.

The nine source tests passed on EX131. Five original court PDFs matched the production docket and filing date, including all three dockets in the continuation sample and both dockets in the OCR sample. The exact source, fixtures, and this installation procedure are available in this commit.
