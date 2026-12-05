# Utah Business and Chancery Court published orders

The Utah Judiciary advertises its Business and Chancery Court order archives through the year selector at `https://legacy.utcourts.gov/opinions/`. Each row provides a docket, filing date, and document sequence. Historical and current pages use different link classes. Some rows share the same filename and URL even though the dockets differ.

Native-Code-First Review:

- Need: Follow every advertised Utah Business and Chancery Court order and verify the court, docket, and filed date in the original.
- Search: Reviewed `juriscraper/opinions/united_states/state/utah.py`, `juriscraper/lib/microservices_utils.py`, the production original checkpoint, and the installed document extraction endpoint used by state trial sources.
- Native option: Extend `OpinionSiteLinear` and call the existing PDF text worker. The source engine verifies and saves the staged bytes, queues extraction, and indexes the public opinion.
- Gap: The current adapter follows the Supreme Court and no module follows the business court archive or checks its shared PDF links.
- Decision: Extend the native source with the official HTML and PDF identity rules. Reuse HTTP transport, storage, opinion models, and downstream queues.
- Duplication check: The source has its own court ID and publisher register. It adds no storage, extraction service, or opinion index.

Root-Cause Review:

- Symptom: Search lacks this active trial court. The initial publisher archive contains links that lead to another row's docket.
- Root cause: The native source inventory lacks the court's independent archive. The publisher's pathname does not preserve the docket and sequence identity invariant when several cases share a filename. Some originals also use shortened dockets.
- Evidence: The archived 2025 and 2026 publisher pages contain 42 distinct docket, date, and sequence rows. EX131 replay verified 33 exact originals and accounted for nine held rows.
- Scope: The affected class is official public orders in the advertised year pages. Unlisted proceedings and PDFs without a verifiable docket or filing date require separate evidence.
- Fix strategy: Resolve each unique PDF URL once. Match its original to a single docket and issue date. Reject repeated original bytes under different sequence rows until the source identities are resolved. Hand the qualified bytes to the native writer and surface the remaining rows as an incomplete source.
- Regression test: The unit test in `tests/local/test_StateUtahBusiness.py` checks distinct same-day orders, shared link collisions, repeated bytes, and refusal and redirect propagation. An EX131 replay exercised all 42 archived rows against the original PDFs and native text extraction format.
- Blast radius: One court and one scheduler source. Revert the source package selection and disable the native source under the established freshness lock. Preserve verified originals and keep every ambiguous row visible in the sweep evidence.
