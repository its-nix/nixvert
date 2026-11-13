# Real Advertiser Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce and deliver two real authorized sample-advertiser videos, exercise a revision and real email round trip, and reconcile real spend while keeping payment explicitly simulated until commercial readiness.

**Architecture:** Extend the existing worker and provider Protocols with a restricted internal-test purpose, account-specific Higgsfield and dedicated-mailbox adapters. Preserve PostgreSQL authority, exact approvals, rights, budget reservations, outbox reconciliation and distinct real/simulated accounting. The sample-advertiser packet is an input collection template, not authority to execute.

**Tech Stack:** Existing Python/Pydantic/psycopg/PostgreSQL worker; official account-supported Higgsfield API; selected dedicated hosted-mail API or SMTP/IMAP (Workspace optional; Zoho is the lean candidate); FFmpeg/FFprobe; Docker; age backup tools.

**Spec:** `docs/operating-spec-v1.0.md` (already approved), user request on 2026-11-05, `docs/sample-advertiser-e2e.md`. The internal-test purpose below is the concrete integration design to review once advertiser/account/quote facts are supplied; it is not implemented or enabled by this plan.

**2026-11-07 sequencing correction:** founder prioritizes advertiser discovery before real creative integration. The Nix umbrella domain is not owned yet and is not a dependency for discovery. Build/use the candidate inbox, verify current ad and legitimate-contact evidence, then select the sample advertiser from that research. Do not turn a missing domain into a research blocker or represent the supervised seed pipeline as an unattended Growth runtime.

### Discovery preparation slice

- [x] Separate unverified seeds from CRM prospects; deduplicate normalized businesses and retain dated source history.
- [x] Store explicit reviewer evidence, compute the existing score, reject stale/search-only ad evidence and recheck suppression at atomic promotion.
- [x] Supply CLI intake/review/archive/queue/report commands and an initial 12-business public-source review queue.
- [x] Exercise missing-evidence, concurrency, replay, suppression and untrusted report-content checks against real PostgreSQL.
- [ ] Verify the first 20 current advertisers and appropriate contacts, without padding the list; broaden toward 60 across cohorts.
- [ ] Enable a separately scoped Hermes Growth runtime and permissible recurring source access; currently research is supervised.

The private shared-host validation deployment is distinct from commercial launch. Its network has no public ports or external route, worker effects remain sandbox-only, and the new application DB role is not an administrator. It does not deploy the requested future Hermes-first company OS or implement the account-backed tasks below.

## Global Constraints

- Price: **USD $499**, **100% upfront** for a real customer only after commercial readiness.
- **two original vertical 9:16 video advertisements**, each **10–15 seconds**; **three proposed concepts**; **one in-scope revision round per finished video**.
- **$250 hard ceiling for first-week paid media/API tests**; quote/reserve maximum cost before any authorized paid request.
- Current sandbox test receipts do not prove real media, delivery, payment or revenue. Internal test authorization must never forge a paid-customer state.
- No competitor/customer asset reuse without permission; no invented performance; initial real email test is limited to controlled inboxes.
- No account creation, live customer collection, production deployment or ad publishing follows automatically from this plan.

## Review Focus

1. A real provider is accidentally marked simulated: reject the mismatch; real fees must enter the real-spend ledger.
2. Provider accepts a request but its response is lost: quarantine, preserve the reservation, reconcile original ID or escalate; no blind repeat.
3. A correct database is paired with missing media: block approval/delivery until matching media is restored.
4. Internal-test permission is reused for another recipient, asset, quote or advertiser: exact binding must fail.
5. Product/text/export errors pass metadata QA: human creative QA must fail visibly and bound recovery.

---

### Task 1: Restricted internal-test authority and accounting

**Files:** Modify `src/nixvert/models.py`, `src/nixvert/schema.sql`, `src/nixvert/worker.py`, `src/nixvert/cli.py`; create `tests/test_internal_test_authority.py`.

**Interfaces:** Consume existing `Worker.approve`, `Worker.reserve_generation`, `Worker.budget`, `Worker.daily_status`, and typed records. Produce `Worker.authorize_internal_test(payload: dict, approval_id: str) -> str`, with advertiser, licensed asset hashes, exact recipient allowlist, provider/model/request, quote reference, maximum real cost, owner and expiry. Keep purpose `internal_test` separate from a commercial order/payment.

