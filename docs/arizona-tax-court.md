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

The two e-signature dates match the archive’s ruling dates. The original linked for docket TX2012-000883 remains unresolved. The native command can retain valid originals from the same run and keep the missing document visible. The archive provides evidence for its posted selections.
