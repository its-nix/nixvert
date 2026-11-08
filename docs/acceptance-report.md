# Acceptance report — 2026-11-05

**Result: sandbox engineering tracer verified; operational launch NOT complete.** The specification's done definition still requires an authorized real media smoke and verified operational gates. The initial checkpoint could not locate NixKit; its source has since been found and the remaining integration work is mapped in the follow-up section. No production deployment, real commercial email, account onboarding, payment collection or paid media request was performed.

Source: [founder-provided operating specification](https://drive.google.com/file/d/1Bd978gyP1P_ynGcHDtKFIMhrUZH3yW-n/view), preserved as [version 1.0](operating-spec-v1.0.md).

## Verified locally

28 tests pass against real PostgreSQL 17.11, with provider doubles. Native testing used Python 3.14; the Docker worker uses a pinned Python 3.13 image. Lint, image build, container DB health, full sandbox receipts both natively and inside the read-only Docker image, encrypted restore and a full seam after PostgreSQL restart were verified. Hosted GitHub Actions is configured but has not run; no remote repository was created or pushed.

| Required check | Result | Evidence |
|---|---|---|
| 1. Invalid CRM transitions, duplicate/evidence-free prospects | Pass | Normalized contacts/business domains, typed evidence, state guards, unique indexes; acceptance tests |
| 2. Exact payload/version/effect approval and expiry | Pass | Wrong identity/digest, edits, missing/expired approvals block submission |
| 3. Send crash/restart/idempotency | Pass | Durable fake provider effect followed by simulated process death; lease quarantine, repeated reconciliation yields one receipt/event |
| 4. Global opt-out/follow-ups | Pass | Normalized permanent suppression; pending cancellation; reply cancellation; 20/day including in-flight attempts; 3/7 business-day cadence and two-attempt bound |
| 5. Forged/replayed payment | Pass in sandbox | HMAC validation, fixed $499 USD, accepted terms/gates, conflicting replay rejection, concurrent duplicate yields one order; no actual vendor webhook configured |
| 6. $250 cap/reservation/reconciliation | Pass | Concurrent reservations, confirm/release/re-reserve, cumulative revision spend, uncertain holds and one reconciliation |
| 7. QA/recovery/rights/truthful learning | Pass in sandbox | Two video slots, licensed input hashes, required rubric reasons/format, bounded QA failures, included revision limits/window, actual result evidence requirement, missing private media blocks delivery |
| 8. PostgreSQL/media restore + restart | Pass locally | age-encrypted archive, manifest and media hash equality, suppression/budget/event equality, nonempty restore refusal, new worker full seam after restore, separate full seam after DB restart |
| 9. Checkout commercial gates | Blocked for live; fail-closed verified | Legal seller, business-model/provider, invoice and terms evidence required; live adapters disabled even if someone sets a readiness record |
| 10. Authenticated sender + CAN-SPAM | Blocked for live | Typed sender/address/disclosure/opt-out plus simulated gates tested; actual SPF/DKIM/DMARC, mailbox, postal address, lawful/provider review and exact real batch approval absent |
| 11. Higgsfield rights/price/quotas/export | Blocked | No authorized account/quote/credentials/real provider smoke. Three local previews are 1080×1920, 12s MP4s, generated from original typography/shapes; they do not satisfy this gate |

[Tests](../tests/test_acceptance.py), [test output](../evidence/pytest.txt), [lint](../evidence/lint.txt), [sandbox receipts](../evidence/sandbox-smoke.json), [restore proof](../evidence/restore-drill.json), [restart proof](../evidence/restart-smoke.json), [demo metadata](../evidence/internal-demo-media.json), [Docker readiness](../evidence/docker-readiness.json), [Docker full seam](../evidence/docker-sandbox-smoke.json).

The sandbox's rendering bytes and QA metadata are intentionally simulated control-flow fixtures, not real MP4 QA evidence. The local MP4 storyboard previews are separate internal artifacts. All confirmed budget amounts in the sandbox are simulated; actual paid media/API spend for this implementation is $0.

## Engineering handoff

Implemented typed domain records, PostgreSQL schema and append-only event ledger, transactional outbox, authenticated exact approvals, kill switches, source-backed intake/scoring, audit/draft/follow-up path, sandbox payment verification, brief/concept/scope gates, bounded generation reservations, QA/delivery/revision/refund review, acceptance/feedback/economics, returning-buyer sales cycles, research-pattern storage, watchdog, durable daily reporting, private content-addressed media and encrypted backup/restore tooling. Provider Protocols and sandbox doubles are usable seams; actual account-specific live adapters must be selected, implemented and smoke-tested before activation. The live execution guard is intentionally disabled until that work is verified.

OpenCode generated the initial scaffold and performed a bounded correctness review. The larger coding request was stopped after progress stalled. The worker was then completed directly. Review findings were checked: contact normalization is now reapplied even to model instances; payment/operation uniqueness is enforced by PostgreSQL plus serialized mutations; released unsubmitted jobs can be reserved again without losing the slot. Regression cases cover these paths. This is not a claim of NixKit workflow compliance.

The dedicated Hermes runtime has not been deployed or native-plugin validated. The repository supplies a proposal-only graph and local admission policy rejecting callback/argv execution, profile switching and unbounded nodes. The optional Compose profile has an intentionally unconfigured runtime image; it cannot masquerade as a running Hermes deployment.

## Launch milestones still pending

- Provision and verify the isolated VPS/Hermes runtime, dedicated credentials, backup target and independent health alerting.
- Supply NixKit's workflow path/link and reconcile this repository with its actual development/release procedure.
- Run lawful source research and populate the real prospect ledger: first 20, then up to 60 qualified prospects. Current fixtures are synthetic, and the operator kit is a ledger schema, not a completed real prospect list.
- Produce the 20 personalized exact outreach drafts from those verified prospects; the supplied draft is a reusable template, not an approved batch.
- Authenticate the real sending domain/mailbox and obtain exact unexpired founder approvals before any outreach.
- Verify legal seller/invoicing and founder-approved final terms; obtain affirmative provider approval for the actual customized service, then implement/test the selected live/manual-verified adapter.
- Verify Higgsfield/alternate account rights, authorized assets, bounded pricing and quotas; implement/test the account's real adapter and complete the authorized 9:16, 10–15s costed smoke.
- Obtain founder review for real customer concepts, first delivery and any refund, plus a separate hosting/domain/mailbox spending decision. No customer deadline or performance promise should be activated from sandbox output.

See [the milestone and credential ledger](launch-plan.md), [operator kit](operator-artifacts.md), [provider guide](provider-verification.md) and [deploy/rollback/restore procedure](deploy-and-rollback.md).

## Follow-up: NixKit located

On the follow-up request, the NixKit source was identified at `its-nix/kit`. The approved workflow and pinned planning/verification skills were read; [the remaining real-advertiser integration plan](superpowers/plans/2026-11-05-real-advertiser-integration.md) records exact source revisions. The earlier missing-source status above describes the first checkpoint. This discovery does not make the unperformed account-backed tests or dedicated deployment complete.

## 7 November follow-up: private discovery validation

The suite now contains 40 passing tests against real PostgreSQL, including nine discovery and three private-release preparation tests. A sandbox worker/database stack has been deployed privately on the existing Hostinger VPS. CPU/memory limits, no published ports, internal-network egress denial, nonroot/read-only worker, nonsuperuser DB role and a full simulated fulfillment seam were exercised on that host. This does not satisfy live media, outreach, payment, dedicated Hermes or commercial acceptance.

The discovery inbox contains 12 real public-source candidates, four per cohort. Only cohort fit is reviewed: zero have completed active-ad/contact verification, zero are promoted and zero marketing effects were created. An encrypted database/media backup is held off-host; restore evidence is recorded separately. See [launch evidence](../evidence/discovery-launch.json), [restore evidence](../evidence/shared-host-restore.json) and the [operator workflow](operator-artifacts.md).
