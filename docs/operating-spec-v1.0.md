# Nixvert — Agent-Operated Launch Specification

**Version:** 1.0 (founder-approved decisions consolidated), 2026-11-04  
**Status:** Design approved for engineering handoff; **NOT** authorization to create accounts, charge customers, send external outreach, or deploy to production. Those actions have separate operational gates.  
**Owner:** Nixvert; governance through the Nix company OS, daily operations independent.  
**Timebox:** 72-hour operational launch target; first collected paid pilot target within 7 days; evidence-based go/adjust/stop decision on day 14. Targets are hypotheses, not forecasts.

## 1. Problem statement

Advertisers need a continuing supply of original, persuasive video creatives. Researching audiences/hooks, creating variations, finding buyers, following up, and delivering accepted videos consume time and specialist effort. Nixvert needs to earn revenue quickly by running an agent-operated, repeatable creative service; the **creative intelligence** must remain horizontal across products, audiences and industries, while **advertiser intelligence** searches for the most economically attractive customer market.

## 2. Solution and approved offer

**Customer promise:** Nixvert creates original short-form advertisements using evidence-informed creative concepts, customer-authorized assets, and AI video production; creative decisions remain reviewable and results are not guaranteed.

**Initial paid pilot, approved commercial configuration:**
- **Price:** **USD $499**, charged **100% upfront**, *only after* seller, provider, invoicing and customer-terms readiness is verified.
- **Deliverables:** **two original vertical 9:16 video advertisements**, each **10–15 seconds**; **three proposed concepts** for selection; **one in-scope revision round per finished video**; final MP4s plus captions/copy, concept rationale and export package.
- **Delivery target:** **72 hours** measured from the *later* of confirmed payment and a complete **approved brief with usable licensed assets**. Missing information, customer approval delay, or customer-requested change resets/pauses the clock only if communicated and agreed in writing. Never quietly extend the deadline.
- **Quality/acceptance:** videos match the approved concept/brief, supported product claims, agreed platform format/duration, legible key text, intelligible audio where used, and no material visual or factual defect; no promised ROAS, impressions, virality, approval by Meta/TikTok or any sales uplift.
- **Revision scope:** repair errors and reasonable changes within the approved concept; a fundamentally new angle, new product or changed brief requires a new quote and explicit buyer consent. Request window: **7 calendar days from delivery** (proposed standard term, subject to seller/legal review).
- **Proposed explicit service failure/refund rule:** if Nixvert fails to deliver by the deadline and no written extension is accepted, customer can elect cancellation and refund of **undelivered** work. If neither accepted, conforming ad is delivered, refund **$499**; if exactly one is accepted and the other remains undelivered/nonconforming after the included revision, refund **$249.50**; if both are conforming and accepted, no quality-based refund beyond applicable law. Processing timelines and any mandatory consumer protections take precedence. Refunds are initiated by a founder-authorized payment operation, logged and confirmed with provider evidence. **Founder must approve the final customer-facing terms with suitable legal/accounting advice before first sale**; this is an executable policy proposal, not jurisdiction-specific legal advice.
- **Pre-sale proof:** free *audit + original storyboard or concept*, not a complete free ad. Any public/customer reference assets used for a demo must be authorized; never present a spec sample as endorsed or as verified marketing results.

**Initial geography:** US English-speaking customers. **Three experiment cohorts:** performance-marketing agencies, established e-commerce/DTC brands, and high-ticket local services. No permanent industry specialization before commercial evidence. **Product positioning:** an agent-operated managed service first; self-service SaaS is out of scope until repeatable demand and fulfillment are shown.

## 3. Implementation Decisions — Locked architecture and governance

| Question | Decision | Why |
|---|---|---|
| Brand | **Nixvert** | One horizontal advertising brand |
| Runtime | **Dedicated, isolated Hermes environment** on a **separate VPS** | Operational independence from Nix company OS and local workstation |
| Decision-making | Hermes Operator delegates to **Growth** and **Creative** agents | Two substantive intelligence functions, minimal management hierarchy |
| Source of truth | **Python deterministic worker + PostgreSQL** | Agents do not own money, state, approvals or side effects |
| Workflow tool | Hermes Workflows for bounded agent graphs/review; Python worker for transactional business processes | Do not turn agent-run logs into CRM/payment authority |
| Engineering | **OpenCode**; project repo discovered/created only with authorization | Coding harness separated from operations |
| Communications | **Dedicated authenticated email** first; Discord for operator oversight | Approval-gated initial outreach; bounded policy-based autonomy only after founder grant |
| Payment | **Approved Merchant of Record preferred**, **verified Israeli-compatible direct processor fallback** | Do not block pilot sales on unsuitable MoR onboarding |
| Cost | **$250 hard ceiling for first-week paid media/API tests** | Real spending controls; not a target to exhaust |
| Service | **$499 upfront, two 10–15s ads, one revision each, 72-hour target** | Fixed-scoped, measurable pilot |
| Compliance | Verify legal seller setup, invoicing, approved provider and customer terms **before live collection** | No undeclared or misrepresented merchant activity |

