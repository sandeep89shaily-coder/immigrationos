# IMM5476 five-operation historical XDP experiment

## Offline measurement (2026-11-30)

The previously supplied public blank 11-2025 PDF was recovered from the file library. Its SHA-256 matches the pinned source:
`aca5c476b93d1c496b1afbc2cfe843499e852e31dcf0c192153bd01f8d6c56c4`.

The XFA template explicitly enumerates the operation exports 1 through 5 and the paid CICC export 1. Section C and D data nodes contain familyName, givenName and organization; Section D also has protected declaration fields. No guessed field names were used.

Local execution of the five-operation module (Git blob `236f51096b581c273b4b00e6a4bbbf40eaac9240`) against that original, using isolated copies of the existing low-level helpers, passed all five operations:

| Operation | Text | Radios | XDP SHA-256 |
| --- | ---: | ---: | --- |
| Appoint | 21 | 2 | 458f387451ae44506841923edd974d1b7953478f9d692736d9383ea33c00d9b1 |
| Update contact | 21 | 2 | 7b49d6c9367b981cf930d785b0b4c647369481e809ea78db348ff9eb3a8c5595 |
| Cancel | 10 | 1 | 46f3bdd78619e453b52a06e28879e9b66e1855a0a7c98968ac00f8f0ab9e19be |
| Replace | 24 | 2 | 3874a6612a949f3532510629b5ccc539cff28c6eed9bec670f72bd798b60dd7f |
| Withdraw | 10 | 1 | 60e706686844432218dc1fa3c749ced704d27e593e08def1ffe55c8994671016 |

All active XDP values roundtripped. The original PDF was not edited. Structural comparison checked that unselected controls and protected declaration nodes were unchanged. The appoint result also matches the separately executed original fixed-fixture data-generation logic.

## Scope and reproducibility

The new operation generator is offline, accepts only the pinned original, and generates fixed fictional XDP data. It does not process real case evidence, modify a PDF, import into Adobe, sign or submit. Only the appoint case is currently mapped to reviewed case evidence. The other operations are technical experiments, not approved field-completeness mappings.

Direct Git cloning failed because the local environment could not resolve github.com. The local experiment exercised the exact new operation module but isolated low-level helper copies, not the full application checkout. Thus it does not establish a complete repository-based evidence-to-XDP test or current IRCC template freshness.

Run from a fully installed repository checkout:

    python -m scripts.verify_imm5476_evidence_bridge --local-blank /path/to/imm5476e.pdf

The script now runs the case-evidence appoint bridge followed by all five fixed-fixture operation experiments. The hosted research job records government-source unavailability explicitly. A successful overall CI status alone does not prove that the government template was downloaded.

## Checkpoint improvement

New review checkpoints retain representative selection evidence and whether the experimental observed subset is resolved. Historical checkpoints without that evidence remain unverified. Disputed selection facts block new checkpoint capture; missing choices are allowed only in partial internal checkpoints.

## Release blockers

Adobe import, save/reopen, actual radio rendering/persistence, form behavior, signature/usage-rights checks, all representative classes and required optional conditions, commercial licensing, professional review, full concurrency and security testing remain outstanding. No official form or PDF export enabled.
