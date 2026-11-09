import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from psycopg.errors import RaiseException, UniqueViolation
from pydantic import ValidationError

from nixvert.models import (
    RUBRIC,
    Audit,
    CreativeQA,
    GenerationRequest,
    OutreachDraft,
    Prospect,
)
from nixvert.providers import SandboxEffects, canonical
from nixvert.sandbox import approved, record, sandbox_order, sandbox_smoke
from nixvert.worker import EMAIL_GATES, RuleViolation, SimulatedCrash


def lead(worker, suffix="lead"):
    base = record(worker.clock)
    p = Prospect(
        **base,
        business_key="https://www." + suffix + ".example.invalid/",
        business_name="Synthetic test",
        contact=suffix + "@example.invalid",
        contact_source="https://example.invalid/contact",
        legitimate_business_contact=True,
        recipient_timezone="UTC",
        cohort="performance-agencies",
        ad_observation="Observed synthetic active advertiser fixture",
        active_advertiser=True,
        segment_fit=True,
        creative_opportunity=True,
        decision_maker_reachable=True,
        recurring_need=True,
    )
    result = worker.add_prospect(p)
    return p, result


def audited(worker, suffix="lead"):
    p, result = lead(worker, suffix)
    worker.transition_opportunity(result["opportunity_id"], "qualified")
    worker.record_audit(
        Audit(
            **record(worker.clock),
            prospect_id=result["prospect_id"],
            observations=["one", "two", "three"],
            creative_hypothesis="Original hypothesis, not a result claim",
            evidence=["https://example.invalid/test"],
        )
    )
    draft = OutreachDraft(
        prospect_id=result["prospect_id"],
        subject="Synthetic audit",
        body="A simulated original creative hypothesis for $499.",
        sender="test@example.invalid",
        postal_address="Synthetic Test Address 12345",
        advertisement_disclosure="Advertisement",
        opt_out="Reply STOP to stop all future promotional messages",
    )
    return p, result, draft


def gates(worker, token):
    for gate in EMAIL_GATES:
        worker.set_gate(
            gate,
            {"reference": "synthetic test evidence", "simulated": True},
            worker.clock() + timedelta(days=2),
            token=token,
        )


def batch(worker, token, draft, approve=True):
    gates(worker, token)
    b = worker.create_outreach_batch([draft], worker.clock() + timedelta(hours=24))
    if approve:
        worker.approve(b["approval"]["id"], b["approval"]["digest"], "approved", token=token)
    return b


def request(worker, seam, slot=1, cost=1000):
    return GenerationRequest(
        **record(worker.clock),
        order_id=seam["order_id"],
        slot=slot,
        provider="sandbox",
        model="fake",
        concept_index=slot - 1,
        max_cost_cents=cost,
        input_asset_hashes=[seam["media"]["sha256"]],
        prompt="Synthetic original authorized storyboard",
    )


def qa(**overrides):
    values = dict(
        width=1080,
        height=1920,
        duration_seconds=12,
        mime_type="video/mp4",
        claims_supported=True,
        rights_verified=True,
        no_material_defect=True,
        text_legible=True,
        audio_intelligible=True,
        rubric_reasons={r: "Synthetic test reason" for r in RUBRIC},
        inspector="test",
        evidence="Synthetic QA fixture evidence",
    )
    return CreativeQA(**(values | overrides))


def test_full_seam_real_postgres(worker, token):
    result = sandbox_smoke(worker, token, "full")
    assert result["real_video_smoke"] is False
    assert result["budget"]["confirmed_cents"] == 1000
    assert result["budget"]["reserved_cents"] == 0
    assert (
        worker.db.one("SELECT state FROM orders WHERE id=%s", (result["order_id"],))["state"]
        == "closed"
    )
    assert result["economics"]["learning_basis"] == "acceptance only"
    assert result["live_readiness"]["payment"] == "blocked"
    assert worker.daily_status()["collected_live_revenue_cents"] == 0


