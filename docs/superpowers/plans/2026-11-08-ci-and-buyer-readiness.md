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

### Verified execution checkpoints

- Initial implementation committed as `6a49d18`, private upstream `its-nix/nixvert` established; hosted run `42518441951` passed the existing PostgreSQL suite, sandbox seam and encrypted restore.
- New receiver/workflow committed `0216353`; local suite 52 passed after regressions, Ruff/actionlint clean. Independent review found normalized archive aliases and a final-health rollback gap. Both were reproduced and fixed; canonical archive loading also excludes the OCI index ambiguity on this host's containerd image store.
- Dedicated password-locked `nixvert-deploy` account installed, outside Docker group; forced-command negative test rejects `id`. Environment secrets configured with the new restricted key, not the root key. Validation environment allows only main.
- GitHub branch protection was rejected with HTTP403 under the private repository's current plan. Ruling: retain private visibility and existing billing, use PR review plus the workflow's test dependency and main/environment checks; server-side required-check enforcement remains an external plan limitation.
- First updated hosted image smoke failed because the image defaulted media storage into root-owned `/app/state`. Ruling: set the existing worker-owned `/private-media` as the image default (`9508b62`); rerun the actual image smoke. Live Compose already supplied this path and was unaffected.
- Buyer research: one explicitly published corporate partnership mailbox (Bombas), one dedicated partnership form (Disruptive), and restricted/unsuitable media/privacy/support routes for other brands. No messages/forms or paid jobs submitted.
- Updated hosted PR run `42519233723` passed all checks and image build after the media-path correction. PR #1 merged to main commit `10a9fbe396cace06907010dbba7f275fdcc3fb69`; main run `42519415494` exercises deployment.
- Ruling: use official NYC office context as an explicitly labeled America/New_York scheduling inference for Bombas's corporate inbox, with recipient-locality recheck required before any send. This does not assert an individual's location or creative buying authority; cost if wrong is rescheduling a held draft. Existing contact/approval checks were preserved.
- Contact evidence was added through Discovery methods. Bombas became one discovered (not qualified) CRM prospect at 50/100. Disruptive's dedicated form and other addresses' scope restrictions were retained; no contact values were guessed. Drive review now includes source links and two unsent routing drafts. No email/form submission or paid media action occurred.
- Real main deployment was correctly blocked before worker replacement when legacy Docker-to-containerd import reserialized the config and changed its byte ID. Ruling: compare exact execution configuration, filesystem layer diff IDs, platform and pinned schema, retaining original artifact digest/config ID and loaded ID in the receipt. A regression rejects changed user/layers. Independent narrow review found no blocking regression. Current suite: 53 passing tests.
- First successful actual pipeline: run `42519415494` (main `10a9fbe`), including encrypted backup, worker replacement, exact runtime/layer/schema checks and unchanged ledger. Original validation image retained. Private preflight needed its own writable nonroot media tmpfs; its actual host health probe passed after correction.
- Deliberate startup-failure fixture `ffffffff…` exercised the receiver's rollback path on the validation stack. Original image/configuration and healthy worker were restored; temporary fixture image/archive removed. No customer effects were created. Algua remained HTTP200.
- The new encrypted database snapshot was restored into a separate fresh local database and matched 12 candidates, 1 discovered prospect, 0 orders/effects and the discovery hash. Temporary restore DB removed. This is DB-only release protection; existing DB/media off-host backup and recurring scheduling remain distinct.
- Final records: evidence/ci-cd-rollout.json and evidence/contact-readiness.json. Two internal routing drafts and source/scope notes are in the existing native Drive review. Buyer qualification, sender/domain and paid-media access remain explicit external/operational gaps.
