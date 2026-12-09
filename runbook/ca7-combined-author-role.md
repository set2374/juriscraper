# Seventh Circuit combined author roles

Native-Code-First Review:

- Need: process the court's complete all-decisions feed when a judge both concurs and dissents.
- Search: checked the scheduled native execution trace, current RSS, installed dated adapter, the shared publication URL parser, and the earlier verified combined PDF receipts.
- Native option: extend the existing publisher URL role allowlist. The existing decision-type filter and original-byte duplicate checks continue to govern admission.
- Gap: the court uses a fourth author-role token, while the parser accepts only majority, concurrence and dissent.
- Decision: admit the observed combined role without changing the document type, court, docket, filing date, host, or digest checks.
- Duplication check: no parallel parser or new ingestion path.

Root-Cause Review:

- Symptom: the nonprecedential sweep rejects the entire current feed on one signed-opinion link.
- Root cause: for a judge who concurred and dissented, the publisher emitted the role code `condis` in a valid `fnOp` URL. The URL was validated before the nonprecedential filter ran.
- Evidence: the official December 9 RSS has 67 rows, including the two author entries for the same signed opinion. Forty distinct nonprecedential links occur in the same feed. The old parser rejects the combined role.
- Scope: the shared parser recognizes the explicit publisher role for both RSS and dated catalogue links. Unknown roles, unknown decision types, invalid identities, and untrusted locations continue to fail.
- Fix strategy: extend the explicit publisher role alternatives by one token. Keep final opinions out of the nonprecedential queue.
- Regression test: mixed feed with a final opinion whose judge concurs and dissents, a subsequent nonprecedential item, and an unrecognized author role. Rehearse the captured official feed and run the fork's offline suite on EX131.
- Blast radius: the native Seventh Circuit module and its regression fixture only. Rollback restores the previous pinned module. Provider checkpoints, document visibility policy, and vectors are outside the change.
