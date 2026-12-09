# Minnesota archive pagination

Native-Code-First Review:
- Need: Recover all recent Minnesota decisions when a release spans multiple archive pages.
- Search: Reviewed `juriscraper/opinions/united_states/state/minn.py`, the sister adapters, the common `AbstractSite._download`, and archived publisher markup from the December 7 production sweep.
- Native option: Reuse Minnesota's native row parser, the official search continuation links, existing publisher visit-window guard and delay, and the installed native corpus writer.
- Gap: The row parser stops at the first ten listings even when the publisher counts and links additional results.
- Decision: Extend the shared archive adapter to follow the publisher's cursor for the current overlap or a requested backfill range, checking result ranges before proceeding.
- Duplication check: The source registry, PDF downloader, corpus writer, and report paths remain the existing implementation.

Root-Cause Review:
- Symptom: The native December 7 receipt reported ten results for a 328-result nonprecedential search. A publication batch larger than one page can be partially invisible from a green scraper receipt.
- Root cause: The underlying source traversal defect is in the Minnesota adapter. It finds the publisher's result count, logs a page-size warning, and parses one page without following the next-link cursor.
- Evidence: The sealed December 7 page includes a numbered result range and a next link. The Minnesota Court of Appeals published 24 December 7 nonprecedential decisions and four order opinions in its separate release lists.
- Scope: The affected class spans the three existing Minnesota opinion adapters. It retains first-page results for sparse releases, completes the requested recent overlap and historical query windows, and keeps publisher refusal or unstable inventory incomplete.
- Fix strategy: Preserve the source cursor invariant by advancing through the public endpoint using only its advertised continuation parameters. Check sequential ranges, dates and original identities, and retain the visit-window and pacing limits. Stop on a publisher challenge on the landing page before issuing a search request.
- Regression test: The unit test suite in `tests/local/test_minnesota_archive_pagination.py` covers a 24-decision release spanning three pages, date boundaries, explicit archive ranges, invalid cursors, repeating originals, a challenge on the landing page, and a window that closes between pages.
- Blast radius: The shared Minnesota list parser changes. The native repository pin can be reverted without changing the opinion database schema, refresh checkpoints, provider watermarks, or the existing source registry.

## Live continuation on December 9 UTC

Native-Code-First Review:
- Need: Follow the next link emitted by the live nonprecedential archive at the publisher's required pace.
- Search: Reviewed the captured publisher HTML, the existing cursor parser, and the shared `add_delay` helper.
- Native option: Parse the outer URL with the standard-library parser and keep using the native downloader and delay helper.
- Gap: The restored parser required a query-only link. The live page used an absolute URL to the same endpoint. The helper's random range is empty with zero deviation.
- Decision: Accept the absolute link only for the configured public endpoint and configure a nonempty delay range with the existing five-second minimum.
- Duplication check: The established HTTP request, robots checks, cursor verification, and issuance-date boundary still own the traversal.

Root-Cause Review:
- Symptom: The scheduled recovery indexed three precedential rulings and stopped on the first nonprecedential results page.
- Root cause: The published next link was absolute. The next request would also have failed because the pacing helper calls `randrange` with equal bounds at zero deviation.
- Evidence: The live response reports rows 1–10 of 331 and links to the existing `mn.gov/law-library/search/` endpoint. The standalone production capture reproduced the zero-deviation exception.
- Scope: Allow query-only and exact endpoint links. Keep cross-origin targets, alternate paths, fragments, invalid tokens, changing totals, duplicates, and access refusals outside the acceptance path.
- Fix strategy: Validate the outer URL before extracting its query. Use a one-second jitter so the native helper waits five or six seconds.
- Regression test: Exercise a live absolute-link capture, both supported link forms, real native delay calculation, invalid targets, and invalid continuation evidence on EX131.
- Blast radius: Minnesota opinion streams share this module. The native source route, PDF ingestion, writer locks, and checkpoint behavior remain in place.
