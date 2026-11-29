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


## Review finding: supersession gate before UI

The current generic fact review endpoint accepts decisions only on pending facts.
A previously verified collection declaration or record-field fact remains active
after edits; adding a conflicting new reviewed fact correctly blocks resolution,
but does not provide an authorized path back to a usable packet. Do not bypass
this by deleting facts, ignoring old evidence automatically, or marking the latest
record as verified.

Before enabling the consultant completeness interface, design an explicit
case-scoped professional supersession action with append-only provenance linking
old and replacement facts, an expected version/digest, same-case and same-field
checks, scan-clearance checks, transaction/concurrency tests, and stale-packet
invalidation. Retain old decisions for audit, and independently validate the
effective-evidence selector against all consumers (including open issues).
New fictional regression tests cover employment ordering, deletion, changed
versions, competing declarations, explicit empty collections and cross-case
proofs. Indexed manifest mapping and real-client approval remain blocked.


## Scoped supersession prototype

POST /cases/{case_id}/facts/{fact_id}/supersede-collection permits a
professional-role staff member to retire a verified family/employment
collection fact in favor of a distinct, separately verified same-case and
same-field fact with a scan-cleared supporting document. The request must
supply the exact live fact ID set and a bounded reason code. The transaction
locks the case, live field rows and replacement scan row, changes the old
fact's effective status to rejected (existing schema compatibility), retains
its original value, source and reviewer metadata, and appends an audit event
linking the replacement. No existing evidence or audit history is deleted.
Open issues remain open; no new fact is automatically verified.

This does not yet support retirement without a replacement (deleted record),
all other fact types, or historical-packet currentness indicators. Row locks
and expected IDs are not proof of complete concurrency safety across all
writers. PostgreSQL restricted-role concurrency, audit retention and
cross-consumer behavior still require independent validation. The endpoint is
not a production-ready professional correction workflow; no UI or official
form support is added.

## Follow-up safeguards

Fact insertion, ordinary review and collection correction now share a case-row lock. Historical preparation packets expose whether their stored snapshot matches the current internal snapshot without rewriting captured history. The absent-collection-field retirement endpoint supports audited retirement of previously verified facts when the associated master record or optional field is absent, requires the expected collection digest and exact live fact IDs, and leaves open issues and completeness review unresolved until separately addressed. Regression tests are included. This does not prove full concurrency safety across profile, proposal, scan and package writers; restricted-role concurrent transaction tests and independent security review remain outstanding. No real client data or official PDF output is authorized.

## Consultant workspace integration

The application worklist displays collection blockers and saved packet currentness. Authorized reviewer roles can record document-linked pending completeness declarations after refreshing the collection digest. The evidence screen exposes explicit replacement and absent-field retirement actions, requiring confirmation and passing the observed live fact IDs to the server. These are development UI controls, not proof of professional review or production readiness. Browser end-to-end testing, restricted-role concurrency testing and independent security review remain necessary.