def test_invalid_transition_duplicates_missing_evidence(worker):
    p, result = lead(worker)
    with pytest.raises(RuleViolation):
        worker.transition_opportunity(result["opportunity_id"], "converted")
    with pytest.raises(UniqueViolation):
        worker.add_prospect(p)
    with pytest.raises(ValidationError):
        Prospect.model_validate(p.model_dump() | {"ad_observation": ""})
    with pytest.raises(ValidationError):
        Prospect.model_validate(p.model_dump() | {"observed_at": "2026-11-05T10:00:00"})
    with pytest.raises(RuleViolation):
        worker.add_prospect(
            p.model_copy(
                update={
                    "business_key": "new.invalid",
                    "contact": "new@example.invalid",
                    "observed_at": worker.clock() - timedelta(days=31),
                }
            )
        )


def test_approval_authentication_edit_and_expiry(worker, token, clock):
    _, _, draft = audited(worker)
    b = batch(worker, token, draft, approve=False)
    with pytest.raises(RuleViolation):
        worker.send_approved(b["batch_id"])
    with pytest.raises(RuleViolation):
        worker.approve(
            b["approval"]["id"], b["approval"]["digest"], "approved", token="agent-self-authorized"
        )
    with pytest.raises(RuleViolation):
        worker.approve(b["approval"]["id"], "wrong-digest", "approved", token=token)
    worker.approve(b["approval"]["id"], b["approval"]["digest"], "approved", token=token)
    effect = worker.send_approved(b["batch_id"])[0]
    new = worker.edit_outreach_batch(
        b["batch_id"],
        [draft.model_copy(update={"subject": "Edited exact subject"})],
        worker.clock() + timedelta(hours=24),
    )
    with pytest.raises(RuleViolation):
        worker.send_approved(b["batch_id"])
    with pytest.raises(RuleViolation):
        worker.dispatch(effect)
    assert worker.db.one("SELECT count(*) n FROM sandbox_provider_effects")["n"] == 0
    worker.approve(new["approval"]["id"], new["approval"]["digest"], "approved", token=token)
    effect2 = worker.send_approved(new["batch_id"])[0]
    clock[0] += timedelta(days=2)
    with pytest.raises(RuleViolation):
        worker.dispatch(effect2)


def test_crash_restart_reconciles_one_external_message(worker, token, clock):
    _, _, draft = audited(worker)
    b = batch(worker, token, draft)
    effect = worker.send_approved(b["batch_id"])[0]
    with pytest.raises(SimulatedCrash):
        worker.dispatch(effect, crash_after_effect=True)
    with pytest.raises(RuleViolation):
        worker.dispatch(effect)
    clock[0] += timedelta(minutes=6)
    assert worker.watchdog()["stale_submissions"] == 1
    assert worker.db.one("SELECT state FROM outbox WHERE id=%s", (effect,))["state"] == "uncertain"
    worker.reconcile(effect)
    worker.reconcile(effect)
    worker.dispatch(effect)
    assert worker.db.one("SELECT count(*) n FROM sandbox_provider_effects")["n"] == 1
    assert (
        worker.db.one("SELECT count(*) n FROM events WHERE operation_id LIKE 'receipt:email:%'")[
            "n"
        ]
        == 1
    )


def test_timeout_quarantines_and_missing_receipt_never_retries(worker, token):
    _, _, draft = audited(worker)
    b = batch(worker, token, draft)
    effect = worker.send_approved(b["batch_id"])[0]

    class TimeoutProvider(SandboxEffects):
        def execute(self, *args):
            raise TimeoutError("simulated network loss")

    worker.effects = TimeoutProvider(worker.db)
    with pytest.raises(RuleViolation):
        worker.dispatch(effect)
    with pytest.raises(RuleViolation):
        worker.reconcile(effect)
    with pytest.raises(RuleViolation):
        worker.dispatch(effect)
    assert worker.db.one("SELECT count(*) n FROM sandbox_provider_effects")["n"] == 0