- [x] Write failing cases: `test_internal_test_requires_exact_authorization`, `test_test_grant_cannot_activate_paid_customer`, `test_live_cost_stays_real_with_sandbox_payment`, `test_changed_recipient_asset_or_quote_invalidates_grant`. Assert $0 collected live revenue and the exact real cost/reservation arithmetic.
- [x] Run `uv run --extra dev pytest tests/test_internal_test_authority.py`; verify the intended failures.
- [x] Implement the named method, purpose/schema migration and narrowly scoped dispatch validation. Do not globally relax `_sandbox_only` or accept a real provider marked sandbox. Assert commercial live collection is still blocked.
- [x] Re-run the new tests and the shared suite against disposable real PostgreSQL; inspect scope/migration behavior, then commit the reviewed change.

### Task 2: Account-supported Higgsfield rendering and reconciliation

**Files:** Create `src/nixvert/higgsfield.py`, `tests/test_higgsfield.py`; modify existing worker/adapter wiring and environment documentation.

**Interfaces:** Implement existing `MediaGenerator.execute(kind: str, payload: dict, operation_key: str) -> dict` and `lookup(operation_key: str) -> dict | None` with `sandbox=False`. Consume Task 1 authority and the account's verified endpoint/model/quote. Return only actual provider IDs, downloaded private assets and verified cost evidence; an unknown result must remain unknown.

- [ ] Confirm official account endpoints, API rights, export duration/aspect support, quotas, bounded price and idempotency/lookup capabilities from the supplied account. Persist non-secret evidence. Do not invent those values.
- [ ] Add failing mocked-provider cases: lost submission response, success after polling/restart, unknown/missing cost, request mismatch, over-quote cost and unsafe/unusable output. Assert one attempted provider submission and retained reservations on uncertainty.
- [ ] Implement submission/polling/download/receipt mapping and actual cost reconciliation. Persist provider IDs as soon as known. If original-request lookup is unavailable, leave the outcome quarantined for manual provider verification.
- [ ] Run `uv run --extra dev pytest tests/test_higgsfield.py tests/test_internal_test_authority.py`; review, then commit.
- [ ] After the concrete request/quote/assets are approved, run one bounded real smoke and inspect the actual MP4 and charge before the two-ad run.

### Task 3: Dedicated mailbox and controlled reply/opt-out round trip

**13 November progress:** a bounded, unwired Hostinger controlled-mail provider
implements exact-message comparison, selected-mailbox preflight, a durable
one-shot claim, Sent-copy reconciliation and thread-bound reply/opt-out intake.
Independent review corrections are covered; 114 local PostgreSQL tests and Ruff
pass. See [account findings and remaining boundaries](../../hostinger-controlled-mail.md).
The caller-supplied hash is not founder approval authority. Worker/CLI activation,
the live token, exact approved operator entry point, bounce ingestion and actual
delivery/header verification remain pending. Lior confirmed the controlled inbox;
computer use cannot currently access a Brave window. Task 3 stays incomplete.

**Files:** Create `src/nixvert/business_email.py`, `tests/test_business_email.py`; modify worker/CLI/config wiring.

**Interfaces:** Implement existing `EmailSender.execute(kind: str, payload: dict, operation_key: str) -> dict` and `lookup(operation_key: str) -> dict | None`. Feed actual replies into `record_reply` and opt-outs/bounces into `suppress_contact`; consume Task 1 recipient restriction and existing exact batch approval.

- [ ] Verify the dedicated mailbox, sender/domain, provider policy and scoped account authorization. Keep credentials outside agent prompts, Git and reports.
- [ ] Add failing tests: off-allowlist recipient, changed approved content/footer, send timeout, Sent-folder reconciliation, reply cancellation and globally suppressed follow-up. Assert the actual outgoing message represents exactly the approved fields.
- [ ] Implement the adapter and inbound processing. Retain a stable message identity and provider receipt; an ambiguous send cannot simply be retried.
- [ ] Run `uv run --extra dev pytest tests/test_business_email.py`; review, then commit.
- [ ] Approve the concrete controlled-inbox message; run receive/reply/opt-out and retain authentication headers/provider IDs.

### Task 4: Real advertiser fulfillment and evidence bundle

**Files:** Create `ops/sample_advertiser_e2e.py`, `tests/test_sample_advertiser_e2e.py`; use `docs/sample-advertiser-e2e.md` and ignored `private/`/`state/` for actual advertiser data, assets and receipts.