**Important constraint:** An MoR can support payouts to Israeli sellers but still reject Nixvert's **customized, partly human-reviewed creative service**. Polar and Paddle limit human services; Dodo prohibits primarily manual custom digital design, with limited productized-service exceptions subject to review. **No provider is approved for this exact business model as of this spec.** Submit honest service description, obtain affirmative provider permission; otherwise use a compliant direct processor when verified. Never relabel a managed service as pure SaaS. Tax treatment and Israeli seller registration remain separate accounting/legal questions even with an MoR.

### Official policy sources checked 2026-11-04
- Polar acceptable-use policy: https://polar.sh/legal/acceptable-use-policy
- Paddle acceptable-use policy: https://www.paddle.com/help/start/intro-to-paddle/what-am-i-not-allowed-to-sell-on-paddle
- Dodo merchant acceptance: https://docs.dodopayments.com/pt-BR/miscellaneous/merchant-acceptance
- FTC US commercial email: https://www.ftc.gov/business-guidance/resources/can-spam-act-compliance-guide-business
- Hermes Workflows: https://hermes-agent.nousresearch.com/docs/plugins/hermes-workflows

## 4. User stories

1. As founder, I want a daily view of leads, replies, payments, media spend and blockers so I can steer growth without supervising every task.
2. As founder, I want production/outbound kill switches so a runaway agent cannot spend or message uncontrollably.
3. As founder, I want each external outbound batch tied to an exact approved payload and expiry so drafts cannot be changed after approval.
4. As Growth Agent, I want to research several markets in parallel so the best buyer is selected from actual evidence.
5. As Growth Agent, I want a deduplicated, cited prospect record with contact source, score and next action so no opportunity is lost.
6. As Growth Agent, I want to audit existing ads and draft a tailored creative hypothesis without assuming their performance.
7. As Growth Agent, I want a legitimate fallback when a prospect cannot be contacted without scraping or violating a platform's rules.
8. As prospect, I want an intelligible audit and clear $499 pilot scope so I can assess value before paying.
9. As prospect, I want truthful outreach and an immediate opt-out so my business can decline further messages.
10. As buyer, I want a clear offer, delivery deadline, revisions and refund terms so I know exactly what I purchase.
11. As buyer, I want to approve the brief and concepts so my brand and product claims remain accurate.
12. As buyer, I want two usable, original 10–15-second video ads and their related copy so I can test them.
13. As buyer, I want an included revision when a video fails the approved brief so I am not charged for preventable errors.
14. As buyer, I want a defined refund path if the service fails so the risk is understandable.
15. As Creative Agent, I want a generic, evidence-labeled creative-pattern library so I can apply attention theory across markets.
16. As Creative Agent, I want model-independent concept specs so a generation-provider outage doesn't destroy work.
17. As execution worker, I want typed action requests, immutable receipts and valid approvals so LLM text cannot directly cause unsafe side effects.
18. As execution worker, I want cost reservations and provider reconciliation so retries do not duplicate charges or exceed budget.
19. As payment operator, I want only verified provider transactions to create paid orders so false webhooks or agent claims cannot unlock delivery.
20. As operations owner, I want stale tasks detected and escalated with reason/owner/deadline so failures cannot become invisible.
21. As returning buyer, I want campaign learning to be grounded in actual accepted outputs and optional real ad results so subsequent concepts improve.
22. As Nix engineering owner, I want a single end-to-end test seam and deterministic recovery checks so changes remain auditable.

## 5. Domain glossary and canonical records