def test_optout_is_global_and_cancels_followups(worker, token):
    seam = sandbox_order(worker, token, suffix="optout")
    worker.suppress_contact(" OPTOUT@EXAMPLE.INVALID ", "customer opt-out")
    assert worker.db.one("SELECT count(*) n FROM suppressions")["n"] == 1
    with pytest.raises(RuleViolation):
        worker.create_outreach_batch(
            [seam["draft"].model_copy(update={"attempt": 1})], worker.clock() + timedelta(hours=24)
        )
    p, _ = lead(worker, "unrelated")
    with pytest.raises(RuleViolation):
        worker.add_prospect(
            p.model_copy(
                update={"business_key": "other.invalid", "contact": "optout@example.invalid"}
            )
        )


def test_followup_cadence_reply_and_two_attempt_bound(worker, token, clock):
    _, leadrow, draft = audited(worker)
    b = batch(worker, token, draft)
    worker.dispatch(worker.send_approved(b["batch_id"])[0])
    follow = batch(worker, token, draft.model_copy(update={"attempt": 1}))
    message = follow["payload"]["messages"][0]
    # Thursday + three business days => Tuesday at 10 UTC.
    assert message["due_at"] == "2026-11-10T10:00:00+00:00"
    effect = worker.send_approved(follow["batch_id"])[0]
    with pytest.raises(RuleViolation):
        worker.dispatch(effect)
    worker.record_reply(leadrow["prospect_id"], "verified test interested reply")
    assert worker.db.one("SELECT state FROM outbox WHERE id=%s", (effect,))["state"] == "cancelled"
    with pytest.raises(RuleViolation):
        batch(worker, token, draft.model_copy(update={"attempt": 2}))
    with pytest.raises(ValidationError):
        OutreachDraft.model_validate(draft.model_dump() | {"attempt": 3})


def test_forged_replayed_and_conflicting_payment(worker, token):
    seam = sandbox_order(worker, token, suffix="payment")
    raw = seam["payment_raw"]
    sig = worker.payment.sign(raw)
    assert worker.record_verified_payment(raw, sig) == seam["order_id"]
    with pytest.raises(ValueError):
        worker.record_verified_payment(raw, "forged")
    forged = json.loads(raw)
    forged["amount_cents"] = 1
    bad = canonical(forged).encode()
    with pytest.raises(ValidationError):
        worker.record_verified_payment(bad, worker.payment.sign(bad))
    forged = json.loads(raw)
    forged["event_id"] = "different-event"
    bad = canonical(forged).encode()
    with pytest.raises(RuleViolation):
        worker.record_verified_payment(bad, worker.payment.sign(bad))
    assert worker.db.one("SELECT count(*) n FROM payments")["n"] == 1
    assert worker.db.one("SELECT count(*) n FROM orders")["n"] == 1


def test_atomic_budget_cap_concurrency_release_and_confirm(worker, token):
    seam = sandbox_order(worker, token, suffix="budget")

    def reserve(slot):
        try:
            return worker.reserve_generation(request(worker, seam, slot, 15000))
        except RuleViolation:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = list(pool.map(reserve, [1, 2]))
    assert len([j for j in jobs if j]) == 1
    assert worker.budget() == {
        "cap_cents": 25000,
        "confirmed_cents": 0,
        "reserved_cents": 15000,
        "available_cents": 10000,
        "real_confirmed_cents": 0,
        "real_reserved_cents": 0,
        "simulated_confirmed_cents": 0,
        "simulated_reserved_cents": 15000,
    }
    job = next(j for j in jobs if j)
    worker.release_generation(job, token=token)
    assert worker.budget()["available_cents"] == 25000
    second = worker.reserve_generation(request(worker, seam, 2 if jobs[0] else 1, 20000))
    effect = worker.submit_generation(second)
    with pytest.raises(SimulatedCrash):
        worker.dispatch(effect, crash_after_effect=True)
    assert worker.budget()["reserved_cents"] == 20000
    with pytest.raises(RuleViolation):
        worker.release_generation(second, token=token)
    worker.reconcile(effect)
    worker.reconcile(effect)
    assert worker.budget()["confirmed_cents"] == 20000
    assert worker.budget()["reserved_cents"] == 0


