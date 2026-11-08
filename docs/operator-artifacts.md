# Operator launch kit

## Discovery inbox — first implementation priority

The first version is a supervised research pipeline, not an unattended search bot or a Meta API integration. No domain or mailbox is needed to use it. `discovery-plan` generates the US three-cohort search work queue without network or database access. Review permissible public sources, then submit factual candidates; never infer active ads, buying intent or performance from a homepage.

```sh
nixvert discovery-plan
nixvert migrate
nixvert discover-candidate private/discovery/one-business.json
nixvert import-candidates private/discovery/candidates.json
nixvert discovery-queue --cohort dtc-ecommerce
nixvert review-candidate CANDIDATE_ID private/discovery/review.json
nixvert promote-candidate CANDIDATE_ID
nixvert archive-candidate CANDIDATE_ID "No appropriate business contact found"
nixvert discovery-report --output private/discovery/review.html
```

Start from the [seed](../examples/discovery-seed.example.json) and [review](../examples/discovery-review.example.json) templates; replace names, URLs, timestamps and observations. A review factor is either `null` (unverified) or an object containing `url`, `observed_at` and a factual `observation`. There is no email-pattern guessing or automatic sending. Batch imports return one receipt/error per row and exit nonzero on any failed row; successful prior rows remain saved and re-import is deduplicated.

Candidates deduplicate by normalized business hostname; later sources are retained without reopening archived/promoted records. Reviews score the specification's 25/25/20/15/15 factors only when citations are current (30 days). Generic Meta search links are navigation aids and cannot serve as active-ad proof. Promotion requires current active-ad and segment-fit evidence, a cited legitimate business email, a recipient timezone and no global suppression. Missing evidence stays visible in the queue. Promotion atomically creates one CRM prospect/opportunity in `discovered` state; it does not mean the prospect is qualified or authorize outreach.

The initial 7 November research pass contains 12 real businesses, four per cohort, with official-site observations. Only cohort fit has been reviewed: each is 25/100, none has verified active-ad/contact evidence, none is promoted and none has been contacted. This is not the specification's first 20 quality-checked prospects. Browser research was performed with connected tools; recurring unattended collection is not enabled.

## Prospect ledger

Use the worker's typed intake; private records stay outside Git. Required CSV/import columns:
`business_key,business_name,cohort,source_url,observed_at,ad_observation,contact,contact_source_url,contact_rights,recipient_timezone,active_advertiser,segment_fit,creative_opportunity,reachable,recurring_need,owner,next_action_at,deadline_at`.
Weights are 25/25/20/15/15. Require cited current advertising and legitimate business-contact evidence; score only evidence. Deduplicate business and normalized contact, check global suppression before every send. Cohorts: performance agencies, established e-commerce/DTC, high-ticket local services. Research target is up to 20 qualified records each, never a padded list.

No real prospect is asserted by this starter kit. Public accessibility does not establish reuse rights or email permission.

## Creative pattern taxonomy

For each pattern record `mechanism,source,observed_at,applicability,contraindications,provenance,confidence,rights_notes,evidence_type`. Distinguish a hypothesis, observed attention, customer acceptance and verified campaign results.

| Mechanism | Applicability | Contraindication / uncertainty |
|---|---|---|
| Pattern interruption | Clear 0–2s visual question | Avoid unrelated shock or misleading reveal |
| Before/after contrast | Verifiable product benefit | No invented transformation or unsupported outcome |
| Demonstrated proof | Authorized demonstration of a real feature | No testimonial, endorsement or result without evidence |
| Objection resolution | One evidenced buyer friction | Avoid invented customer quotes |
| Humor / emotional payoff | Brand-approved relatable tension | Avoid stereotypes and claims implied by exaggeration |
| Reveal / pacing | Product shown as part of a coherent story | Hook must resolve; views are not sales evidence |

## Three original demonstration concept packs

All three are internal hypothetical storyboards. No customer endorsement, authorized product claim, result or completed video is implied. Each needs a brand-approved brief, licensed product assets and founder concept approval before rendering. Output target: vertical 1080×1920, 12 seconds, MP4 plus separate captions/copy.

