# ImmigrationOS — verified development state

Last inspected: 2026-11-11. Base `main` commit: `b35181c76b5918dc069fa2bcb9c5ea09a34b177c` (PR #60 merged 2026-11-10). Work in this review branch is **not** considered merged.

## Existing, repository-backed capabilities
- FastAPI/PostgreSQL, OIDC dev auth, multi-tenant case/evidence architecture and FORCE RLS with documented case-scope gaps.
- Client/family and study-permit intake, reviewed document/fact provenance, case worklists and service engagements.
- IMM1294/IMM5709 *internal* manifest expanded to 24 fields; immutable preparation packets now require current manifest evidence coverage (PRs #56/#57).
- IMM5476 experimental PDF tooling and independently specified XFA readback checks (PRs #58/#59); scheduled observation diagnostics repaired in PR #60.
- One open experimental native Aspose PR #30 at inspection. No officially approved IRCC PDF autofill or submission workflow.

## Current review branch change
`fix/conditional-repeat-fail-closed-and-handoff`: fix repeatable conditional section logic in `app/form_manifest.py` and add regression cases in `tests/test_form_manifest.py`. An inactive section should not require an instance count; an unresolved parent must not be silently treated as zero; malformed counts fail even when hidden.

## Verification boundaries
- Code changes and tests committed for CI; full local test suite, Docker/Keycloak, real PostgreSQL RLS and Adobe/IRCC verification have **not** been run in this session.
- No approval of commercial PDF licensing, cloud deployment, official output, real-client usage or production security.
- Use the PR checks and their logs as verification evidence; do not infer test results merely from committed tests.

## Technical blockers
Official version-specific field coverage, vendor SaaS rights, Adobe save/reopen/validate and barcode/signature acceptance; complete table-level case RLS, threat assessment and production secrets/key management; realistic end-to-end RCIC practitioner workflow and competitor acceptance benchmarks.

## 2026-11-11 checkpoint: manifest resolver
PR #61 was squash-merged as `e463d9621afcc1a61cdf68bf88198607123a9531`, after unit, PostgreSQL-isolation and IMM5476 read-only probe checks passed. Branch `feature/versioned-manifest-evidence-resolver` adds a review-only, version-bound, case-evidence resolver with conditional parents, explicit repeat counts and deterministic internal keys. This branch is not yet merged; test results pending. Counts remain caller assertions rather than verified family cardinality. No official IRCC PDF support is approved.

## 2026-11-11: integrated case-preparation resolver gate (review branch)
PR #62 passed unit, PostgreSQL isolation and read-only probe checks and was squash-merged at `424d9f1bfaa9f0d9de09ac5bc4db8802427d97f7`. Branch `feature/preparation-manifest-resolver-gate` now makes existing study-permit form packet previews and captures run the versioned internal resolver in addition to the established 24-field coverage check. Captured snapshots preserve the mapping evidence fingerprint and resolved field count. Failure to resolve blocks new capture. This is review-only, not official PDF support. Tests and CI for this branch require verification.

## Verified 2026-11-11 integration result
PR #63 (`feature/preparation-manifest-resolver-gate`) passed unit tests, PostgreSQL-isolation and IMM5476 read-only probe CI checks on head `3c325435fc98d88b357172a107807640adcb5505` and was squash-merged into `main` as `44fbaab106b412e780e15d68f00ccc5c64632f63`. The 24-field internal study-permit preparation capture now checks the independently resolved versioned manifest and saves a provenance fingerprint plus internally resolved field count. Earlier statements calling this branch pending are superseded. Official IRCC PDF generation, filing and commercial licensing remain unapproved.

## 2026-11-28 review branch (not merged)
Based on main `eeee20296ac45a4d1351e48cabad1aeff762475d`, branch `feature/reviewed-repeat-cardinality-gate` proposes a reviewed document-backed repeat count and contradiction checks in the internal resolver, with synthetic regression cases. No active repeated section is added to registered study-permit manifests. CI, independent review and family/history collection integration remain outstanding at authoring; no real data or official PDF use is authorized.

## 2026-11-28: merged repeat-cardinality gate and chronology review branch
PR #64 was squash-merged as `cdecba4be0fe277e2713dd61ffa1a28ceeb819c0` after all six GitHub checks succeeded (unit tests, PostgreSQL isolation, read-only IMM5476 probe on push and PR). Branch `feature/reviewed-date-chronology-gate` adds internal cross-field chronological consistency for passport, national ID, study program and birth dates; it blocks packet capture on contradictions. Tests added; new CI not verified at authoring. No official PDF compatibility, eligibility decision or real-data approval. Authoritative family/history collection review still outstanding.

## 2026-11-28 collection review branch
PR #65 merged at `4edd681607804fd643fdde982ad0f35ec0d1e212` after six successful checks. Branch `feature/case-reviewed-collection-evidence` adds case-scoped family/employment collection review, document-bound pending family facts, version/digest checks and a preparation gate for active collections. New CI and review pending; indexed official/internal repeated field mapping and a dedicated UI remain outstanding. No real-client or official PDF approval.


## 2026-11-30 integration checkpoint (supersedes earlier branch-pending entries)
PR #66 merged at `75c2511b75c4a2870797155a49ce0aa4fa6e301e`: case-scoped family and employment review, source-linked correction, immutable packet currentness and fixed-fictional IMM5476 evidence bridge. PR #67 merged at `58539dfc385c5a9277a68e78975a0c8b1001a280`: representative choice evidence retained in checkpoints, isolated five-operation XDP fixture experiment. Its CI run 46459126041 reported 326 unit tests passed and PostgreSQL isolation passed. The government-source research probe recorded unavailable; a green overall run is not an authentic-template compatibility pass.

PR #68 (`feature/fictional-application-journey`) adds combined fictional outside/inside-Canada API journeys, encrypted client uploads, a simulated external scanner verdict through the real scan route, independently reviewed source facts, family/employment review, study and representative packets and stale-packet denial. It adds optional scan-cleared source attachment at questionnaire acceptance; acceptance remains pending, not verification. First combined run 46463640000 exposed a rejected-history manifest resolution problem; run 46463927857 on head `34e0e43d89eb62d29eef0437c179bce53a51db27` passed 329 tests and PostgreSQL isolation. Follow-up head `3513f11c80ac52a8fc90411a69fe33bd52826355` excludes rejected historical facts from active manifest evidence only after validating their case/tenant scope and adds regression tests. Final branch CI pending at authoring; PR #68 not merged yet.

No official PDF support, live scanner validation in the new journey, real client processing, commercial PDF licensing, browser end-to-end or production approval is claimed.
