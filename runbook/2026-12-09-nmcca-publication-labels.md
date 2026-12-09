# Navy appellate publication labels

## Native-Code-First Review:

- Need: Preserve the publication designation supplied by the issuing court.
- Search: Reviewed `juriscraper/opinions/united_states/federal_special/nmcca.py`, the installed scraper, and the court's public decisions feed and publication descriptions.
- Native option: Reuse the existing public feed, docket identifiers, publication field, and original PDF download path.
- Gap: The former parser recognized only the literal value “Unpublished,” while the current feed uses “Unpublished Opinion” and “Summary Disposition.”
- Decision: Extend the existing parser to recognize explicit source labels and preserve uncertainty on non-designation labels.
- Duplication check: The same parser and native writer collect the same decision URLs and dates.

## Root-Cause Review:

- Symptom: The Library displayed unpublished Navy appellate decisions as Published.
- Root cause: The publication-status invariant in `juriscraper/opinions/united_states/federal_special/nmcca.py` conflated every unrecognized label with a published opinion. It also used JSON object order to select the label.
- Evidence: The court's 25-row current feed includes 17 entries marked Unpublished Opinion, seven summary dispositions, and one per curiam entry. The preceding parser assigned every row Published.
- Scope: The affected class is the public Navy appellate feed. A per curiam label alone is a counterexample to publication status. Existing publication designations on other courts are outside the change.
- Fix strategy: Select source fields by key and accept Published only for an explicit publication label. Unknown labels take the native Unknown status.
- Regression test: The EX131 `owned-rehearsal/check.py` fixture uses the captured 25-row feed and synthetic label and key-order cases.
- Blast radius: The nightly importer applies the corrected designation to newly harvested Navy decisions. Prior indexed metadata requires separate verification against the court's roster.
