# Case-level reviewed collection gate (internal only)

Family and employment records are still master profile claims. This change adds a
case-scoped preview with a deterministic collection digest covering firm, case,
client, kind, exact stable record IDs, versions and values. A consultant can
attach document-backed pending family field facts (employment field linking
already exists), and use the existing case facts workflow to record a pending
`repeat_collection.family` or `repeat_collection.employment` fact whose value
is the collection digest from the preview. The source document must support a
professional review of completeness, and each populated record field requires
its own reviewed, scan-cleared case evidence. Review remains a separate action.
This is an internal technical convention and not proof of actual real-world
completeness or licensed professional status.

Unreviewed portal proposals, stale declaration digests, mismatched values, extra
unmatched evidence and missing/uncleared documents block the collection. When
a family or employment collection has activity, internal packet preparation
also blocks until the review passes and includes the reviewed metadata in the
immutable packet. Empty, undeclared collections remain unverified; the existing
partial study-permit subset does not imply they are complete. No indexed
manifest field translation, official IRCC PDF output, UI review workflow,
production authorization or real data is enabled. Generic reviewed facts must
still receive professional oversight. Independent security, concurrency and
professional acceptance reviews remain required.
