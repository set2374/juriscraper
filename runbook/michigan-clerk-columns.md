# Michigan filing columns and signed orders

Native-Code-First Review:
- Need: Bind split filing dates to the court and docket on the original, and distinguish contradictory stamps from absent ones.
- Search: Reviewed the native Michigan catalogue, stamped_caption, printed_dockets, has_publisher_date, filing_date, identify_original and the native linked document extractor. Checked both Michigan test modules and the December 12 production replay.
- Native option: Retain the current docket normalization, venue checks, decision heading, extraction, date window, publication and archive checkpoint logic.
- Gap: A well-formed heading can proceed without checking an inconsistent stamp. The split filing pattern expects the date column to end the line. A signed timestamp can appear above the printed judge with no separate readable date label.
- Decision: Check any legible leading clerk docket against the verified claim set. Use the matching first-page stamp for a narrowly bounded second column. Check an intact dated signature against the concluding judicial name and title.
- Duplication check: No parallel source, extraction routine, date normalizer, checkpoint, job or policy mechanism.

Root-Cause Review:
- Symptom: The Michigan importer held valid signed Macomb orders for date review and did not independently enforce agreement with a conflicting clerk docket.
- Root cause: A damaged-caption exception tests the stamp as a positive hint only. Ordinary captions can use independent dates. Adjacent right-hand text prevents the existing split stamp from matching, and signature images produce mixed text.
- Evidence: In the February 18 pair the clerk stamp reads 2021-001608-CB on both originals but one caption reads 21-2786-CB. The August and November White PDFs share text and disagree with the filename suffix. IDRIVE has March 16 beside the party fragment. Bellagio has the May 3 timestamp with a printed judge line.
- Scope: Check the leading official docket on the first page, allowing a member of a verified consolidation. Keep earlier orders cited in the body, unrelated names, damaged signatures, drafts, missing dates and other courts outside the new evidence paths.
- Fix strategy: Treat contradiction as a hold before date qualification. Require the docket and county for new column evidence. Keep formal disposition, signer identity and judge title together for final timestamp evidence. Preserve all existing source dates when already verified.
- Regression test: Compare both Michigan suites and the full offline suite on EX131. Replay 1,869 linked Michigan decisions plus held and manually reviewed originals. Check court, date, docket, provenance, unchanged selection and rejection of the five December 12 Macomb exceptions.
- Blast radius: One Michigan identity module in the isolated scraper. Roll back its service path to the preceding Arkansas release if needed. No change to existing documents, availability, publisher policy or stored watermarks.
