# Native state source membership repair

This source overlay supplies the deployed state package declaration and the already installed Fairfax opinion-letter module. It adds the Fairfax declaration to the combined package that was running on December 18. The installed module is identical to the reviewed Fairfax module in the existing paired release. The other declarations are preserved byte for byte. The combined runtime uses the existing deployed native modules and court registry.

Native-Code-First Review:

- Need: Restore the three previously reviewed native collector admissions to the scheduled source inventory.
- Search: Inspected the installed state package `juriscraper/opinions/united_states/state/__init__.py`, the existing native `juriscraper/lib/importer.py`, the existing engine source-inventory command, the running court registry and the public Fairfax collector module.
- Native option: Configure native package discovery and the existing court `in_use` and `has_opinion_scraper` attributes. The installed native collector implements the Fairfax register and its existing reviewed receipt.
- Gap: The combined state package omitted the Fairfax collector declaration; two Alabama Judiciary sources share a disabled native court flag, and the Fairfax native court row remains disabled and inactive.
- Decision: Reuse the existing native source discovery and court metadata guard by adding one declaration to the combined deployed list and admitting the two existing court identities under the normal writer lock.
- Duplication check: No separate collector, transport, query engine, court identity or index is introduced. The copied Fairfax file is the existing exact deployed source for the native overlay distribution.

Root-Cause Review:

- Symptom: The December 18 source revision gate reported three missing reviewed modules although their exact pinned files were installed.
- Root cause: The native source membership invariant combines the package declaration, court registry identity and scraper-enabled flag. The preceding paired release installed module digests without completing the corresponding admission steps.
- Evidence: The actual production source inventory marks both Alabama Judiciary sources disabled. The Fairfax source is absent from the declared state package and its exact registry row has both flags false. The installed combined declaration has SHA-256 207e27db5e4e015ba5b8a3ece1ce04bc12c0293905e46d86516865214790ba9a; the existing Fairfax module has SHA-256 f8d6ef851c3ca45e3dad1155b1c955df26561d426b2c7e1b907a6d4e6fe9622e.
- Scope: The affected class is the two reviewed Alabama Judiciary register modules and the selected Fairfax Circuit Court opinion-letter archive. All other existing declarations, public source scopes, and registry identities remain available.
- Fix strategy: Restore the native source membership contract by adding the missing package declaration and using the existing guarded native Court metadata update for the two exact identities.
- Regression test: Isolated EX131 native module discovery compared 224 prior state sources with 225 candidate sources and confirmed only Fairfax was added. The native source-inventory test verified all three disabled before and enabled after simulated metadata admission, exact court registry aliases and unchanged other declarations.
- Blast radius: One combined package declaration and two acquisition metadata rows. Verify native source inventory after the paired activation, with transactional registry rollback and the recorded declaration preimage available under the existing locks.

Deployment uses the existing paired scraper/registry runtime. This is an incremental source offer, so retain the other published module source offers and existing package composition. The registry admission is performed by the native engine's existing model and management command. No independent source corpus is required.