**Interfaces:** Consume Tasks 1–3 plus existing typed briefs/concepts, private store, QA, revision, delivery and reporting. Produce one report marking every service/check `passed`, `failed`, `blocked` or `not exercised`; retain two actual MP4s, hashes, metadata, human QA, receipts, revisions and reconciled real spend.

- [ ] Add failing mixed-provider test asserting no live customer charge/revenue, two original 9:16 outputs of 10–15s, one revision, true costs and no duplicate effects across restart.
- [ ] Implement the runner with an explicit input packet and founder authorization, keeping missing advertiser rights, credentials, quote or actual QA as blockers. Do not fabricate an active-ad observation if the sample is not advertising.
- [ ] Run the mocked real-PostgreSQL test, then the approved account-backed run with the selected advertiser.
- [ ] Verify video usability from the controlled buyer side and complete a matching DB/media restore; run the shared acceptance suite and publish only non-secret evidence locally. Commit the reviewed implementation.

### Deferred commercial task: Selected payment provider

Provider choice depends on verified seller/service eligibility and invoicing/terms. Once selected, implement the existing `PaymentProvider.verify(raw: bytes, signature: str) -> PaymentEvidence` against that provider's actual sandbox scheme, with raw-body signature, intended order/amount/currency/status and replay checks. Do not treat the existing sandbox HMAC as vendor verification. Until this task is exercised, report the commercial payment path as simulated/blocked, even if the creative test succeeds.

## Verification and workflow provenance

- NixKit catalog inspected at `its-nix/kit` commit `52bb3df9299b4135d1572507523ac6136ad82025`.
- Applied workflow source: `skills/nix-idea-to-mvp/SKILL.md` at its catalog-approved snapshot `da5f36fc4c470fa28ffdcab1a6c6aaa3750bded3`.
- `writing-plans` and `verification-before-completion` read from the NixKit-pinned `obra/superpowers` commit `bb92a77741419a4ab5f06e711a283343f1ada0c3`.
- The prior sandbox implementation preceded discovery of this workflow. This plan aligns the remaining integration work; it does not retroactively claim that every earlier workflow step was followed.
- Current guide/template work uses the workflow's explicit small/reversible-task fast path. New live integration code awaits the actual advertiser/account/quote facts and concrete test design review. Execution can remain native for these tightly coupled interfaces; no delegation is assumed by this plan.

## 2026-11-06 cost-selection follow-up

The founder is evaluating one Nix umbrella domain and a shared venture launch host. The $39.60/month Workspace/DigitalOcean combination is a reference, not a minimum. Current priced candidates are recorded in `config/validation-ops-budget.json`; the shared topology is proposed, not deployed or approved as a replacement for the original dedicated-server boundary.

Task 3 must target the selected mail provider. If Zoho is chosen, verify its actual API or SMTP/IMAP capabilities and account policy; do not implement Gmail API assumptions against a Zoho mailbox. Free/web-only mail and aliases must not be treated as independent programmatic inboxes or security boundaries. Existing sending, reply, opt-out, approval and receipt acceptance criteria stay unchanged.

## 2026-11-09 internal authority implementation

Task 1 implemented on `feat/internal-test-authority`: exact typed founder approvals, independent schema-3 internal-test grants, atomic shared budget reservations with real/simulated breakdown, one-shot live submission claims, uncertain/late receipt reconciliation, overrun pause and authenticated unused-reservation release. No account-backed adapter or network provider calls are included. A bounded independent review found release/mode boundary gaps; both received regression tests and fixes. Local verification: **81 PostgreSQL tests pass**, Ruff passes. The restored-snapshot rehearsal and fresh encrypted backup passed. A scoped operator migration installed schema 3 and its matching receiver schema expectation/hash without changing existing business records; the worker remains sandbox-only. Release `70020e60843dc908b1c6fc33adae294722eba0b3` passed final CI and main-only deployment on the VPS. A post-release encrypted database snapshot restored 33 candidates / 20 discovered prospects / 0 orders / 0 marketing effects, preserving eight table counts/hashes. Task 2/3 actual account integrations remain pending advertiser/account/quote inputs.

Discovery research milestone complete on 9 November: 33 candidates, 30 current active-ad observations and 20 sourced discovered prospects. Buyer qualification remains unverified (0 qualified). The strongest five and source/contact details are in the existing Drive review; prior table decisions were preserved. Todoist C1/C2 are completed; advertiser/asset, Higgsfield and mailbox inputs remain assigned to Lior. No outreach or paid generation occurred.
