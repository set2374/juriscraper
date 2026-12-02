# Missouri opinions saved by hand

Missouri Court Operating Rule 2.02(c), effective July 1, 2026, prohibits automated collection from any Missouri judicial website. Upstream comments out `mo` and the three `moctapp_*` modules, and the Library records the Missouri courts as unavailable official sources. Stephen ruled on 2026-12-01 that the opinion PDFs are saved by hand. The Library lists the cases from The Missouri Bar's weekly case summaries (`scripts/read_missouri_bar_cases.py`), a person saves each linked PDF, and `scripts/parse_missouri_saved_opinions.py` checks every file against its case and writes a manifest.

`mo_saved` and `moctapp_saved` read that manifest. Each case keeps the court's own PDF address as its download URL, and the module returns the saved bytes after checking the manifest's SHA-256. The modules make no network request. They are not in the package `__all__`, so the nightly sweep never imports them. They run by module path when a batch is ready.

Native-Code-First Review:
- Need: Load Missouri Supreme Court and Court of Appeals opinions decided since 2026-06-24 through the same native intake as every other state court, without automated access to a Missouri judicial website.
- Search: Checked `juriscraper/opinions/united_states/state/mo.py` and `moctapp_*.py` (disabled in `state/__init__.py`), `juriscraper/OpinionSiteLinear.py`, `juriscraper/AbstractSite.py` (`_download`, `download_content`, test-mode local reads), `juriscraper/lib/importer.py` `build_module_list`, `risuperct.py` and `tests/local/test_risuperct.py`, and the engine's `cl_scrape_opinions.py`, `DupChecker.py` and `utils.py` in the separately operated CourtListener fork. That command calls `site.download_content` for every case, checks SHA-1 duplicates, then makes the docket, cluster and opinion, extracts text and indexes. INSTALLED CAPABILITY: `pyproject.toml` and `uv.lock` already provide httpx and `typing_extensions`; nothing is added.
- Native option: The engine's `cl_scrape_opinions` with an `OpinionSiteLinear` site, as `risuperct` uses it. The site overrides the existing `_download` and `download_content` hooks to read local files. Juriscraper's own test mode reads local files the same way.
- Gap: Every existing Missouri module lists and downloads from courts.mo.gov. No site reads opinions a person saved.
- Decision: write-new: two small site modules (one source class plus a one-line Court of Appeals subclass) that read the Library's checked manifest. No engine command, staging format, importer or identity path is added.
- Duplication check: Listing, saving and checking happen in the Library. Duplicate checks, native identities, text extraction, citation parsing, indexing and embeddings stay on the engine's existing `cl_scrape_opinions` path. The modules duplicate none of it.

Root-Cause Review:
- Symptom: The Library holds no Missouri opinion decided after 2026-06-23. CourtListener has none after 2026-06-24, and the nightly native sweep excludes Missouri.
- Root cause: The source invariant failed: the only Missouri sources are scrapers of courts.mo.gov. Rule 2.02(c) prohibits that collection, and the site now serves a Cloudflare challenge. Nothing let opinions obtained another lawful way enter the native intake.
- Evidence: `state/__init__.py` comments out the four Missouri modules. The Library's `config/unavailable_official_sources.json` cites Rule 2.02(c) for all five Missouri court identities. The Bar's weekly posts link 274 cases for the weeks 2026-06-12 through 2026-11-19.
- Scope: Supreme Court and Court of Appeals opinions and summary orders saved by hand and listed in a checked manifest. A file that does not match its manifest digest, a non-court URL, a file outside the manifest's folder and a status other than Published or Unpublished are refused. Cases the Bar does not list (most Rule 84.16(b) orders) are out of scope.
- Fix strategy: Read the general class (any checked local original) through the existing source boundary (`_download` and `download_content`), so every downstream native step applies unchanged.
- Regression test: unit tests in `tests/local/test_missouri_saved.py` cover per-court filtering, the court ids the engine derives, summary-order status and per curiam, refusal of a changed or unlisted file, refusal of a non-court URL, a path outside the folder or an unrecognised status, no network request, and exclusion from the nightly package list.
- Blast radius: Two new modules that run only by name. The deployed native package pin must include this commit before an operator can run them. Rolling back means removing the commit from the pin; opinions already loaded stay as ordinary native rows.

## Google Scholar records through SearchAPI (2026-12-01)

Stephen wants the Missouri gap loaded without clicking 400+ links, and the court's file host now returns a Cloudflare 403 to the Library's server. The Library therefore fetches each decision's Google Scholar case record through SearchAPI (`engine=google_scholar_case_law`) and writes it beside the manifest as an HTML file. Some of these decisions, such as most Rule 84.16(b) orders, never appear in the Bar's summaries and so have no court URL.

Native-Code-First Review:
- Need: Load a Missouri decision from its Google Scholar case record, under that record's own address, through the same engine intake as a saved court PDF.
- Search: Checked `juriscraper/opinions/united_states/state/mo_saved.py` (court-URL and PDF checks only) and its tests in `tests/local/test_missouri_saved.py`, plus the engine's text extraction, which sends any downloaded document to the extraction service and keeps HTML as HTML. INSTALLED CAPABILITY: `pyproject.toml` and `uv.lock` (nothing added).
- Native option: The existing `mo_saved` manifest reader and its `download_content` override.
- Gap: The module admits only a courts.mo.gov `file.jsp` URL with PDF bytes. A Scholar record is HTML under `https://scholar.google.com/scholar_case?case=<caselaw_id>`.
- Decision: extend `mo_saved` in place. A Scholar entry must carry its `caselaw_id`, its URL must be exactly the Scholar address for that id, and its bytes must be an HTML document that matches the manifest digest. A court entry is unchanged.
- Duplication check: The existing path is `mo_saved`'s own manifest reader. No second module or intake is added; `moctapp_saved` inherits the change.

Root-Cause Review:
- Symptom: Scholar case records for the Missouri gap could not enter the intake, because the module refused any non-court URL and any non-PDF bytes.
- Root cause: The source invariant tied every Missouri original to a saved court PDF, but the court's host is now unreachable for the server and some decisions have no court URL in the list.
- Evidence: `mo_saved._process_html` rejected URLs without the court prefix, and `download_content` rejected bytes without `%PDF-`. The SearchAPI case record for Nave v. Barnes-Jewish Hospital (caselaw_id 588480170213830289) prints the docket, the filing date, the panel and the full opinion.
- Scope: The class is every manifest entry with a Scholar record. It is bounded so that a record must be HTML under its own id's address; a PDF in its place, an id that disagrees with the URL, and a court URL carrying an id are refused.
- Fix strategy: Extend the module's source invariant: each entry's address names its source (court or Scholar), and the bytes must be that source's format and the manifest's digest.
- Regression test: Unit tests `test_a_scholar_record_loads_as_html_under_its_scholar_url` and `test_a_scholar_record_must_be_html_and_keyed_by_its_id` in `tests/local/test_missouri_saved.py`, alongside the existing court-PDF tests.
- Blast radius: Only the two Missouri modules, which run by name. Court-PDF entries behave as before. Rolling back the pin restores PDF-only intake.
