# Delaware Superior Court scanned opinions

Native-Code-First Review:
- Need: Qualify official scanned Superior Court originals before the native corpus writer stores them.
- Search: Reviewed `delsuperct.Site.qualify_publisher_original`, `cl/scrapers/tasks.py` and the deployed `doctor/views.py` document extraction endpoint.
- Native option: Reuse the same native Doctor endpoint and `ocr_available` query switch already used by the opinion worker.
- Gap: The Delaware adapter's pre-write check calls only the text-layer extraction, which produces blank pages for official scans. The native worker already supports scans after intake.
- Decision: When the first extraction returns blank text, call the same endpoint with its OCR option and apply the existing court, docket, issuance date and restriction rules.
- Duplication check: The adapter still qualifies the same official PDF and uses the existing writer and worker. It adds no recognition engine, text store or secondary intake path.

Root-Cause Review:
- Symptom: The Publisher's PDFs for two Superior Court civil decisions contain scanned pages. A text-only qualification reported empty extraction, and the public decisions were absent from the local docket/date readback.
- Root cause: An archive identity invariant requires readable cover metadata before storing an original, but the Delaware adapter asks the native extractor for only its existing PDF text layer, so otherwise verifiable scanned originals never reach the existing OCR-enabled worker.
- Evidence: The official originals returned PDF bytes with 18 and 37 pages and blank text layers. The OCR endpoint can extract the court header, docket and filing label for comparison with the official register.
- Scope: Blank PDF text responses on the existing public Superior Court route. A nonempty mismatched document, a held original or a failed OCR identity retains its existing disposition.
- Fix strategy: Reuse Doctor's crop-independent text OCR only when the initial extraction is blank. Verify the response identifies the OCR result and run the same exact identity and restriction checks before writer admission.
- Regression test: Verify the native OCR endpoint contract through a mocked Doctor client, including blank pages, nonblank originals, OCR failure, wrong dates and restricted cover text. Verify exact published scans with the installed Doctor endpoint on EX131.
- Blast radius: One same-service retry for scanned originals only. Normal document qualification, queued text extraction, protected vectors, visibility policy and delta state use their existing paths. Restore the previous adapter pin to roll back qualification.