def test_media_scope_rights_qa_bounded_recovery(worker, token):
    seam = sandbox_order(worker, token, suffix="qa")
    bad = request(worker, seam).model_copy(update={"input_asset_hashes": ["a" * 64]})
    with pytest.raises(RuleViolation):
        worker.reserve_generation(bad)
    with pytest.raises(ValidationError):
        GenerationRequest.model_validate(request(worker, seam).model_dump() | {"slot": 3})
    job = worker.reserve_generation(request(worker, seam))
    worker.dispatch(worker.submit_generation(job))
    asset = worker.db.one("SELECT * FROM assets WHERE job_id=%s", (job,))
    with pytest.raises(RuleViolation):
        worker.delivery_payload(seam["order_id"], "copy", "rationale")
    assert not worker.qa_asset(asset["id"], qa(width=1920, height=1080))
    assert not worker.qa_asset(asset["id"], qa(no_material_defect=False))
    with pytest.raises(RuleViolation):
        worker.qa_asset(asset["id"], qa())
    order = worker.db.one("SELECT * FROM orders WHERE id=%s", (seam["order_id"],))
    assert order["state"] == "blocked"
    assert order["data"]["blocker"]["recovery_action"]


def test_kill_switches_database_failure_and_live_disabled(worker, token):
    _, _, draft = audited(worker)
    b = batch(worker, token, draft)
    effect = worker.send_approved(b["batch_id"])[0]
    worker.pause("outbound", True, token=token)
    with pytest.raises(RuleViolation):
        worker.dispatch(effect)
    worker.pause("outbound", False, token=token)
    worker.mode = "live"
    with pytest.raises(RuleViolation):
        worker.dispatch(effect)
    worker.mode = "sandbox"
    original = worker.db.dsn
    worker.db.dsn = "postgresql://invalid:invalid@127.0.0.1:1/invalid?connect_timeout=1"
    assert worker.health()["effects"] == "halted"
    with pytest.raises(Exception):
        worker.dispatch(effect)
    worker.db.dsn = original
    assert worker.db.one("SELECT count(*) n FROM sandbox_provider_effects")["n"] == 0


def test_events_immutable_and_no_fabricated_results(worker, token):
    result = sandbox_smoke(worker, token, "learning")
    with worker.db.transaction() as conn:
        with pytest.raises(RaiseException):
            conn.execute("UPDATE events SET kind='agent-edited'")
    with pytest.raises(RuleViolation):
        worker.feedback(result["order_id"], "test", result_data={"ROAS": 99})
    assert worker.daily_status()["sandbox_revenue_cents"] == 49900


def test_revision_window_and_refund_partial_scope(worker, token, clock):
    result = sandbox_smoke(worker, token, "revision")
    # A closed, fully accepted order has no quality-based proposed refund.
    assert worker.refund_review(result["order_id"], token=token)["proposed_cents"] == 0
    with pytest.raises(RuleViolation):
        worker.request_revision(result["order_id"], 1, "new product request is not in scope")


def test_20_per_day_cap_counts_inflight_sends(worker, token):
    drafts = [audited(worker, "daily-" + str(i))[2] for i in range(21)]
    gates(worker, token)
    first = worker.create_outreach_batch(drafts[:20], worker.clock() + timedelta(hours=24))
    worker.approve(first["approval"]["id"], first["approval"]["digest"], "approved", token=token)
    effects = worker.send_approved(first["batch_id"])
    second = batch(worker, token, drafts[20])
    extra = worker.send_approved(second["batch_id"])[0]
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(worker.dispatch, effects))
    with pytest.raises(RuleViolation, match="daily new outbound cap"):
        worker.dispatch(extra)
    assert worker.db.one("SELECT count(*) n FROM sandbox_provider_effects")["n"] == 20


