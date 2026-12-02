# Arizona Tax Court decision archive

The Arizona Tax Court posts selected rulings by subject in its [decision archive](https://superiorcourt.maricopa.gov/departments/superior-court/tax/tax-decisions/). The archive gives the ruling date, docket, and caption and describes the posted copies as unpublished under Rule 17(c). Two documents each identify two companion dockets. The adapter retains the paired docket label and one PDF per source URL.

```text
Native-Code-First Review:
- Need: Reconcile the Arizona Tax Court's posted rulings to native case identities and originals every night.
- Search: Reviewed juriscraper/opinions/united_states/state/indtc.py, the Arizona appellate modules, the installed site-packages/juriscraper/OpinionSiteLinear.py helper, and cl/scrapers/management/commands/cl_scrape_opinions.py.
- Native option: Use the linear parser, native URL normalization and date sort, original checkpoints, native storage and indexing.
- Gap: Existing Arizona appellate and Indiana tax adapters serve other courts and cannot read this subject-grouped archive.
- Decision: Extend OpinionSiteLinear with one registered court adapter and report malformed originals through the existing retry path.
- Duplication check: The engine retains responsibility for original storage, extraction, privacy, citations, and search indexing.

Root-Cause Review:
- Symptom: The source census has no Arizona Tax Court adapter and the newest of 64 local cases dates to May 4, 2010.
- Root cause: The native registration contract omits the court's subject-grouped PDF archive and the court's scraper flag was off.
- Evidence: EX131 verified 188 listed URLs, 187 authentic PDFs, and zero collisions with retained cases by hash or nearby identity.
- Scope: The affected class is Arizona Tax Court rulings in the official archive. It includes combined docket labels, recent postings, and a dated link that redirects to the homepage.
- Fix strategy: Use the official source's docket, caption, and ruling date contract across subjects. Recheck the original URLs by native checkpoint and reject a homepage or publisher access refusal before ingestion.
- Regression test: tests/local/test_ariztaxct.py covers parsing, duplicate rejection, normalized links, portal responses, and access refusal. The EX131 fixture replay covers all 188 official links.
- Blast radius: Activate the registered source under the native sweep and corpus writer locks. Revert the package pin and court flag to roll back configuration.
```

The two e-signature dates match the archive’s ruling dates. The archive provides evidence for its posted selections.

The native checkpoint uses the public PDF URL, docket and ruling date. When the catalogue still links to a retired file but the same court's clerk publishes the decision at a new URL, a verified replacement supplies the new URL and a SHA-256 for the original. The adapter checks the replacement against the catalogue's complete decision identity and checks the bytes on download. A corrected catalogue link to that same PDF keeps the checkpoint stable.

For docket TX2012-000883, the original catalogue link redirects to an HTML page. The [clerk's minute entry](https://courtminutes.clerkofcourt.maricopa.gov/docs/Tax/042014/m6256896.pdf) identifies the parties and docket and contains the April 10, 2014 ruling on page two. The April 14 electronic filing stamp is distinct from the ruling date used by the catalogue. The full three-page clerk PDF is retained.

```text
Native-Code-First Review:
- Need: Load a court-verified replacement for a retired archive URL and retain the native checkpoint on nightly replay.
- Search: Reviewed the Arizona archive adapter, the linear downloader, the native published-original checkpoint, and the Library's source inventory and repair scripts.
- Native option: Keep the existing archive parser, native download and checkpoint, original storage, extraction and indexing.
- Gap: The catalogue points to a retired file and there is no source URL replacement in the native checkpoint.
- Decision: Resolve verified replacements in the source adapter before native ingestion.
- Duplication check: The same native writer and checkpoint handle ordinary and relocated originals. No additional collector is used.

Root-Cause Review:
- Symptom: A listed Arizona Tax Court ruling repeatedly fails PDF intake.
- Root cause: The official catalogue retains a retired URL that now redirects to a landing page.
- Evidence: The catalogue identity matches the clerk's April 10 ruling and the clerk PDF is bound to its SHA-256.
- Scope: Covered replacements share the official catalogue docket, ruling date and caption. A refusal response or a conflicting identity remains an error.
- Fix strategy: Resolve the verified clerk URL before the native checkpoint, check the downloaded bytes and preserve the archive date.
- Regression test: Exercise direct and retired URLs, duplicate rows, conflicting identities, changed PDF bytes, and refusal behavior.
- Blast radius: The Arizona source module only. Roll back by restoring its prior package pin. Previously ingested native records retain their stored originals.
```
