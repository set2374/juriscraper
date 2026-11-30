# Rhode Island Traffic Tribunal and Workers' Compensation public decisions

Native-Code-First Review:
- Need: Include separately published Workers' Compensation and Traffic Tribunal decisions in the nightly Rhode Island source sweep.
- Search: Checked juriscraper/opinions/united_states/state/risuperct.py, juriscraper/opinions/united_states/state/ridistct.py, the installed PDF extraction service, and native opinion and index admission.
- Native option: Reuse the Rhode Island public-judiciary register, pagination and PDF downloader; use the native document text and OCR service and existing per-URL checkpoint.
- Gap: The registry and sweep omit two active state sources. Their docket formats differ, including multi-decree Compensation PDFs and Traffic Tribunal municipal and state docket prefixes.
- Decision: Extend the existing Rhode Island source adapter with each official court facet and its caption checks. Reuse shared OCR and signed-date receipts.
- Duplication check: Existing publisher pagination, native document extraction, opinion ingestion, and indexing stay on the same execution path.

Root-Cause Review:
- Symptom: The Library's national coverage census omitted two current state courts with hundreds of official public PDF listings.
- Root cause: The source registry lacked stable court IDs and the native source contract had no adapter to enumerate either court's judicial register.
- Evidence: Conserved publisher pages contain 349 Workers' Compensation and 581 Traffic Tribunal unique URLs. Signed PDF captions show separate Compensation dockets in one bundle and distinct Tribunal appeal prefixes. Three Traffic Tribunal files show a signed date one day earlier than the listing.
- Scope: The change covers current public opinions, decisions and published orders from these two source facets. Historical undated rows, missing metadata, and documents whose signed identity cannot be corroborated require source review.
- Fix strategy: Register the two state courts and extend the existing source contract to corroborate the signed court and dockets present in the returned original. For confirmed publication-date discrepancies, use the established reviewed-byte receipt workflow.
- Regression test: Exercise bundled dockets, a municipal-versus-state Traffic Tribunal docket, wrong party and date, isolated native Doctor OCR and exact retained publisher PDFs on EX131.
- Blast radius: The scoped modules inherit existing publisher controls. No data migrations or product cutover are necessary. Deployment requires the paired court-registry release and the normal production source and API canaries.