- **Market:** candidate segment with observed acquisition, pricing, creative fit, margin and retention signals.
- **Prospect:** deduplicated business with cited active-ad/contact evidence, source and timestamp, fit score, opt-out/suppression, owner and `next_action_at`.
- **Opportunity:** an attempt to sell an approved Offer to one Prospect; separate from a paid Order.
- **Audit:** cited observations about a prospect's ads and a *hypothesis* for an original improvement; never claim access to their ROAS.
- **CreativePattern:** reusable attention/persuasion mechanism (hook, contrast, humor, proof, objection, emotional payoff, pacing, reveal), source, applicability, contraindications, provenance, confidence and rights notes. **Views are not sales evidence.**
- **Brief:** product, audience, desired action, voice/brand guidelines, approved claims/evidence, mandatory disclosures, asset rights and sign-off.
- **Concept:** hook, consumer insight, beats/timestamps, product integration, CTA, test hypothesis and model-independent storyboard.
- **Order:** seller-accepted contract, price, payment evidence, scope, approved brief, deadlines, revision counters and delivery/refund status.
- **GenerationJob:** model/provider, input hash, cost quote/reservation, provider ID, status/attempts and reconciliation evidence.
- **Asset:** media with generation provenance, licensing status, QA result, storage and customer delivery receipt.
- **Approval:** signer, payload digest, scope, expiry, policy version and audited decision; cannot apply to subsequently edited payload.
- **Event:** append-only state transition or external-effect record with timestamps and stable operation ID.

## 6. Operating architecture and trust boundaries

**Founder ↔ Discord operator channel ↔ isolated Nixvert Hermes Operator (Growth + Creative)**. Hermes produces *proposals and typed records*; **Python worker + PostgreSQL** enforce business rules and interact with **lead sources, email, video APIs, payment provider and file storage**. Main Nix Hermes handles governance/engineering requests only and is never needed for daily Nixvert execution. OpenCode writes and tests code, not customer outreach.

**Initial infrastructure:** separate Ubuntu VPS (provisional starting size 2 vCPU/4 GB RAM/40 GB SSD, adjust to observed load); Docker Compose (`hermes`, `worker`, `postgres`, optional HTTPS webhook proxy), encrypted persistent media/backups, Tailscale/SSH administration, scoped credentials. No GPU, Kubernetes, browser automation fleet, separate vector DB, public SaaS or dashboard required. Start with a CLI for approvals and Discord notifications; add signed Discord approval actions only after secure identity verification, exact-payload digest binding and expiry are tested.

**Hermes Workflows risk boundary:** do not permit agent-authored shell/argv execution, dangerous graph callbacks, unconstrained command access or shared high-privilege credentials in workflow gates. Reserve external side effects to allowlisted deterministic worker actions; load untrusted ad pages and captions as data only. Workflow graph runs, memory and logs are nonauthoritative for money/CRM state.

**Provider adapters:** `ProspectSource`, `EmailSender`, `MediaGenerator`, `PaymentProvider`, `AssetStore` hide vendor specifics. A provider may be a founder/manual operation in v1 if it emits a valid signed/verified receipt. Payment integration does not block research, drafting or internal video demonstrations.

## 7. State machines and invariants

**Opportunity:** `discovered → qualified → audited → outreach_drafted → awaiting_send_approval → contacted → replied/proposal_sent → won_pending_payment → converted` or `lost/suppressed`. Follow-ups are a due-date/attempt field, not independent duplicate opportunities. A `blocked` status stores reason, owner, deadline and recovery action; `suppressed` forbids promotional sends.

**Order:** `draft → awaiting_terms_and_payment → payment_verified → brief_pending → brief_approved → concepts_ready → concept_approved → rendering → qa_review → customer_review → accepted/delivered → closed` with `revision_requested`, `blocked`, `cancelled` and `refund_review` branches. **Only verified payment may activate paid generation.**

**Media job:** `proposed → budget_reserved → submitted → polling → succeeded/failed/uncertain → accepted/rejected`. `uncertain` is quarantined for reconciliation, never blind retry.

**Payment:** `pending → verified → refunded/disputed`; transaction IDs, amounts and currency must match the Order, signed webhook or founder-verified direct provider record.

**Global invariants:** every live entity has owner/next action/deadline; every external effect has deterministic idempotency key + receipt; no send without an unexpired batch approval (initially), no generation above $250 first-week budget, no payment claims from agent summaries, no publishing or copied competitor ads, no unsupported claims, no false endorsements, no customer content reuse without consent. All clocks and timestamps are timezone-aware; prospect-contact time respects recipient locality.

## 8. Six executable standard operating procedures

