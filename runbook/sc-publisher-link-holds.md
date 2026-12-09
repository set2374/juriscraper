## South Carolina Supreme Court advance notices

Native-Code-First Review:

- Need: process published opinions when the same page includes announcements whose originals are pending.
- Search: checked the installed Supreme Court and inherited appellate adapters, the native published-original hold contract, and the corresponding publisher pages for November and December 2026.
- Native option: reuse the existing case row parser and the native controller's `publisher_original_hold_count` check.
- Gap: the PDF selector must tolerate linkless entries on the published Supreme Court feed long enough to parse released neighbors. The current positional lookup aborts before those opinions reach the native writer.
- Decision: increment the native hold count for each linkless published Supreme Court row. Preserve the existing downloadable-opinion parse and other feeds' failure behavior.
- Duplication check: no second discovery source, invented document locator, or ingestion path.

Root-Cause Review:

- Symptom: the official-source sweep failed on the first South Carolina Supreme Court row and could not reach any released neighbors.
- Root cause: the court began publishing advance notices on December 8, 2026. The monthly catalogue renders notices with the same docket, caption, and date markup as released opinions, with no download link.
- Evidence: the court's December 8 advance-notice announcement and captured December and November catalogues. The December catalogue contains two linkless rows, and the November comparison contains four released rows.
- Scope: linkless rows in the published Supreme Court catalogue stay pending. Unpublished and Court of Appeals rows still fail on absent links. Published decisions with a linked original use the same metadata and intake path.
- Fix strategy: exclude linkless rows from the opinion batch while reporting each through the native publisher hold. This preserves a failed coverage verdict until missing source files appear.
- Regression test: mixed and notices-only pages, an empty link, unaffected court/status variants, and replay of the archived publisher pages on EX131.
- Blast radius: source adapter and test only. No relabeling of filing dates, historical vectors, watermarks, or provider source policy. Roll back by restoring the prior adapter revision.
