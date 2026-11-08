"""One permitted full simulated seam. Contains no real prospect/customer assets."""

from datetime import timedelta

from .models import (
    RUBRIC,
    Audit,
    CreativeBrief,
    CreativeConcept,
    CreativeQA,
    GenerationRequest,
    Offer,
    OutreachDraft,
    Prospect,
    now,
)
from .providers import canonical
from .worker import COMMERCIAL_GATES, EMAIL_GATES


def record(clock, owner="sandbox-operator"):
    stamp = clock()
    return {
        "source": "https://example.invalid/synthetic-fixture",
        "observed_at": stamp,
        "owner": owner,
        "next_action_at": stamp + timedelta(hours=1),
        "deadline_at": stamp + timedelta(days=1),
    }


def approved(worker, effect, payload, token):
    approval = worker.request_approval(effect, payload, worker.clock() + timedelta(hours=24))
    worker.approve(approval["id"], approval["digest"], "approved", token=token)
    return approval["id"]


def sandbox_order(worker, token, *, suffix="smoke", price=500):
    for gate in COMMERCIAL_GATES + EMAIL_GATES:
        worker.set_gate(
            gate,
            {"reference": "simulated test fixture, not live readiness", "simulated": True},
            worker.clock() + timedelta(days=1),
            token=token,
        )
    base = record(worker.clock)
    prospect = Prospect(
        **base,
        business_key=suffix + ".example.invalid",
        business_name="SIMULATED " + suffix,
        contact=suffix + "@example.invalid",
        contact_source="https://example.invalid/contact",
        legitimate_business_contact=True,
        recipient_timezone="UTC",
        cohort="dtc-ecommerce",
        ad_observation="Synthetic active-ad observation for control-flow tests only",
        active_advertiser=True,
        segment_fit=True,
        creative_opportunity=True,
        decision_maker_reachable=True,
        recurring_need=True,
    )
    lead = worker.add_prospect(prospect)
    worker.transition_opportunity(lead["opportunity_id"], "qualified")
    worker.record_audit(
        Audit(
            **base,
            prospect_id=lead["prospect_id"],
            observations=[
                "simulated observation 1",
                "simulated observation 2",
                "simulated observation 3",
            ],
            creative_hypothesis="An original hypothetical hook may clarify the fictional product",
            evidence=["synthetic fixture only"],
        )
    )
    draft = OutreachDraft(
        prospect_id=lead["prospect_id"],
        subject="SIMULATED original concept",
        body="Synthetic audit and a $499 pilot proposal; never transmitted externally.",
        sender="sandbox@example.invalid",
        postal_address="SIMULATED address, no real commercial sender",
        advertisement_disclosure="Advertisement",
        opt_out="Reply stop to opt out immediately",
    )
    batch = worker.create_outreach_batch([draft], worker.clock() + timedelta(hours=24))
    worker.approve(batch["approval"]["id"], batch["approval"]["digest"], "approved", token=token)
    outbound = worker.send_approved(batch["batch_id"])[0]
    worker.dispatch(outbound)
    worker.record_reply(lead["prospect_id"], "simulated interested reply receipt")
    worker.transition_opportunity(lead["opportunity_id"], "proposal_sent")
    offer = Offer(
        **base,
        opportunity_id=lead["opportunity_id"],
        terms_version="sandbox-v1",
        terms_url="https://example.invalid/terms",
        buyer_acceptance_evidence="simulated customer accepted exact test terms",
        accepted_at=worker.clock() - timedelta(seconds=1),
    )
    offer_id = worker.accept_offer(
        offer, approved(worker, "offer", offer.model_dump(mode="json"), token)
    )
    payment = {
        "provider": "sandbox",
        "tx_id": "test-" + suffix,
        "event_id": "event-" + suffix,
        "offer_id": offer_id,
        "amount_cents": 49900,
        "currency": "USD",
        "status": "settled",
        "occurred_at": now().isoformat(),
    }
    raw = canonical(payment).encode()
    order_id = worker.record_verified_payment(raw, worker.payment.sign(raw))
    media = worker.store.put(b"owned synthetic test asset, not customer media")
    brief = CreativeBrief(
        **base,
        order_id=order_id,
        product="Fictional test product",
        audience="Fictional test audience",
        desired_action="View details",
        brand_guidelines="Neutral original test graphics",
        approved_claims={"feature": "fictional fixture, no real product claim"},
        mandatory_disclosures=["Synthetic internal demonstration"],
        assets=[
            {
                "uri": "private:" + media["key"],
                "sha256": media["sha256"],
                "license_evidence": "self-authored synthetic test bytes",
                "customer_authorized": True,
            }
        ],
        customer_signoff_evidence="simulated complete approved brief signoff",
    )
    worker.approve_brief(brief, approved(worker, "brief", brief.model_dump(mode="json"), token))
    concepts = [
        CreativeConcept(
            **base,
            order_id=order_id,
            mechanism=m,
            hook="What is this?",
            consumer_insight="Fictional product curiosity",
            product_integration="Show authorized test graphic",
            cta="View details",
            hypothesis="A hypothetical mechanism may improve attention, not a proven result",
            beats=[
                {"start": 0, "end": 2, "visual": "test question", "text": "What is this?"},
                {"start": 2, "end": 12, "visual": "test answer", "text": "View details"},
            ],
            claim_keys=["feature"],
            original=True,
        )
        for m in ("curiosity", "contrast", "objection")
    ]
    payload = {"order_id": order_id, "concepts": [c.model_dump(mode="json") for c in concepts]}
    worker.approve_concepts(order_id, concepts, approved(worker, "concepts", payload, token))
    return {
        "order_id": order_id,
        "lead": lead,
        "draft": draft,
        "payment_raw": raw,
        "media": media,
        "base": base,
        "outbound": outbound,
    }


