# Nixvert

Python/PostgreSQL operational worker for the [approved Nixvert specification](docs/operating-spec-v1.0.md). The 72-hour engineering tracer runs locally with simulated providers and durable receipts. **Production, commercial outbound email, payment collection and paid media are blocked.** A separate [manual controlled-mail test](docs/hostinger-controlled-mail.md) requires exact founder approval and independent operator scope. See [acceptance status](docs/acceptance-report.md) and [external gates](docs/launch-plan.md).

## Run the sandbox

Prerequisites: Python 3.11+, `uv`, Docker/Compose. PostgreSQL is real; SQLite is not supported. Sandbox fixtures use `.invalid` addresses and perform no external sends or charges.

```sh
uv sync --frozen --extra dev
docker compose up -d postgres
cp .env.example .env
set -a
source .env
set +a
uv run nixvert migrate
uv run nixvert sandbox-smoke --suffix first-run --at 2026-11-05T10:00:00+00:00
uv run nixvert daily-status
uv run nixvert readiness
```

Use a new suffix for a new simulated order. `--at` sets an explicitly simulated business-hour clock; it is available only in sandbox mode. Real provider webhook signatures still use the actual verification clock. The smoke uses non-video placeholders to test control flow; no QA receipt from this simulation validates real customer media.

```sh
TEST_DATABASE_URL="$NIXVERT_DATABASE_URL" uv run --frozen --extra dev pytest
uv run --frozen --extra dev ruff check src tests ops
uv run python ops/validate_workflow.py config/hermes/proposal-workflow.json
```

Tests create unique temporary PostgreSQL schemas and drop only those schemas. With no `TEST_DATABASE_URL`, the acceptance suite fails explicitly rather than silently substituting a database or skipping checks. Do not point tests at production.

## Business authority

- Pydantic records validate source evidence, aware dates, scope, formats and rights. Business/contact identities are normalized and deduplicated.
- Approvals bind canonical payload + effect + version + policy, signer and expiry. The founder CLI requires a separate secret token; agent proposals have no approval authority. Edits revoke prior batch approvals and pending sends.
- PostgreSQL transactions, unique operation/transaction keys, append-only events and an outbox enforce state. A global transaction advisory lock serializes business mutations at launch volume; the budget also uses an explicit reservation lock. Provider calls happen after a durable submission attempt.
- A crash/timeout after submission is quarantined. Reconciliation queries the provider's durable ledger; missing evidence never triggers blind replay. Claims have a five-minute lease; watchdog runs every 15 minutes.
- Suppression is permanent across marketing campaigns. Every follow-up needs exact approval, is cancelled by a reply/opt-out, and is limited to attempts 1/2 at 3/7 business days. New email submissions, including unresolved attempts, count against 20/day. Recipient business hours are enforced. A kill switch stops new claims; it cannot retract a provider request already in flight.
- The budget is `25000 - confirmed_cents - active_reserved_cents`; unknown outcomes retain reservations. Costs from repairs remain cumulative. The initial cap does not reset automatically, and no agent can raise it.
- Exactly $499 USD, accepted versioned terms, commercial gates and valid provider evidence create one paid order. Agents cannot assert payment through a CRM transition.
- Three original concepts, a complete approved licensed brief, two scoped jobs, rubric reasons, format/claims/rights QA, first-delivery approval, one included revision per video and feedback/economics form the fulfillment path. The delivery clock starts from the later verified payment/approved complete brief. Original revision windows do not quietly reset on redelivery.
- Daily reports distinguish simulated revenue/spend from live collected cash. The loop schedules the daily report after 18:00 Asia/Jerusalem. Discord effects remain queued/durable for a configured live notifier; the sandbox uses a fake receipt.

## Operator commands

`uv run nixvert --help` lists the typed CLI. JSON file inputs use the models in [`src/nixvert/models.py`](src/nixvert/models.py).

1. `add-prospect`, `transition ... qualified`, `record-audit`.
2. `create-outreach-batch ... --expires-at <aware-time>` produces the complete payload/digest. Read it, then run `approve <id> <digest> approved` with the authenticated founder token.
3. `send-approved <batch>` queues; `dispatch <effect>` submits once. `record-reply`, `suppress-contact`, `reconcile` and `watchdog` handle exceptions.
4. Request an `offer` approval, then `accept-offer`. `record-verified-payment` accepts signed sandbox evidence only; a vendor integration must implement/test its own real signature scheme.
5. `import-asset` copies authorized source media into the private content-addressed store. Request/apply `brief` and `concepts` approvals, then `reserve-generation`, `submit-generation`, `qa-asset`. `generation_revision` approvals bind a bounded repair; `revise-generation` preserves original spend and scope.
6. `delivery-payload` produces a two-asset package for exact approval; `deliver-order` queues it. Record customer acceptance/revision requests and evidence-based feedback. `repeat-opportunity` records actual returning-buyer interest as a separate sales cycle requiring a fresh approved offer and payment. `save-research-record` stores typed market/pattern evidence. `refund-review` computes a proposal only; no real refund is initiated.
7. `pause-outbound`, `pause-generation`, `health`, `daily-status`, `budget`, `readiness`.

