# Lehigh County public posting discovery

Native-Code-First Review:

- Need: Collect public opinion links by posting date so the nightly process can catch opinions uploaded long after filing.
- Search: Reviewed `juriscraper/PublisherOriginalSite.py`, `juriscraper/AbstractSite.py`, and `juriscraper/opinions/united_states/state/pactcomplcarbon.py` and their installed httpx and lxml dependencies on EX131. Inspected the Lehigh public search form. The production registry has a Lehigh court row and no matching scheduled scraper.
- Native option: Reuse the existing transport for the public form GET, robots policy, pacing, access-denial handling, and validation of court-hosted PDF locations. Use the native PDF qualification, checkpoints, and ingestion when the controller is wired.
- Gap: The court requires a keyword search through a public POST form, reports different result counts for zero, one, and multiple matches, and returns paginated listings. The existing archive adapters use different publisher protocols.
- Decision: Extend the native transport with a source-specific discovery adapter to the scraper fork. Retain each PDF link separately so the next stage can verify the court, docket, judge, date, and any same-day companion orders against the document.
- Duplication check: No independent writer, corpus parser, report process, or checkpoint store is introduced.

Root-Cause Review:

- Symptom: A recent-filing window missed Lehigh orders added recently to the court website.
- Root cause: The publisher's source data model uses independent posting and filing date fields. At least three documents posted at the end of November or start of December were filed in September. Two documents on one docket on the same date concern different rulings.
- Evidence: Bounded filing-date search returned 12 links. The same date range searched by posting date returned 15 links, including the three September filings. Public results explicitly enumerate pages. The court returns an explicit no-match notice and a singular notice as separate formats.
- Scope: The affected class is matching public Lehigh postings. The keyword index cannot establish coverage of every issuance or every PDF in the court archive.
- Fix strategy: Apply the publisher source invariant by querying posting dates, confirming the echoed filters and result ranges, verifying the count over every page, and preserving distinct original URLs. Reject changes in total count, repeated links, or redirects and refusals.
- Regression test: The EX131 test in `tests/local/test_lehigh_publications.py` exercises late filings, distinct original URLs on the same docket, pagination, empty and singular responses, scope mismatches, and publisher refusals. Recorded public responses check the three-page result against the single-page result.
- Blast radius: The adapter is callable for discovery. It has no effect on the scheduled sweep until the controller and its coverage report are wired to this source.

## Native original qualification

Native-Code-First Review:

- Need: Bind the exposed posting URL to a public trial decision prior to native writing, and reuse native receipts for previously indexed files.
- Search: Checked `juriscraper/opinions/united_states/state/pactcompllycomi.py`, `juriscraper/PublisherOriginalSite.py`, and the installed source-engine `cl/scrapers/management/commands/cl_scrape_opinions.py` linked-original and checkpoint methods on EX131.
- Native option: Extend the installed PublisherOriginalSite and existing linked-original worker for court identity, PDF download, extraction, and checkpointed native publication handling.
- Gap: The Lehigh publisher uses a new caption layout, two formats for criminal dockets, consolidated captions, and official filing dates that sometimes supplement blank days in its public PDF copies.
- Decision: Extend the native linked-original source with the court-specific docket and order witness. Publish the source's limited scope through the existing inventory interface.
- Duplication check: No separate scheduler, extractor, native writer, checkpoint, or coverage report is required.

Root-Cause Review:

- Symptom: Public keyword discovery can return different documents under the same docket and date, while some county listing dates postdate the order and some listed criminal numbers omit the CR prefix.
- Root cause: The source register and PDF have complementary parts of the decision identity. The native invariant requires binding the original before acknowledging a checkpoint. A keyword result is weaker than a complete publisher inventory.
- Evidence: EX131 matched nine exact court documents using the native identity rules in layout and raw text formats. Some are consolidated and one tested pair has different orders under one docket and filing date.
- Scope: Lehigh Court of Common Pleas judicial orders with a bounded caption and a corresponding public listing. Conflicting court, docket, date, judge, and access cases stay held. The native same-day edition check still applies.
- Fix strategy: Reuse the source posting date scope and native checkpoint contract, bind the filing date to the court's exact linked order, and leave scope-limited publication coverage visible in the census.
- Regression test: The unit test in `tests/local/test_lehigh_trial_register.py` covers civil consolidation, exact filing dates, docket aliases, incompatible original evidence, and previously stored originals. EX131 exercises the public archive evidence in two text formats.
- Blast radius: Only the Lehigh registration and discovery and qualification adapter change. The shared transport and existing courtesy and privacy handling are retained. Rollback disables the source and restores the preceding native overlay.

## Distinguish order and filing dates and property impoundment

Native-Code-First Review:

- Need: Admit orders whose published filing date follows a matching signed order and distinguish a vehicle impoundment from a restricted record.
- Search: Reviewed `juriscraper/opinions/united_states/state/pactcompllehigh.py`, the native linked-archive date bound and the exact EX131 extraction and checkpoint evidence for the seven holds.
- Native option: Extend the existing docket, date and access checks in the Lehigh source. Reuse the native controller's three-day signing-to-filing bound.
- Gap: The source compared signing and filing dates as one field and interpreted the single word impounded as a restriction even when the document plainly described a vehicle seized by police.
- Decision: Extend the source date and access checks using the official publisher's labeled filing date, a bounded signed date, and a narrowly recognized property sentence.
- Duplication check: No source, corpus reader, policy service, writing strategy or exception list is added.