def sandbox_smoke(worker, token, suffix):
    seam = sandbox_order(worker, token, suffix=suffix)
    order_id = seam["order_id"]
    for slot in (1, 2):
        request = GenerationRequest(
            **seam["base"],
            order_id=order_id,
            slot=slot,
            provider="sandbox",
            model="simulated-not-video",
            concept_index=slot - 1,
            max_cost_cents=500,
            input_asset_hashes=[seam["media"]["sha256"]],
            prompt="Synthetic test storyboard; no actual generation",
        )
        job = worker.reserve_generation(request)
        effect = worker.submit_generation(job)
        worker.dispatch(effect)
    assets = worker.db.all("SELECT * FROM assets WHERE order_id=%s ORDER BY slot", (order_id,))
    for asset in assets:
        worker.qa_asset(
            asset["id"],
            CreativeQA(
                width=1080,
                height=1920,
                duration_seconds=12,
                mime_type="video/mp4",
                claims_supported=True,
                rights_verified=True,
                no_material_defect=True,
                text_legible=True,
                audio_intelligible=True,
                rubric_reasons={
                    r: "Simulated rubric pass to test state transitions; no actual video"
                    for r in RUBRIC
                },
                inspector="sandbox-fixture",
                evidence="synthetic metadata; does not validate a real MP4",
            ),
        )
    payload = worker.delivery_payload(
        order_id, "Synthetic captions/copy", "Synthetic concept rationale"
    )
    delivery = worker.deliver_order(payload, approved(worker, "delivery", payload, token))
    receipt = worker.dispatch(delivery)
    worker.record_acceptance(order_id, [1, 2], "simulated customer accepts both fixture assets")
    economics = worker.feedback(
        order_id,
        "synthetic acceptance; no campaign data",
        human_minutes=15,
        hourly_rate_cents=2000,
        payment_fee_cents=1500,
    )
    return {
        "mode": "sandbox",
        "real_video_smoke": False,
        "order_id": order_id,
        "outbound_receipt": worker.db.one(
            "SELECT receipt FROM outbox WHERE id=%s", (seam["outbound"],)
        )["receipt"],
        "delivery_receipt": receipt,
        "budget": worker.budget(),
        "economics": economics,
        "live_readiness": worker.readiness(),
    }
