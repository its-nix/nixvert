# One-advertiser end-to-end integration test

Status: prepared; real advertiser, mailbox, Higgsfield account capabilities and exact render quote are pending. The 28-test deterministic sandbox suite already passes. The real-service integrations below have not been implemented or exercised yet.

Use [the input packet template](../examples/sample-advertiser.example.json) to collect non-secret test facts. Put an actual advertiser packet, assets, customer details and credentials under ignored `private/` or `state/`, never in tracked examples.

## Test boundary

The first run will use a real authorized advertiser and real generated videos, a controlled recipient inbox, and clearly labeled sandbox payment. Actual generation charges must enter the real-spend ledger; simulated $499 payment must never become collected revenue or an allegedly paid customer.

Implement a restricted internal-test entry point before running this combination. The existing worker rejects live providers by design. Do not mark a real provider as `sandbox=True`, disable the live guard globally, or invent a payment to get through the current path. An internal test needs its own founder authorization bound to advertiser, assets, recipient, model/request, bounded quote and maximum cost, separate from commercial payment evidence.

If the selected advertiser is not currently running ads, record that honestly. It can still be a valid authorized creative test; do not fabricate an active-ad observation to satisfy commercial prospect intake.

## Inputs

- Advertiser name/website and evidence that we own it or have permission to represent it.
- Product/service, audience, geography/language, CTA, brand guidelines and supported claims/disclosures.
- Licensed logos/product imagery/video/audio, their hashes and usage authorization. Public competitor media is research material, not automatically a licensed production asset.
- One controlled test recipient, dedicated business sender and domain authentication evidence.
- Dedicated Higgsfield API key ID/secret in ignored environment/secret storage, plus enabled video models, rights/quotas and a current bounded quote. No credential values belong in the packet or test report.
- Exact internal-test scope and a maximum paid amount reviewed once the real quote is available; the shared first-week $250 ceiling still applies. Existing real spend must be deducted.
- Existing seller information can be collected concurrently. Seller/accounting readiness does not block an authorized internal creative demonstration; it gates real collection.

## Implementation before the real run

1. Implement the actual Higgsfield adapter against the account's supported API: quoted submit, provider request ID, polling, output download, charge evidence and uncertainty reconciliation. Verify whether idempotent submit/lookup is supported; without authoritative evidence, quarantine an uncertain request.
2. Implement the dedicated mailbox adapter and inbound reply/opt-out processing. For this test, enforce an exact recipient allowlist containing only our controlled addresses. Preserve provider IDs and reconciliation evidence. Review the provider's intended sending policy before prospect campaigns.
3. Implement the restricted internal-test purpose described above. Preserve authentication, exact-payload approvals, rights checks, kill switches, idempotency and real budget enforcement. Keep test-payment evidence separate from live cash metrics.
4. Select a real payment provider only after its service/seller eligibility is confirmed; integrate and verify its own sandbox webhook signature/replay rules. The existing HMAC fixture is not a substitute for that vendor's signature scheme.
5. On the VPS, deploy the separately scoped Hermes runtime only after native workflow validation, tool/egress restrictions and model-cost controls. If this access is not ready, run the first integration test with reviewed proposals supplied through the CLI, and report agent orchestration as untested.

## Execution and evidence

| Step | Action | Pass criteria / evidence |
|---|---|---|
| 1 | Intake + research | Dated sources, rights and identity are checked. Ad observations are factual; unobserved performance stays unknown. |
| 2 | Original audit | Three evidence-backed observations and a testable original improvement hypothesis; no copied creative or invented ROAS. |
| 3 | Exact send approval | Founder approves the actual controlled recipient, sender, subject/body/footer, effect, version and expiry. |
| 4 | Real email round trip | One provider submission, message arrives, received SPF/DKIM/DMARC results retained, reply recorded, follow-ups cancelled. |
| 5 | Opt-out | Send a controlled opt-out, verify persistent global suppression, attempt a later promotional send and confirm it is blocked. Use a separate controlled contact for any continued test conversation. |
| 6 | Payment sandbox | Use a selected provider's sandbox when ready. Authentic event works once, replay does not duplicate the order, tampered signature/amount/currency fails. Until selected, retain this as an explicitly simulated seam. |
| 7 | Approved complete brief | Supported claims, asset rights, usable private files, owner and timestamps; sign-off recorded. Verify later-of-payment/brief clock on the commercial path using a controlled test clock. |
| 8 | Three concepts | Distinct mechanisms, timestamped model-independent storyboards, product integration, CTA and uncertainty-labeled hypothesis. Review the chosen directions. |
| 9 | One bounded provider smoke | Check actual account pricing/rights; authorize the concrete request and reserve its maximum cost before one real render. Inspect the downloaded export and reconcile actual charge before proceeding. |
| 10 | Two finished videos | Produce two original 9:16 videos, each 10–15s, within the remaining authorized real budget. Preserve prompts, model/version, input/output hashes and provider IDs. |
| 11 | Actual QA | FFprobe verifies container/codec/dimensions/duration; human review checks hook, relevance, story, product fidelity, claim safety, pacing, legibility, audio and CTA with reasons. Metadata alone is insufficient. |
| 12 | One revision | Exercise an in-scope repair with a new bounded reservation; cumulative spend retained; included revision counter updates; original request window/deadline does not silently reset. |
| 13 | Delivery | Approved private package contains two actual MP4s, captions/copy, rationale and provenance. Open/download from the controlled buyer's side and record receipt/acceptance. |
| 14 | Recovery | Inject crashes at local provider doubles first, then use an authorized real low-cost operation only where needed: restart and reconcile its original provider ID without duplicate submission or charge. Never cause an unnecessary second paid render just to reproduce an already proven local branch. |
| 15 | Backup + report | Restore matching database/media into an isolated target; verify hashes, suppression, reservations and receipts. Daily report reconciles real spend and still shows $0 collected live revenue for this internal run. |

## Run report

Record each checkpoint as `passed`, `failed`, `blocked` or `not exercised`, with source/receipt IDs, owner and next action. Include:

- Real versus simulated services, selected advertiser and permission record.
- Actual paid amounts, active reservations and remaining authorized budget.
- Two MP4 hashes/metadata, creative QA reasons, revision evidence and delivery/acceptance.
- Duplicate-effect counts, recovery results and remaining integration gaps.
- Separate outcomes: operational/creative fulfillment, commercial readiness and any later campaign-performance experiment. Completing this test does not establish ROAS or sales uplift.

The existing regression suite, Docker smoke and restore scripts remain the baseline. Run new adapter/integration checks appropriate to the implementation, then the shared acceptance suite. No real commercial launch follows automatically from a successful internal test.
