# CI/CD and buyer readiness

Scope authorized by the founder: activate CI and a tested deployment pipeline; verify buyer contacts and update the existing Drive review. Existing Nixvert operating specification and private validation boundaries remain authoritative. No outreach, paid rendering, customer collection or unrelated workload change.

## Decisions

- Use the existing its-nix organization and a private nixvert repository; preserve all existing project work in an initial reviewed snapshot. The repository has no commits; use a feature branch in place until a baseline exists rather than moving the existing staged implementation into another checkout.
- GitHub-hosted CI runs the PostgreSQL acceptance suite, lint, workflow validation, sandbox seam and encrypted restore. Build one linux/amd64 image from the passing commit and retain its artifact.
- Deployment updates only the existing private validation worker. A separate password-locked SSH account has one forced sudo command, with forwarding and interactive use disabled. GitHub does not receive the root SSH key, application secrets or a general shell.
- The receiver verifies commit/tag/OS/architecture and bounded archive contents, encrypts a PostgreSQL backup, retains the previous image, checks preflight and post-restart health and ledger counts, and rolls back the image on failure. Schema version 2 is the compatibility boundary; future migrations require explicit operator work.
- Existing Compose configuration, secrets, resource/egress limits, PostgreSQL, volumes, Algua and stopped workloads remain outside automatic deployment scope.
- Public business contact evidence and channel suitability are separate from permission to send. Preserve unresolved timezone/role/source gaps. Prepare drafts only after contact fit is established; no invented emails or promotion to hide missing evidence.

## Tasks and acceptance

1. Baseline: secret exclusion audit, current 40-test suite and Ruff; private upstream established. Preserve ignored private/state data locally.
2. Receiver: tests reject foreign tags, traversal/link members, wrong commit/architecture, and oversized archives. Exercise failure rollback and idempotence. Add one bounded worker-only receiver and release instructions.
3. CI/CD: pin actions, add artifact build/image smoke, deploy only a passing trusted main commit (or an explicitly dispatched passing ref), configure scoped credentials, and observe actual GitHub runs.
4. Real deployment: verify the new commit image, schema and health on VPS; compare discovery/CRM/effect counts, exercise rollback, verify no other workload changes. Record run/release links and encrypted backup location.
5. Contact readiness: verify official source evidence; retain privacy/support contacts as unsuitable where applicable, update the ledger through existing methods, and update the native Drive review with contacts, blockers and suitable draft/channel choices.
6. Final review: bounded independent review of release changes; fix important findings, run required checks and report exact remaining gaps.

## Progress

- Preflight: deployment code consumes the existing fixed Compose stack and schema v2; it must not recreate a database or install an agent harness. Contact research updates data only and runs independently.