Approve future follow-ups near their due date or choose an explicit expiry covering their due date. Email approval policy permits at most 14 days; other effects at most 48 hours. An expired approval never permits a send. Sandbox gates are explicitly labeled simulated and never imply live readiness.

## Engineering and deployment

OpenCode was used for scaffolding and a bounded code review; review corrections have regression coverage. NixKit was subsequently located at `its-nix/kit`. Its approved `nix-idea-to-mvp` workflow and pinned planning/verification skills have been read. The [remaining integration plan](docs/superpowers/plans/2026-11-05-real-advertiser-integration.md) records source commits and maps the next account-backed tests. The earlier sandbox implementation preceded this discovery; full MVP acceptance still requires the real consumer path.

- [72-hour milestones and external approvals](docs/launch-plan.md)
- [Operator kit, concepts, draft, ledgers and fulfillment runbook](docs/operator-artifacts.md)
- [Provider adapter and account validation guide](docs/provider-verification.md)
- [Hostinger controlled-mail provider: tested code and pending live verification](docs/hostinger-controlled-mail.md)
- [Deployment, encrypted backup/restore and rollback](docs/deploy-and-rollback.md)
- [Hermes proposal graph and security boundary](config/hermes/README.md)
- [Schema and event ledger](src/nixvert/schema.sql)

`docker compose --profile app up -d --build` runs the sandbox worker. Native commands use `state/media`; container commands use the named private-media volume. Choose one runtime for an operational database, or restore its matching media store before switching; missing/corrupt brief or delivery media blocks the workflow. The local Docker health check was performed and the background worker stopped after verification; PostgreSQL remains available for the native CLI. Hermes is a separate optional profile with an intentionally unconfigured image; supply a reviewed pinned runtime after the infrastructure gate. It has a separate network/home and receives no worker/provider/founder credentials. No VPS, DNS, account, repository remote or production deployment was created.

For internal storyboard previews, install local FFmpeg/fonts and run `uv run --extra dev python ops/render_internal_demos.py`. The three 1080×1920, 12-second MP4 previews are written to ignored `state/demos/`; source concepts are in the operator kit. They are original typography/shapes and are **not** real Higgsfield renders or finished customer ads. Media and private records never belong in Git.

## Architecture and the first real advertiser test

Open [the standalone architecture guide](docs/nixvert-architecture.html) in a browser. It explains the runtime, approvals, VPS/email setup, seller/invoicing gate and current Meta API status. The [sample advertiser test procedure](docs/sample-advertiser-e2e.md) and [non-secret input template](examples/sample-advertiser.example.json) prepare the real-service run. Advertiser selection and credentials are pending; live adapters and the restricted internal-test path still need implementation.

## Public-ad research helper

Generate research links without database configuration, API tokens or an external request:

```sh
uv run nixvert research-links --advertiser "Sample advertiser" --website https://example.com --country US
```

The output includes the advertiser page, a country-filtered Meta Ad Library search and a public web search. Website query strings/fragments are dropped; credential-bearing URLs are rejected. Links are navigation aids, not verified evidence or a scraping/Meta API integration. Review actual sources before `add-prospect` / `record-audit`; private performance data requires an authorized account integration.

The [validation budget](config/validation-ops-budget.json) retains the earlier $39.60/month single-venture reference and now separates the shared Nix foundation from optional venture hosting. Neither is an all-in quote for multiple servers; domain, tax/FX and variable AI usage are extra. It does not authorize purchases. Engineering/research/internal tests continue while seller setup is pending; real commercial collection remains gated.

## Lean Nix umbrella cost option

The $39.60 DigitalOcean/Workspace estimate is a conservative reference, not the minimum. The updated [budget comparison](config/validation-ops-budget.json) and [HTML guide](docs/nixvert-architecture.html) include a $9.79/month-equivalent introductory Hostinger KVM 2 + one Zoho Mail Lite mailbox option. This requires $222.96 initial cash for a 24-month server and first-year mailbox at the checked USD rates; tax, domain charges/renewal where applicable and AI usage are extra. Verify the actual cart/region/term/renewal before purchase.

