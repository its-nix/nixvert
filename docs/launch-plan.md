# 72-hour launch tracking

Source: [approved operating specification](operating-spec-v1.0.md), retrieved 2026-11-05 from the founder-provided Drive link. Targets start when operational access is granted; this is not a claim that 72 hours have elapsed.

| Window | Deliverable | Current evidence / dependency |
|---|---|---|
| H0–24 | PostgreSQL/worker/approval/budget/outbox tracer | Acceptance suite and sandbox receipts in `evidence/`; see acceptance report |
| H0–24 | Dedicated isolated Hermes VPS | Blocked: instance, dedicated credentials, deployment authorization and hosting spending decision |
| H0–24 | Authorized real video smoke | Blocked: licensed test assets, account/API rights, selected model, bounded quote, spending authorization |
| H0–24 | First 20 legitimate prospects | Research queue/schema prepared. No prospects claimed without current active-ad/contact evidence |
| H24–48 | Up to 60 prospects, three cohorts | Requires permissible source research and manual verification; do not pad quota |
| H24–48 | Three demonstration concepts/assets | Three original concept packs and local 12s MP4 storyboard previews verified; provider renders blocked by media gate |
| H24–48 | 20 exact outreach drafts | Template included; personalization requires verified prospects and sender/address |
| H24–48 | Domain authentication + provider decision | External gates listed below; no account or DNS change authorized |
| H48–72 | Approve/send up to 20 emails | Blocked pending exact payload approval, authenticated mailbox, postal address, locality and legal/provider review |
| H48–72 | Followups/recovery, sandbox payment and daily report | Implement and verify locally; never interpret sandbox revenue as collected revenue |
| Days4–7 | First $499 pilot, two accepted videos | Hypothesis, dependent on live commercial and media gates |
| Days8–14 | Second pilot and cohort decision | Use actual contribution and acceptance; no invented ad performance |

## External gates and credentials

| Gate | Owner | Required evidence / credential | Exit condition |
|---|---|---|---|
| NixKit workflow | Nix engineering | Located: `its-nix/kit`; pinned workflow/plan/verification sources read | Remaining integration plan recorded; full real-consumer acceptance still pending |
| VPS / isolation | Founder + engineering | Dedicated Ubuntu VPS address, scoped SSH/Tailscale, approved hosting cost | Deploy/restart/rollback + restore verified; no shared Nix production secrets |
| Hermes / Discord | Founder + operator | Pinned Hermes/workflows version, dedicated LLM key, bot token/channel, authenticated founder identity | Agent proposals only; worker credentials inaccessible; daily report recovery tested |
| Email | Founder + growth | Domain/mailbox API key, SPF/DKIM/DMARC evidence, valid postal address, unsubscribe endpoint/policy | Live source and sender rights confirmed; exact batch approval with expiry; 20/day cap |
| Legal seller | Founder + accountant/legal | Registered entity/seller details, Israeli tax setup, invoicing/receipt treatment | Independently verified seller and invoice process |
| Payment | Founder + provider | Affirmative approval for customized AI creative service, scoped credentials, signed webhook or independent transaction verification | Sandbox + replay/forgery tests for actual adapter; live collection separately enabled |
| Customer terms | Founder + legal | Versioned scope, deadline, asset rights, revision/refund terms | Founder sign-off; buyer acceptance stored before checkout |
| Higgsfield / alternate | Founder + creative | HF_API_KEY_ID/HF_API_KEY_SECRET or approved alternative, rights/quotas/pricing, licensed assets | One authorized costed real 9:16 MP4 10–15s smoke + export/claims QA |
| Media and backup | Engineering | Private encrypted media store and separate backup encryption key, retention/deletion decision | Restricted access, encrypted backup + restore smoke |
| Refunds / first delivery | Founder | Exact refund/delivery payload approval and provider receipt | Explicit action approval; receipts reconciled; no agent-authorized refund |

No provider is presumed approved. Submit an honest managed-service description. Do not reclassify the service as SaaS. Hosting/domain/mailbox costs require a separate spending decision from the $250 first-week media/API ceiling. Keep secrets outside this repository.

## 2026-11-06 validation priority

The founder wants infrastructure, research and authorized internal tests to proceed while a Nix umbrella business setup is in progress. This does not establish a legal exemption or authorize unregistered customer collection. Keep the existing commercial gates; obtain professional confirmation of registration timing before commercial activity. The current no-commitment fixed budget is recorded in `config/validation-ops-budget.json`; no services have been purchased.

Public-ad research now has `nixvert research-links`: an offline URL helper with no Meta API, database or network requirement. It produces navigation links and does not qualify a lead or invent active-ad evidence. Use manually reviewed sources first; add read-only Marketing/Insights access when an advertiser grants it and the recurring use justifies integration.
