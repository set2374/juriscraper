# Delaware public trial decision registers

The Delaware Judiciary publishes separate [Family Court](https://courts.delaware.gov/opinions/List.aspx?ag=Family%20Court) and [Justice of the Peace Court](https://courts.delaware.gov/opinions/list.aspx?ag=justice+of+the+peace+court) decisions and orders. The registers list only the decisions the judiciary chose to publish. The adapter reads their published year and page parameters, confirms the requested court, and reuses the native Delaware row parser and PDF intake. The nightly source checks the current and preceding revision years. The native backscraper accepts explicit four-digit revision years for historical work.

The EX131 fixture replay reconciled 73 Family Court and 31 Justice of the Peace decisions for 2025 and 2026. It confirmed an older positive year, a valid empty year, a 20-row second page and rejection of a different court, truncated page, and non-PDF body. Library activation must establish the existing Family Court identity and the new local Justice of the Peace Court identity before enabling both sources. The original body and docket, decision date, court identity and text visibility must be verified after intake.

Native-Code-First Review:
- Need: ingest the Family Court and Justice of the Peace court decisions that the Delaware Judiciary makes public through its opinions-and-orders register.
- Search: checked delaware.py, delctcompl.py, delsuperct.py, OpinionSiteLinear.py, the installed native parser on EX131, the published register's browser form and the production court inventory.
- Native option: extend the existing Delaware listing parser, native download and original-file checkpoint path. Reuse the native Delaware court identities and standard public year and page parameters.
- Gap: the installed Delaware siblings cover Supreme, Chancery, Superior and Common Pleas. Both separate public registers are absent. Their default first page drops three 2026 Family decisions.
- Decision: extend the native Delaware adapter with a shared register guard and two court-specific configurations. Keep the official public count and existing ingest sequence and OCR.
- Duplication check: the existing Delaware case parser still creates every result. The guards provide court and pagination checks without a second database, loader or background job.

Root-Cause Review:
- Symptom: the current register has 28 Family Court and 15 Justice of the Peace cases. The local family corpus stops in 2015, and the Justice of the Peace court identity is absent locally.
- Root cause: native source enumeration omits two separate courts that publish decisions in the same existing Delaware Judiciary source, while the default page size only serves 25 rows.
- Evidence: the primary publisher returned both 2026 registers and a separate 45-result 2025 Family register through its public year and page queries. The production court query verified missing or stale data for these court IDs.
- Scope: the affected class is public judicial orders placed in either register. Private Family Court dockets and documents remain outside the publication channel. The native types for other Delaware courts are unaffected.
- Fix strategy: reuse the native Delaware row parser and verify the court, published count and every numbered page before producing decisions. Keep the signed source filenames, docket numbers and release dates.
- Regression test: run the EX131 test-register.py fixture replay using real public source pages for both current registers, positive and empty historical results and a second page. Reject missing pages, another court or a non-PDF body.
- Blast radius: two source modules and a common public-list subclass. Existing provider checkpoints and other Delaware parsers are unaffected.