The clarified target is a persistent **Nix foundation**, rather than one server sized to run every venture: one umbrella domain, hosted email and a small base VPS for the umbrella site, landing-page experiments and basic services. Ventures use subdomains pointed at the base or independent VPSs as needed. Nixvert retains its specified separate worker/Hermes runtime. The example `nix.example/vert` is a path; `vert.nix.example` is the independently routable subdomain. No real domain is selected.

The [HTML guide](docs/nixvert-architecture.html#foundation) now separates shared baseline costs from incremental venture costs. Light experiments can reuse spare base capacity; extra VPSs and paid APIs still add cost. Reusable launch/deploy/retirement templates are proposed work, not implemented generic provisioning commands. No deployment, DNS, account or production topology was changed.

OVHcloud also advertises a 15 GB Zimbra Starter mailbox included with a paid domain (SMTP/IMAP supported). Its VPS-2 starts at $8.50/month and VPS-1 at $4.54/month, before domain and tax; these are starting prices, with region, term and renewal still to confirm. Compare that domain/mail bundle before making a long prepaid commitment. Sources are recorded in the budget comparison.

The latest [annual provider comparison](evidence/provider-comparison.json) recommends evaluating OVHcloud VPS-2 at a verified public configurator total of $102 prepaid for 12 months (Canada East), plus a standard .com at $9.99 with included mailbox: $111.99 before tax/FX. Name availability, regional account eligibility and the actual domain/mail cart remain unverified. The cheaper VPS-1 was unavailable in both tested configurators. IONOS S+ offers a smaller 2 GB alternative at $61 first-year total including a promotional .com, with monthly charges over a one-year term; current later-year total is $92. The HTML budget section records the recommendation and limitations.

## Existing Hostinger reuse decision · 7 November 2026

Defer a new VPS purchase. Read-only SSH inspection found 2 CPUs, 7.8 GiB RAM, 2.2–2.3 GiB currently available and 44 GB free disk on the existing server, which already runs Nix company OS, Hatch and PDM. Use spare capacity for the umbrella site and bounded trials; most current containers have no memory cap and swap is disabled. The [inspection evidence](evidence/hostinger-capacity-inspection.json) records historical samples and a proposed, unapplied trial envelope. The full autonomous/live Nixvert deployment still requires its specified separate-VPS boundary or an explicit revision. No server changes were made.

The decision and Drive/storage policy are recorded in the [general Nix playbook](https://docs.google.com/document/d/1-LQeJGOjKe27s0KhOThkHA7IChhSEInxJ5NPw0QU4R8), under Nix → Company. Drive can hold documents, assets and encrypted consistent backups; live PostgreSQL remains on local server storage. Scheduled off-host backup authorization and restore verification remain pending.

## Workload retirement and January migration

The founder reports this VPS expires in January 2027 (exact day pending). Use it temporarily, prepare migration in December and establish one permanent Nix mother VPS, adding independent venture VPSs on scale-up.

At the founder's explicit request, all 11 PDM, Hatch and current Nix OS containers were stopped, their restart policies disabled, and the two legacy restart/auto-fix timers disabled. All data, images and code remain. Available RAM rose to 7.0 GiB; disk remains 53 GB used / 44 GB free. Algua and the landing-page benchmarks remain active. Hatch app containers required forced termination after the shutdown grace period; all database containers exited cleanly. See the [retirement evidence](evidence/hostinger-workload-retirement.json) and general playbook for recovery and migration details. The requested future Hermes-first company OS has not been implemented.

## Advertiser discovery first · 7 November 2026

The [discovery workflow](docs/operator-artifacts.md#discovery-inbox--first-implementation-priority) now has a separate candidate inbox, source history, evidence-backed reviews, ranking, suppression checks and atomic/idempotent promotion into the existing CRM. Use `nixvert discovery-plan` without any database or domain; the intake/review commands use PostgreSQL. The [templates](examples/discovery-seed.example.json) contain no real prospect data.

A private sandbox stack is running on the existing VPS with no public ports or external network route. The first supervised pass has 12 real candidate businesses (four per cohort), each with official-site observations and 25/100 for cohort fit. None has yet verified active-ad/contact evidence, none is promoted and no outreach occurred. This is not an unattended discovery bot or the first 20 qualified prospects. Meta's public fetch was throttled and computer/browser access was unavailable during verification. The umbrella domain is not owned and is not a prerequisite for this stage.

The live status and backup/restore evidence are recorded in [discovery launch evidence](evidence/discovery-launch.json). Real email, payments, media APIs and the future Hermes-first company OS remain separate pending work.