### W1 — Market intelligence and prospect discovery
- **Trigger:** daily job or approved manual request.
- **Inputs:** three market cohorts; permissible public ad sources; existing suppression/CRM records.
- **Action:** research businesses currently running ads; check factual source/recency; dedupe; identify legitimate business contacts; score and rank.
- **Score (100):** active advertiser 25; segment fit 25; original creative opportunity 20; decision-maker reachable 15; recurring creative need evidence 15.
- **Deliverable:** up to **20 quality-checked prospects per cohort (target 60)**, each with source URL, observation/date, score, owner and next action. Never pad weak data to hit quota.
- **Fallback:** blocked platform/API → allowed source or manually reviewed public results; no lawful contact → archive; insufficient leads → broaden relevant subcategories and note reason.
- **Test:** duplicates and missing evidence excluded; no outreach implied by inclusion.

### W2 — Audit → outreach → follow-up
- **Trigger:** qualified Prospect, not suppressed/previously contacted, legitimate business-contact channel.
- **Action:** inspect public ads as references; produce original 3-point audit + creative hypothesis + concise $499 offer; review factual/IP/compliance risks; founder approves **exact recipients, subjects and content hashes**; send through dedicated SPF/DKIM/DMARC-authenticated domain; write provider ID + event; schedule at most **two** respectful follow-ups on default cadence **3 and 7 business days**, canceled immediately on reply/opt-out. Initial cap **20 new outbound emails/day**; later policy-based automation only after founder explicitly grants segment, time window, cap, content constraints and revocation method.
- **Deliverable:** sent-event receipt, CRM stage and specific next action.
- **Fallback:** no verified sender or compliance details → drafts only; mail failure → reconcile before resend; bounce/opt-out → suppress globally; no reply after sequence → archive; poor responses after 30 delivered → change segment/sample/pitch and re-approve.
- **Test:** crash does not double-send; invalidated approval never sends; opt-out permanently blocks future campaigns.
- **Compliance:** FTC CAN-SPAM applies to B2B; truthful headers/subject, advertisement identification, valid postal address, clear opt-out, timely honoring and suppression are required. Check other applicable laws/provider terms before sending.

### W3 — Sales → verified payment
- **Trigger:** interested reply or founder-approved sales proposal.
- **Action:** confirm fit and scope, get customer's agreement to versioned terms + licensed asset commitments, send authorized provider checkout/invoice, confirm **$499 USD payment** via signed webhook or independent provider transaction evidence, check seller/invoicing gate, write one PaymentEvent, then create exactly one Order.
- **Deliverable:** approved terms, verified transaction, paid order, customer receipt/invoice process.
- **Fallback:** MoR declines/has no explicit permission → use legally verified Israeli-compatible processor; both unavailable → continue sales conversations, waitlist *without collecting money*, no false 'paid' status; provider uncertainty → manual reconciliation; disputed/refunded → freeze affected production and escalate.
- **Test:** forged webhook, repeat webhook and agent assertion cannot create paid Order.

### W4 — Generic creative reasoning → Higgsfield rendering → QA
- **Trigger:** verified Order + complete approved Brief.
- **Action:** review universal creative patterns and product/consumer context; prepare **3 distinct original concepts** (mechanism and audience hypothesis, not 3 superficial variants); choose/approve; compile structured shots, timing, brand claims, visual references and CTA into model-independent prompt and Higgsfield adapter request; estimate and reserve budget; render; inspect claims, product fidelity, 9:16 duration 10–15s, pacing and hook, legibility, rights and export usability; run allowed bounded revision; deliver two acceptable assets and copy securely.
- **Deliverable:** two videos, source concept/prompt versions, QA receipts, copyright/rights provenance, total cost, delivery receipt.
- **Fallback:** generation API inaccessible → verified alternate provider; if video cannot meet promised format/quality, **do not silently substitute images**—seek customer agreement or refund; uncertain provider charge → reconcile; failed QA → bounded retry/revision then human intervention; imminent deadline → notify customer and offer documented extension or refund.
- **Test:** one end-to-end rendering smoke with authorized test assets; per-order two-video scope; no creative reuse without permission.

