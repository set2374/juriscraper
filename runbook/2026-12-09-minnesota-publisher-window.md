# Minnesota opinion collection before the corpus lock

Native-Code-First Review:
- Need: Retain a complete Minnesota release when a provider update holds the corpus lock past the publisher's visit window.
- Search: Inspected the installed native package in juriscraper/opinions/united_states/state/minn.py and juriscraper/AbstractSite.py, the native writer in cl/scrapers/management/commands/cl_scrape_opinions.py, and scripts/run_native_opinion_sweep.sh.
- Native option: Keep the native parser and downloader for public capture. Keep the existing native opinion writer and its publication and search verification.
- Gap: The native writer expects a parsed site and a downloader. Its scheduled caller currently waits for the corpus lock before either operation, and the publisher window can close during that wait.
- Decision: Extend the native Minnesota adapter with a capture that stores the per-source roster and original bytes before the writer lock. Allow the Minnesota adapter to replay a verified capture for the same scheduled run without network access.
- Duplication check: The capture adds a file handoff. Site discovery, publisher pagination, original downloading, native indexing, and coverage reporting continue to use the existing paths.

Root-Cause Review:
- Symptom: A scheduled native sweep can miss Minnesota releases even when all three publisher adapters work.
- Root cause: The underlying scheduler serializes publisher requests behind the corpus writer lock. The provider delta held the shared writer lock through 13:12:53 UTC on December 8. Minnesota permits collection only before noon UTC. The main native sweep started at 08:00 UTC and waited for the writer.
- Evidence: EX131 `scheduled-runs/20261208T050002Z/scheduled-run-summary.json` and `native-opinion-sweeps/20261208T080000Z`. Six preceding provider runs finished before 09:22 UTC, which explains the intermittent failure.
- Scope: The affected class is the official Minnesota law-library Supreme Court and Court of Appeals feeds. Keep separate official order lists and access refusals outside this capture.
- Fix strategy: Use the native source adapters while the publisher window is open. Publish a manifest only after the complete source packet is present. Require identical roster membership and original digests before the native writer sees the packet. Keep all writes to the corpus behind the current lock.
- Regression test: EX131 fixture tests in tests/local/test_minnesota_archive_capture.py verify successful replay after the visit window, refusal to use stale or incomplete captures, and rejection of altered files and foreign source URLs.
- Blast radius: Three source adapters can read a scheduled packet. The provider checkpoints, watermarks, source list, normal manual use, and write serialization stay in place.
