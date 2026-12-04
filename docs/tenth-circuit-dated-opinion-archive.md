# Tenth Circuit dated opinion archive

The official daily RSS feed contains only the court's current Mountain-calendar
day. The nightly sweep can reach it before the court publishes that day's
opinions. The public dated search exposes the originals across calendar days.
The supplement searches the seven preceding Mountain-calendar dates and follows
the publisher's pagination within that date range. It keeps the RSS feed and
its explicit publication labels in place.

The archive supplies the filed date, case name, docket, lower court, and
official PDF. It does not supply precedential status. The native worker receives
`Unknown` for archive rows and keeps its existing opinion when the native
duplicate check finds matching bytes. For consolidated results the primary
docket is the one outside the secondary docket's emphasis tag, as in the feed's
first-docket contract.

Native-Code-First Review:
- Need: Recover published court originals after the same-day RSS window closes.
- Search: Checked ca10.py, OpinionSiteLinear.py, AbstractSite.py, the native cl_scrape_opinions.py duplicate path, the installed native scraper package and its stock ca10.py in site-packages, and the publisher's daily and dated opinion endpoints.
- Native option: The official dated opinion search and the existing native downloader, scraper registry, opinion metadata model, duplicate checker, and indexing jobs.
- Gap: The daily RSS provides no multiday selection and the scraper registry has no Tenth Circuit dated adapter.
- Decision: Extend the appellate registry with a source for the dated court search using the native linear parser and complete-iteration duplicate policy.
- Duplication check: The daily feed retains its operation and both publisher views share the same native ingestion, corpus, and indexing contracts.

Root-Cause Review:
- Symptom: The overnight run saw zero releases on December 4, 2026, and needed a later recovery for nine official decisions.
- Root cause: The RSS contract is Mountain-calendar day only. The nationwide schedule reaches it hours before posting and its next pass reads a different day.
- Evidence: The scheduled court-runs.json recorded zero on December 4. The dated court response included all nine releases from that date. Captured dated search HTML also returned a second page for a wider range and a distinct empty-results structure for November 29.
- Scope: The Dated Opinion bulletin path of the Tenth Circuit, including consolidated dockets, ordinary slip originals, multiple pages, empty dates, and malformed responses.
- Fix strategy: Schedule the existing native scraper with the supplemental dated source, and require date scope, a clean result or explicit empty marker, official document URLs, and complete same-query pagination.
- Regression test: Run archive unit tests and a mounted canary with captured multipage, empty, and ordinary court HTML on EX131.
- Blast radius: One appellate source module uses the current registry and worker. Restore the previous package selection to roll back future sweeps.