def test_concurrent_repeated_payment_and_render_yield_one_effect(worker, token):
    seam = sandbox_order(worker, token, suffix="concurrent")
    raw = seam["payment_raw"]
    signature = worker.payment.sign(raw)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: worker.record_verified_payment(raw, signature), range(3)))
    assert set(results) == {seam["order_id"]}
    job = worker.reserve_generation(request(worker, seam))
    effect = worker.submit_generation(job)

    def dispatch(_):
        try:
            return worker.dispatch(effect)
        except RuleViolation:
            return None

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(dispatch, range(3)))
    assert (
        worker.db.one("SELECT count(*) n FROM sandbox_provider_effects WHERE kind='generation'")[
            "n"
        ]
        == 1
    )
    assert worker.budget()["confirmed_cents"] == 1000


def test_two_followups_can_complete_only_on_default_business_cadence(worker, token, clock):
    _, leadrow, draft = audited(worker, "cadence")
    first = batch(worker, token, draft)
    worker.dispatch(worker.send_approved(first["batch_id"])[0])
    clock[0] += timedelta(days=5)  # Tuesday Nov10
    follow = batch(worker, token, draft.model_copy(update={"attempt": 1}))
    worker.dispatch(worker.send_approved(follow["batch_id"])[0])
    clock[0] += timedelta(days=6)  # Monday Nov16
    follow2 = batch(worker, token, draft.model_copy(update={"attempt": 2}))
    assert follow2["payload"]["messages"][0]["due_at"] == "2026-11-16T10:00:00+00:00"
    effects = worker.send_approved(follow2["batch_id"])
    worker.dispatch(effects[0])
    worker.dispatch(effects[0])
    assert (
        worker.db.one("SELECT count(*) n FROM sandbox_provider_effects WHERE kind='email'")["n"]
        == 3
    )


def test_included_revision_rerender_retains_prior_spend_and_original_window(worker, token, clock):
    seam = sandbox_order(worker, token, suffix="repair")
    requests = []
    for slot in (1, 2):
        req = request(worker, seam, slot, 500)
        requests.append(req)
        job = worker.reserve_generation(req)
        worker.dispatch(worker.submit_generation(job))
    assets = worker.db.all(
        "SELECT * FROM assets WHERE order_id=%s ORDER BY slot", (seam["order_id"],)
    )
    for a in assets:
        worker.qa_asset(a["id"], qa())
    payload = worker.delivery_payload(seam["order_id"], "captions", "rationale")
    worker.dispatch(worker.deliver_order(payload, approved(worker, "delivery", payload, token)))
    original = worker.db.one("SELECT delivered_at FROM orders WHERE id=%s", (seam["order_id"],))[
        "delivered_at"
    ]
    worker.request_revision(seam["order_id"], 1, "Customer requests in-concept copy repair")
    with pytest.raises(RuleViolation):
        worker.request_revision(
            seam["order_id"], 1, "Another revision cannot bypass included limit"
        )
    changed = requests[0].model_copy(
        update={"prompt": "Synthetic approved in-concept revised copy", "max_cost_cents": 700}
    )
    job = worker.db.one("SELECT * FROM jobs WHERE order_id=%s AND slot=1", (seam["order_id"],))
    revision_payload = {
        "job_id": job["id"],
        "request": changed.model_dump(mode="json"),
        "revision": 1,
    }
    worker.revise_generation(
        job["id"], changed, approved(worker, "generation_revision", revision_payload, token)
    )
    assert worker.budget()["confirmed_cents"] == 1000
    assert worker.budget()["reserved_cents"] == 700
    worker.dispatch(worker.submit_generation(job["id"]))
    assert worker.budget()["confirmed_cents"] == 1700
    worker.qa_asset(assets[0]["id"], qa())
    clock[0] += timedelta(days=1)
    payload = worker.delivery_payload(seam["order_id"], "revised captions", "rationale")
    worker.dispatch(worker.deliver_order(payload, approved(worker, "delivery", payload, token)))
    assert (
        worker.db.one("SELECT delivered_at FROM orders WHERE id=%s", (seam["order_id"],))[
            "delivered_at"
        ]
        == original
    )
    clock[0] += timedelta(days=7)
    with pytest.raises(RuleViolation):
        worker.request_revision(seam["order_id"], 2, "Late request must require new consent/quote")
    worker.record_acceptance(
        seam["order_id"], [1], "Customer explicitly accepts first conforming video"
    )
    assert worker.refund_review(seam["order_id"], token=token)["proposed_cents"] == 24950


