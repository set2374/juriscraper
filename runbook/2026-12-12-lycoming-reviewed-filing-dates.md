# Lycoming filing dates on archived opinions

## Native-Code-First Review:
- Need: distinguish the journal label from a verified filing date when rechecking a stored opinion.
- Search: checked the native linked archive checkpoint, PublisherOriginalSite, the Carbon correction packet and the Lycoming register parser.
- Native option: read_catalogue_correction_packet already verifies ownership, type and permissions. The linked archive checkpoint checks stored original hashes, docket and access restrictions.
- Gap: Lycoming supplies only the journal date and has no way to pass reviewed filing evidence to the checkpoint.
- Decision: let this adapter supply the verified date, docket and digest only for an exact match to the reviewed register metadata. A missing stored original requires further review.
- Duplication check: reuse the existing packet reader, linked archive, PDF access checks, publication checks and index. No secondary importer or state tracker.

## Root-Cause Review:
- Symptom: six verified originals repeatedly fail the nightly date comparison.
- Root cause: the journal labels can precede or follow the court filing stamp. The checkpoint treats the label as the date for the stored document.
- Evidence: on December 12 the current window contained 97 candidates. The native checkpoint matched 86 after supervised intake. All six additional stored PDFs and reader texts matched independent intake receipts. A read-only replay with their verified filing dates matched all six.
- Scope: only already captured, digest-bound originals on unchanged public Lycoming listings with verified filing evidence. New opinions, restricted categories and edited listings cannot obtain a date from a similar case.
- Fix strategy: load a protected lycoming-filing-dates.json packet next to the isolated scraper. Require the URL, caption, judge, category, original journal date and posting date to match. Bind the stored docket, filing date and original PDF hash. Decline new intake for a reviewed URL.
- Regression test: check earlier and later dates, wrong stored docket and date, changed labels, excluded categories, unavailable originals and invalid packets. Compare native checkpoint results against a frozen publisher page and actual archived PDFs.
- Blast radius: isolated nightly adapter only. The packet stays on the host. Restoring the previous adapter path restores the old behavior without editing court records, watermarks or index settings.