Root-Cause Review:

- Symptom: The first EX131 Lehigh run held seven postings. Two opinions matched the docket but were held on order date or the word impounded.
- Root cause: The source binding invariant collapsed the independent issuer date and public filing date. Its policy grammar failed to distinguish police conduct involving property from a court's restriction of records.
- Evidence: Native document extraction confirmed an order date one day before its registry filing date and a vehicle impoundment sentence spanning a page break. Three other originals include explicit instructions sealing confidential reports.
- Scope: The affected class is plainly stated vehicle impoundment, and exact Lehigh register filings following signature by up to three days. A future signature, a date further away, an unrelated docket, and record restrictions remain holds.
- Fix strategy: Preserve the signed-order witness while keeping the register's explicitly labeled filing date. Ignore only ordinary vehicle impoundment syntax in the access check. Preserve native duplicate and same-day guards.
- Regression test: The unit test covers a next-day filing, future and out-of-window dates, page-boundary vehicle impoundment, and record impoundment or sealing controls. EX131 replays the actual held documents.
- Blast radius: Only Lehigh's native qualification module changes. Its publisher scope and enabled source identity remain unchanged. Rollback restores the earlier exact source path.

## Account for independently verified duplicate publication links

Native-Code-First Review:

- Need: Account for two official publication links to the same decision without writing a second native decision or confusing it with separate same-day orders.
- Search: Reviewed `juriscraper/PublisherOriginalSite.py`, `juriscraper/opinions/united_states/state/pactcompllehigh.py`, Delaware's receipt in `juriscraper/opinions/united_states/state/delsuperct.py`, and the installed source-engine command `cl/scrapers/management/commands/cl_scrape_opinions.py` on EX131, including its linked-original checkpoint and same-day edition handling.
- Native option: Extend the existing Lehigh edition-receipt and discovery path, reusing the bounded court transport and existing docket and filing-date checks. Keep the native controller's exact original and checkpoint handling.
- Gap: Lehigh's alternate link can point to a separately serialized PDF with a different hash and a listing under another docket in the same joined order. A checkpoint alias alone cannot prove equality of those originals.
- Decision: Extend the Lehigh source to admit an exact duplicate receipt only when both publisher rows match the verified decision and both originals still match the independently examined bytes. Maintain the raw listing map for separate same-day receipts.
- Duplication check: There is no second fetch client, PDF parser, writer, scheduler, or watermark.

Root-Cause Review:

- Symptom: The Lehigh intake reports an unresolved same-day original even though the court's two links publish the same 12-page decision.
- Root cause: The native source invariant treats distinct URLs and PDF bytes as potentially distinct orders. The publisher posted different PDF copies of one joined order under different listed dockets without preserving identical bytes.
- Evidence: On EX131 the matching docket and filing date, complete extracted text, and all 12 rendered pages matched across the exact publisher originals. The native store already held the verified canonical original and had no record for the alternate.
- Scope: The affected class is manually verified copies whose exact originals still match a root-owned receipt in the same listing window. Other URLs, distinct same-day orders, missing or changed originals and sealed-record holds follow the existing path.
- Fix strategy: Verify the original bytes and listing metadata before omitting the alternate from the native worklist. Keep both links in the discovery receipt and log the reconciliation count. Preserve the canonical entry's ordinary qualification and checkpoint checks.
- Regression test: The EX131 unit test verifies successful reconciliation, changed or unavailable originals, a missing canonical row, conflicting dockets, denied access, repeated receipt URLs, and unsafe receipt files.
- Blast radius: Lehigh only. Rollback restores the prior service drop-in and exact native overlay. The keyword-filtered coverage scope and source-provider watermarks are unchanged.

## Separately sealed appellate exhibits

Native-Code-First Review:

- Need: Qualify public signed rulings that direct the clerk to transmit particular confidential reports separately under seal.
- Search: Checked the Lehigh document binding, its restricted-caption and full-body checks, and the source-engine's existing publisher-original workflow.
- Native option: Keep the installed publication register, signed order and docket verification, and native checkpointed writer.
- Gap: The Lehigh policy matcher sees the word sealed without identifying the affected document.
- Decision: Recognize the precise numbered Rule 703 transmission item before the court signature. Continue checking the rest of the opinion and its caption.
- Duplication check: No extra intake path, source request, parser, or state is added.

Root-Cause Review:

- Symptom: The December 8 Lehigh sweep reported three valid public PDFs as invalid and left the source incomplete.
- Root cause: The existing matcher cannot distinguish an instruction sealing a separately transmitted report from a restriction on the publication itself.
- Evidence: The three originals matched the earlier hashes and each named a separate presentence report for the Superior Court. One original contained a further use of sealed outside the transmission item.
- Scope: Only the explicit Rule 703 transmission item for a presentence report, with or without the listed assessment, in the unsigned portion of the public order preceding the matching signature. Unrelated restrictions and restrictions elsewhere remain holds.
- Fix strategy: Exclude only that precise numbered item from the existing policy scan. Preserve the original bytes and all identity checks.
- Regression test: Verify both report layouts, and verify that the same-source tests still reject an order subject to sealing, an unrelated record, a restricted caption, a transmission item in the opinion narrative, and an independent restriction.
- Blast radius: Lehigh qualification only. The prior exact scraper package provides rollback.