def test_released_unsubmitted_slot_can_be_reserved_again(worker, token):
    seam = sandbox_order(worker, token, suffix="release-recovery")
    proposal = request(worker, seam, 1, 1000)
    job = worker.reserve_generation(proposal)
    effect = worker.submit_generation(job)
    worker.release_generation(job, token=token)
    assert worker.budget()["available_cents"] == 25000
    assert worker.reserve_generation(proposal) == job
    assert worker.budget()["reserved_cents"] == 1000
    assert worker.submit_generation(job) == effect
    worker.dispatch(effect)
    assert worker.budget()["confirmed_cents"] == 1000
    assert worker.budget()["reserved_cents"] == 0


def test_model_instances_cannot_bypass_normalization_or_rights(worker, token):
    p, _ = lead(worker, "normalization")
    mixed = p.model_copy(
        update={"business_key": "different.invalid", "contact": "MIXED@EXAMPLE.INVALID"}
    )
    worker.add_prospect(mixed)
    worker.suppress_contact(" MIXED@EXAMPLE.INVALID ", "customer requested opt out")
    assert worker.db.one("SELECT contact FROM suppressions WHERE contact='mixed@example.invalid'")
    with pytest.raises(RuleViolation):
        worker.add_prospect(
            p.model_copy(
                update={"business_key": "third.invalid", "contact": "MiXeD@Example.Invalid"}
            )
        )
    with pytest.raises(ValidationError):
        worker.add_prospect(
            p.model_copy(
                update={
                    "business_key": "fourth.invalid",
                    "contact": "another@example.invalid",
                    "legitimate_business_contact": False,
                }
            )
        )


def test_missing_media_blocks_delivery_and_business_urls_deduplicate(worker, token):
    result = sandbox_smoke(worker, token, "private-store")
    asset = worker.db.one("SELECT * FROM assets WHERE order_id=%s LIMIT 1", (result["order_id"],))
    worker.store.delete(asset["data"]["provider_receipt"]["asset"]["sha256"])
    with pytest.raises(RuleViolation, match="private delivery asset missing"):
        worker.delivery_payload(result["order_id"], "copy", "rationale")
    p, _ = lead(worker, "canonical")
    with pytest.raises(UniqueViolation):
        worker.add_prospect(
            p.model_copy(
                update={
                    "business_key": "https://www.canonical.example.invalid/shop?tracking=1",
                    "contact": "other-contact@example.invalid",
                }
            )
        )


def test_returning_buyer_has_separate_approved_sales_cycle(worker, token):
    result = sandbox_smoke(worker, token, "returning")
    repeat = worker.repeat_opportunity(
        result["order_id"], "Actual simulated inbound buyer request for another batch"
    )
    assert (
        worker.db.one("SELECT state FROM opportunities WHERE id=%s", (repeat,))["state"]
        == "replied"
    )
    worker.transition_opportunity(repeat, "proposal_sent")
    assert worker.db.one("SELECT count(*) n FROM opportunities")["n"] == 2
    assert worker.db.one("SELECT count(*) n FROM payments")["n"] == 1
    with pytest.raises(UniqueViolation):
        worker.repeat_opportunity(
            result["order_id"], "A duplicate active repeat cycle must be rejected"
        )
    pattern = record(worker.clock) | dict(
        mechanism="curiosity",
        applicability="original product reveal",
        contraindications="unsupported factual claims",
        provenance="synthetic acceptance fixture",
        confidence="customer-acceptance",
        rights_notes="owned test material; no customer reuse",
        evidence=["Synthetic customer accepted output, not campaign performance"],
    )
    assert worker.save_research_record("CreativePattern", pattern)
    with pytest.raises(RuleViolation):
        worker.save_research_record("PaymentEvidence", {})