### Agency: “The blank timeline”
- Insight/hypothesis: a familiar production bottleneck may make a creative service relevant to agency buyers.
- 0–2s: original stylized empty editing timeline; on-screen “Another blank timeline?”
- 2–6s: three distinct storyboard cards appear: curiosity, proof, objection. No competitor assets.
- 6–10s: approved product cards turn into two hypothetical preview frames; no fake client logos.
- 10–12s: “Two original ads. Start with a creative audit.” CTA to approved contact route.
- Copy: “Explore a scoped $499 pilot: three proposed concepts, two 10–15s ads, one revision each. Terms apply.”
- QA focus: legible cards, truthful scope, no delivery claim before media readiness.

### E-commerce: “Show the detail”
- Insight/hypothesis: a close look at a genuine product detail can make a benefit tangible.
- 0–2s: extreme closeup of a licensed product detail with “Notice this?”
- 2–6s: original macro shot transitions to full product; approved factual feature caption.
- 6–10s: authorized demonstration of that feature in one real use case.
- 10–12s: pack shot and brand-approved CTA.
- Copy placeholders: `[approved feature]`, `[supported benefit]`, `[approved CTA]`. Do not render until replaced with cited claims.
- QA focus: product geometry/color fidelity, no synthetic proof, rights and required disclosures.

### High-ticket local service: “One clear next step”
- Insight/hypothesis: explaining the booking process may reduce uncertainty without promising outcomes.
- 0–2s: original illustration of an unanswered question, caption “Where do I start?”
- 2–6s: three simple steps from the actual approved service process.
- 6–10s: licensed location/team asset or original neutral illustration; no generated customer endorsement.
- 10–12s: factual consultation CTA with required qualifications/disclosure.
- Copy placeholders: `[verified process]`, `[service area]`, `[approved booking CTA]`.
- QA focus: no guaranteed results, truthful credentials/location, audio clarity, text safe area.

## Outreach draft — never authorized to send by this document

Subject: `An original concept for [business]`

`Hi [name], I saw [specific cited ad observation, without performance assumptions]. Three creative observations: [1], [2], [3]. One original hypothesis to test is [audience/mechanism]. I can share a short audit and storyboard. Our proposed pilot is $499 upfront for three concepts and two original 10–15s vertical ads with one revision each; delivery is targeted within 72 hours after verified payment and an approved complete brief with usable licensed assets. No performance guarantee. Would an audit be useful?`

Footer must identify the advertisement, truthful sender/business, valid postal address and immediate opt-out route. Exact recipients, subject, body, footer and effect are hashed for approval. Missing contact evidence or sender authentication means draft only. Follow up at most twice, at 3/7 business days in recipient locality, and cancel on reply, bounce or opt-out.

## Sales objection ledger

Private rows: `opportunity_id,observed_at,verbatim_or_summary,source,objection,reply_draft,evidence,next_action,owner`. Common categories to *classify*, not claimed observations: scope, rights, price, timing, quality, trust, provider/format. Never record an anticipated objection as actual feedback.

## First-customer fulfillment

1. Verify seller, provider business-model permission, invoice process and signed-off terms. Obtain buyer acceptance and licensed asset commitments.
2. Verify exactly $499 USD from provider evidence; one transaction creates one order. Never trust an agent payment summary.
3. Complete/sign off brief: product/audience/CTA/brand, supported claims, disclosures, licensed assets. Start deadline at later payment or approved complete brief. Record written customer agreement for pauses/extensions.
4. Propose three distinct mechanisms with timestamped storyboards; founder/customer approve exact selected concepts/claims.
5. Quote/reserve maximum media cost; only submit bounded jobs with stable operation IDs. Uncertainty stays reserved and requires reconciliation.
6. Review two MP4s: original/authorized assets, 9:16, 10–15s, hook, fidelity, supported claims, text/audio, CTA, export usability. Failed QA permits bounded recovery then a visible owner/deadline/blocker.
7. Founder approves first delivery; use private asset delivery and persist receipt with copy, rationale, versions and rights. Track one included revision per video and seven-calendar-day request window subject to approved terms.
8. If deadline is threatened, notify via approved channel and offer documented extension or refund review. Proposed refund: $499 for neither conforming/accepted ad, $249.50 for one; actual refund requires founder authorization and provider evidence.
9. Ask for acceptance and optional real campaign data. Record costs, fees, revisions, human time/refunds and cash contribution. No fabricated ROAS/testimonials. Obtain explicit consent for any future customer-asset reuse.
