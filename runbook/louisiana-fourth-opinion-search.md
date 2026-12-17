# Louisiana Fourth Circuit opinion search

The court now publishes the month selector and the opinion and writ disposition results at [its public search page](https://www.la4th.org/Search.aspx). The installed collector's prior home-page destination returned zero December rows once its normal outbound route recovered. Submitting the same native month search through the published form returned 52 links on December 17, 2026. The new format labels the parties, adds a screen-reader-only separator, and labels dates according to the kind of disposition. The previous parser raised an exception on the first result from that form.

## Native-Code-First Review:

- Need: Restore collection of the Louisiana Fourth Circuit's official monthly opinions and writ dispositions.
- Search: Checked the installed Juriscraper package at base `67408f3190ca466d89bc268894dcc387e7bfb88d`, its existing Louisiana Fourth Circuit module, native month and year form parameters, inherited request and metadata handling, the publisher's current search page, and the previous archive fixture.
- Native option: Keep Juriscraper's existing Louisiana Fourth Circuit source module, ASP.NET form post, monthly back-scrape schedule, title cleanup, and the existing engine's opinion intake.
- Gap: The home page no longer yields the official result cards and the old selector expects unlabeled party paragraphs and a single type of opinion date and document link.
- Decision: Point the existing collector at the published form and update its existing card extraction to read the demonstrated formats.
- Duplication check: There is one collector, one form command, and the existing downstream file qualification and duplicate checks. This change adds no alternate retrieval path or service.

## Root-Cause Review:

- Symptom: The native collector could return a successful empty month even though the court currently lists recent published decisions.
- Root cause: The court moved the monthly search off its home page and changed the card markup. The native parser still expected the old unlabeled format.
- Evidence: The prior destination yielded zero rows. The canonical search returned 52 separately linked results after the same request transport recovered. The prior parser failed against the captured official cards.
- Scope: The existing Louisiana Fourth Circuit collector, including current accessible cards, legacy cards and separate documents on the same docket. Writ dispositions without an explicit precedential designation carry Unknown. An ambiguous date, invalid card, or offsite PDF remains a failure.
- Fix strategy: Use the court's published search URL. Read party labels and the appropriate date while preserving the visible separator and each independently linked PDF.
- Regression test: The native legacy fixture must preserve the exact normalized prior output. The 52 official current links must survive replay, including 20 writ dispositions. Synthetic cases require distinct same-docket PDFs and reject an offsite or incomplete result.
- Blast radius: One native scraper module and its regression coverage. Deployment can replace just this module under the existing sweep and scheduled writer locks. Restoring the exact retained predecessor reverses the change.