### W5 — Retention and learning
- **Trigger:** delivery/acceptance and optional customer result data.
- **Action:** request simple feedback and whether the creative ran; record acceptance, revisions, reasons, performance metrics only when actually reported; add tagged evidence/uncertainty to CreativePattern library; propose a repeat batch with new hypotheses.
- **Deliverable:** post-delivery feedback record, repeat-offer next action, unit economics.
- **Fallback:** no campaign data → learn from acceptance only, not alleged sales lift.
- **Test:** no invented ROAS or fabricated testimonial.

### W6 — Watchdog, recovery and founder reporting
- **Trigger:** every 15 minutes + each failure; daily summary (default 18:00 Asia/Jerusalem).
- **Action:** find overdue next actions, provider-uncertain jobs, stalled approvals, bounce/opt-out, charges or over-cap requests, payment disputes; reconcile/retry boundedly or block with explicit owner, reason and remedy; send concise report to Discord.
- **Deliverable:** no silent stuck work; daily segment funnel + spend + accepted ads + blockers.
- **Fallback:** Discord unavailable → durable report in DB/log and send on recovery; database unavailable → halt outbound/render/payment side effects and alert via independent health mechanism.
- **Test:** restart after crash without duplicated email, charge, render or delivery.

## 9. Approval and autonomy model

**Autonomous:** lawful research; trend assessment; lead scoring; creative concepts; drafts; CRM notes; non-paying test plans.  
**Bounded with caps:** authorized video renders within **$250** total first-week paid media/API budget; permitted worker actions only; every reservation, attempted submission, confirmed charge and refund logged.  
**Founder-reviewed initially:** exact outbound recipient batches and templates; customer-facing concepts/claims; first completed deliveries; custom terms/discounts; all actual refund decisions; any expansion of sending permissions or spending ceiling.  
**Never agent-self-authorized:** merchant onboarding representations, tax/legal status, creating real charges, lifting suppression, publishing to customer accounts, misrepresenting IP rights, unreviewed bulk outreach, bypassing safeguards.

**Budget details:** atomic `available = 250 - confirmed_spend - active_reservations`. Reserve max quoted cost before paid request; reconcile actual provider charges, failed requests and refunds. If real provider costs cannot be bounded, do not submit autonomously. Hosting, domain, mailbox and ordinary tools are outside the $250 **media/API** budget and require a separate founder spending decision; never silently expense them.

## 10. Interfaces and storage

**Typed records:** `MarketCandidate`, `Prospect`, `Audit`, `OutreachDraft`, `ApprovalRequest`, `Offer`, `PaymentEvidence`, `Order`, `CreativeBrief`, `CreativeConcept`, `GenerationRequest`, `CreativeQA`, `DeliveryReceipt` with version, source/evidence, timestamp and validation errors.

**Minimal worker commands/endpoints:**
- `approve(approval_id, actor, exact_payload_digest, decision)` validated against authenticated founder/expiry.
- `create_outreach_batch`, `send_approved`, `record_reply`, `suppress_contact`.
- `record_verified_payment(provider, tx_id, order_id, evidence)`, with signed webhooks **only after** provider is configured and tested.
- `reserve_generation`, `submit_generation`, `reconcile_generation`, `qa_asset`, `deliver_order`.
- `daily_status`, `health`, `pause_outbound`, `pause_generation`.

**Consistency:** PostgreSQL transactions; append-only Events and transactional Outbox; no generic `execute(agent_text)` endpoint; unique indexes on business identifiers, provider transaction ID and idempotency key; outbox send reconciliation; worker leases and deadlines. **Approval must bind exact payload, version and requested effect**. Media and customer data private, encrypted backups with restore test, restricted access/retention and deletion path. No CRM data, assets or secrets committed to GitHub.

## 11. Quality, economics and market-selection decision

**Creative rubric:** opening 0–2s hook (clear reason to watch), relevance/consumer motivation, story arc, original product integration, brand/product fidelity, proof/claim safety, pacing/transitions, text/audio clarity, CTA. Store rubric reasons, not only a numerical score. **Accepted asset** and **profitable ad** are different signals.

**Funnel:** researched → qualified → audited → approved → sent → delivered → replied → sales call → paid → accepted → repeat. Compare separately by cohort and record sender/source/time. **Primary metric: collected revenue and cash contribution**, not impressions, follower count or render count.

**Unit economics:** revenue – payment fees – media/API fees – revisions – estimated human time – refunds – other directly attributable fulfillment expenses. Prospects are ranked by early observed conversion, contribution per labor hour and likelihood of repeat purchase; three-market tests are deliberately exploratory, not statistically definitive.

