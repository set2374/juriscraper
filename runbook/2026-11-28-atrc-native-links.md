# Court register link normalization in the native downloader

Native-Code-First Review:

- Need: Admit the same publisher detail URL whether the native HTML parser has already normalized its relative link or not.
- Search: Inspected installed package `juriscraper/AbstractSite.py`, `juriscraper/lib/html_utils.py`, `juriscraper/opinions/united_states/federal_special/atrc.py`, and the targeted EX131 production journal.
- Native option: Use the same standard URL resolver already used for pagination and verify the canonical same-origin path.
- Gap: The adapter accepted only a relative register href; the native initial download rewrites it to the absolute court URL.
- Decision: Extend the existing strict identity check to the canonical URL after standard resolution.
- Duplication check: Native HTML download and hosting rules are retained. No alternative scraper or exception route is required.

Root-Cause Review:

- Symptom: The native targeted launch refused the first judicial record before import, while tests with parsed HTML passed.
- Root cause: The native source contract normalizes initial listing links to absolute URLs. The adapter's register parser validated the raw relative representation.
- Evidence: The production native traceback and `juriscraper/AbstractSite.py` show the link rewrite before `_process_html`. EX131 tests replay the public archived pages through the actual downloader and also exercise the foreign origin counterexample.
- Scope: Court decision detail links on the same source origin and exact opinion path. Cross-origin links, wrong paths, unexpected filing dates, and mismatched detail pages remain refusals.
- Fix strategy: Normalize before checking the canonical source contract, and run the source fixture through the native HTTP and HTML entry point.
- Regression test: `tests/local/test_atrc_orders.py` exercises the native downloader and rejects a foreign origin. The EX131 archive transport verifies all 17 exact publication identities.
- Blast radius: The targeted canary rolled back the activation before import. Re-enable only after native inventory, index and authenticated full-text checks pass.
