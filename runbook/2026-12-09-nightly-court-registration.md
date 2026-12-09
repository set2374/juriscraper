# Nightly court source registration

This release restores the Tenth Circuit dated archive, both Ninth Circuit
catalogues, Arizona Tax Court, Miami-Dade circuit appellate opinions, four
Rhode Island courts, and Utah Business Court. The restored modules match
their bytes in the December 7 production sweep. Keep the existing engine,
court registry, and source exclusions when deploying this scraper package.

## Native-Code-First Review:

- Need: Restore the existing ten nightly court modules after the prior runtime bundle omitted them.
- Search: Examined `juriscraper/lib/importer.py`, the appellate and state `__init__.py` registries, and the installed scraper package on EX131 against production run inventories.
- Native option: Reuse the deployed Juriscraper modules, their existing registration mechanism, and the current native sweep. Every restored adapter already ran in production.
- Gap: Later runtime bundles were assembled from a source checkout that omitted separately deployed modules and their registration entries.
- Decision: Reuse the exact previously deployed adapter bytes and their registrations within the active package.
- Duplication check: There is one native source path per restored module. No alternate crawler, writer, or scheduler is added.

## Root-Cause Review:

- Symptom: The December 8 nightly native run no longer started ten previously scheduled court modules, including the Ninth and Tenth Circuit archives.
- Root cause: The source registration invariant in `juriscraper/lib/importer.py` depends on a complete installed package. The new package inherited the base Git tree but did not carry forward modules deployed separately.
- Evidence: The December 7 and December 8 production inventories and byte comparison of both installed source trees show the missing files and registration entries.
- Scope: The affected class is previously approved native adapters lost when the runtime package changed. Counterexamples include Michigan's child reporting identity, which uses the existing statewide adapter, and Indiana's prohibited portal, which remains excluded.
- Fix strategy: Restore the complete source-module registration invariant by bringing forward the verified adapter files in the current package. Verify the compiled nightly module list against the preceding runtime before changing the scheduler path.
- Regression test: EX131 `verify-sources.py` compares the full native module list against the active baseline, checks the restored bytes and class imports, and parses the captured Tenth Circuit dated archive fixture.
- Blast radius: The change restores previously active sources while retaining current fixes and the court registry. Reverting the scraper path restores the preceding package without touching corpus data or checkpoints.
