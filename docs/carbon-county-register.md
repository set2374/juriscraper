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