**Day-14 decision:** concentrate on any cohort producing credible paid demand + accepted output at positive contribution; change offer/creative quality if replies but no closes; change channel/market if poor verified replies; stop scaling if costs/revisions destroy economics. No automatic commitment to a niche before evidence.

## 12. Testing Decisions — Verification and release gates

**Highest-value test seam:** simulated `qualified Prospect → approved outbound → response → approved Offer → verified payment → approved Brief → render → QA → delivery → feedback` using real PostgreSQL and test doubles for providers; then individual real-service smoke tests within authorized accounts/budgets.

**Required checks:**
1. Invalid CRM transitions and duplicate prospects rejected.
2. Exact-payload approval expires when message edits; no approvals means zero sends.
3. Crash/restart and duplicate send requests produce one message event/side effect; uncertain external send is reconciled, not blindly replayed.
4. Global opt-out blocks all subsequent marketing including follow-ups.
5. Forged/replayed payment events never yield a paid Order; a verified transaction yields exactly one.
6. Media reservation/confirm/release obeys $250 hard cap under concurrency; uncertain provider result is reconciled once.
7. Bad quality triggers bounded recovery and visible blocker; no fabricated performance claims or unauthorized media reuse.
8. Restore PostgreSQL/media backup and complete smoke after service restart.
9. Live payment checkout stays disabled until verified legal seller + approved business model/provider + invoice/receipt + customer terms gates.
10. Send domain authenticated and CAN-SPAM controls tested before any real commercial outreach.
11. Higgsfield account/API rights, true export quality, model pricing and quotas validated before customer promise is activated.

**Done definition:** tests pass, one permitted end-to-end sandbox execution completes with receipts, one authorized real media smoke works, and **operational** gates for outbound/payment are explicitly reported as `ready` or `blocked`. Never claim launch-ready merely because the code builds.

## 13. Out of Scope until revenue

Public self-service SaaS; autonomous ad buying/publishing; platform account integrations and performance attribution; proprietary foundation model; full editing timeline; scraping workarounds; a second agent harness/OpenClaw; n8n unless justified by observed workflow limits; dashboards/vector databases/queues beyond what the tracer bullet needs; promises of ROAS, guaranteed views or platform approval.

## 14. Approved schedule and delivery artifacts

**H0–H24:** architecture tracer bullet, test database/worker/approvals/budget/outbox, isolated Hermes deployment, one real authorized video smoke, first 20 legitimate prospects.  
**H24–H48:** complete research target up to 60 prospects (20 per cohort), 3 cross-industry demonstration concepts/assets, 20 approved outreach drafts, domain authentication and payment-provider eligibility decision.  
**H48–H72:** approve and send up to 20 compliant emails, test follow-ups/recovery, complete payment path in sandbox/manual-verified mode, daily revenue/exception report.  
**Days 4–7:** 40–60 cumulative high-quality pitches if compliant capacity allows; target first collected $499 pilot; deliver accepted videos under scope and $250 first-week paid API cap.  
**Days 8–14:** target second paid pilot, collect feedback, rank cohorts by contribution, implement only recurring bottleneck improvements.

**Required engineering handoff artifacts:** tested repository/config, deploy/rollback procedure, signed-off domain and commercial gates, database schema/events, operator runbook, provider adapter guide, daily KPI report, actual spend/recovery test evidence.  
**Required operator artifacts:** prospect ledger, creative-pattern taxonomy, three sample concept packs, approved email batch, sales objection ledger and a first-customer fulfillment runbook.

## 15. Further Notes — External readiness facts (not new strategic decisions)

These must be discovered or verified in implementation, without silently inventing answers:
- Which VPS vendor/instance is provisioned; actual DNS/domain/mailbox; which dedicated Hermes runtime credentials are available.
- Which official Higgsfield API endpoints and rights are enabled for this seller account; one real costed generation baseline and permitted export quality.
- Which MoR (if any) explicitly **approves managed customized AI creative production**; if none, which Israel-compatible direct processor is active with proper seller/tax/invoicing arrangement.
- The correct registered seller/business identifiers, invoice treatment, published terms and valid commercial-email postal address (founder/legal/accounting gate).
- Who is the authenticated operator capable of approving real outgoing payloads and confirming commercial readiness.

**No additional design questions block implementation of test mode, internal media prototypes, compliant research or drafting.** External payment, outbound sends and live customer deliveries remain gated on the relevant verified facts and founder approvals.
