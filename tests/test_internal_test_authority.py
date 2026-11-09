from copy import deepcopy
from datetime import timedelta

import pytest

from nixvert.worker import RuleViolation


def packet(clock):
    return {
        "purpose": "internal_test",
        "advertiser": "sample.example",
        "assets": [
            {
                "uri": "private://product.png",
                "sha256": "a" * 64,
                "license_evidence": "Owner authorized this original product photo",
                "customer_authorized": True,
            }
        ],
        "recipient_allowlist": ["controlled@example.com"],
        "provider": "fixture-real-provider",
        "model": "fixture-model",
        "request": {"prompt": "An original licensed product demonstration", "seconds": 10},
        "quote_reference": "fixture-quote-1",
        "max_cost_cents": 1000,
        "currency": "USD",
        "owner": "Lior",
        "expires_at": (clock[0] + timedelta(hours=1)).isoformat(),
    }


def approve(worker, token, clock, data):
    approval = worker.request_approval("internal_test", data, clock[0] + timedelta(hours=1))
    worker.approve(approval["id"], approval["digest"], "approved", token=token)
    return approval["id"]


def test_internal_test_requires_exact_authorization(worker, token, clock, db):
    data = packet(clock)
    approval = worker.request_approval("internal_test", data, clock[0] + timedelta(hours=1))
    with pytest.raises(RuleViolation, match="approval"):
        worker.authorize_internal_test(data, approval["id"])
    worker.approve(approval["id"], approval["digest"], "approved", token=token)
    grant = worker.authorize_internal_test(data, approval["id"])
    assert worker.authorize_internal_test(data, approval["id"]) == grant
    changed = deepcopy(data)
    changed["advertiser"] = "another.example"
    with pytest.raises(RuleViolation, match="approval"):
        worker.authorize_internal_test(changed, approval["id"])
    assert db.one("SELECT count(*) n FROM internal_tests")["n"] == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("recipient_allowlist", ["other@example.com"]),
        ("quote_reference", "fixture-quote-2"),
        (
            "assets",
            [
                {
                    "uri": "private://other.png",
                    "sha256": "b" * 64,
                    "license_evidence": "Another authorized photo fixture",
                    "customer_authorized": True,
                }
            ],
        ),
        ("request", {"prompt": "Changed provider request"}),
        ("model", "another-model"),
    ],
)
def test_changed_recipient_asset_or_quote_invalidates_grant(worker, token, clock, field, value):
    data = packet(clock)
    grant = worker.authorize_internal_test(data, approve(worker, token, clock, data))
    changed = {**data, field: value}
    with pytest.raises(RuleViolation, match="exact"):
        worker.reserve_generation(changed, internal_test_id=grant)
    assert worker.reserve_generation(data, internal_test_id=grant) == grant
    assert worker.reserve_generation(data, internal_test_id=grant) == grant
    assert worker.budget()["reserved_cents"] == 1000


def test_test_grant_cannot_activate_paid_customer(worker, token, clock, db):
    data = packet(clock)
    grant = worker.authorize_internal_test(data, approve(worker, token, clock, data))
    worker.reserve_generation(data, internal_test_id=grant)
    for table in ("orders", "payments", "offers", "outbox", "jobs"):
        assert db.one(f"SELECT count(*) n FROM {table}")["n"] == 0
    with pytest.raises(RuleViolation):
        worker.submit_generation(grant)
    assert worker.daily_status()["collected_live_revenue_cents"] == 0


def test_expired_paused_and_concurrent_internal_reservations(worker, token, clock):
    from concurrent.futures import ThreadPoolExecutor

    data = {**packet(clock), "max_cost_cents": 15000}
    grant = worker.authorize_internal_test(data, approve(worker, token, clock, data))
    other = {**data, "quote_reference": "different-quote"}
    second = worker.authorize_internal_test(other, approve(worker, token, clock, other))

    def reserve(item):
        try:
            return worker.reserve_generation(item[1], internal_test_id=item[0])
        except RuleViolation:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(reserve, [(grant, data), (second, other)]))
    assert sum(result is not None for result in results) == 1
    assert worker.budget()["reserved_cents"] == 15000
    worker.pause("generation", True, token=token)
    with pytest.raises(RuleViolation, match="paused"):
        worker.reserve_generation(data, internal_test_id=grant)
    worker.pause("generation", False, token=token)
    clock[0] += timedelta(hours=2)
    with pytest.raises(RuleViolation, match="expired|approval"):
        worker.reserve_generation(data, internal_test_id=grant)


class FixtureRealProvider:
    # No execute method: tests must never call a network provider.
    sandbox = False
    provider = "fixture-real-provider"


def ready_internal(worker, token, clock, data):
    from nixvert.worker import MEDIA_GATES, Worker

    live = Worker(
        worker.db,
        founder_token=token,
        effects=FixtureRealProvider(),
        mode="live",
        clock=lambda: clock[0],
        store=worker.store,
    )
    for name in MEDIA_GATES:
        live.set_gate(
            name,
            {"reference": "fixture account evidence", "simulated": False},
            clock[0] + timedelta(hours=1),
            token=token,
        )
    grant = worker.authorize_internal_test(data, approve(worker, token, clock, data))
    worker.reserve_generation(data, internal_test_id=grant)
    return live, grant


def test_internal_dispatch_consumes_grant_once_and_keeps_uncertain_reservation(
    worker, token, clock, db
):
    data = packet(clock)
    live, grant = ready_internal(worker, token, clock, data)
    with pytest.raises(RuleViolation, match="authenticated"):
        live.claim_internal_generation(grant, data, token="wrong")
    with pytest.raises(RuleViolation, match="real provider"):
        worker.claim_internal_generation(grant, data, token=token)
    claim = live.claim_internal_generation(grant, data, token=token)
    assert claim["operation_key"] == "internal-generation:" + grant
    assert claim["request"] == data["request"]
    # Lost response/restart: no second submission claim and no freed budget.
    with pytest.raises(RuleViolation, match="reconciliation"):
        live.claim_internal_generation(grant, data, token=token)
    assert db.one("SELECT state FROM internal_tests WHERE id=%s", (grant,))["state"] == "submitted"
    assert worker.budget()["reserved_cents"] == 1000


def receipt(live, grant, data, *, cents=650, state="succeeded"):
    from nixvert.models import InternalTestGrant
    from nixvert.providers import digest

    return {
        "operation_key": "internal-generation:" + grant,
        "provider": data["provider"],
        "model": data["model"],
        "request_digest": digest(InternalTestGrant.model_validate(data).model_dump(mode="json")),
        "provider_job_id": "fixture-job-1",
        "reference": "fixture-provider-billing-receipt-1",
        "simulated": False,
        "state": state,
        "actual_cents": cents,
    }


def test_live_cost_stays_real_with_sandbox_payment(worker, token, clock, db):
    from nixvert.sandbox import sandbox_order

    sandbox_order(worker, token, suffix="internal-cost")
    data = packet(clock)
    live, grant = ready_internal(worker, token, clock, data)
    live.claim_internal_generation(grant, data, token=token)
    unknown = receipt(live, grant, data, cents=None, state="uncertain")
    live.reconcile_internal_test(grant, unknown, token=token)
    assert worker.budget()["real_reserved_cents"] == 1000
    # Late bill must be recorded even after the permission to submit expires.
    clock[0] += timedelta(days=3)
    final = receipt(live, grant, data)
    live.reconcile_internal_test(grant, final, token=token)
    live.reconcile_internal_test(grant, final, token=token)
    budget = worker.budget()
    assert budget["real_confirmed_cents"] == 650
    assert budget["simulated_confirmed_cents"] == 0
    assert budget["reserved_cents"] == 0
    assert budget["available_cents"] == 24350
    status = worker.daily_status()
    assert status["collected_live_revenue_cents"] == 0
    assert status["internal_tests"] == [{"state": "succeeded", "n": 1}]
    assert status["budget"]["real_confirmed_cents"] == 650
    assert status["sandbox_revenue_cents"] == 49900
    assert db.one("SELECT count(*) n FROM payments")["n"] == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("simulated", True),
        ("actual_cents", None),
        ("actual_cents", -1),
        ("provider", "wrong"),
        ("model", "wrong"),
        ("operation_key", "wrong"),
        ("request_digest", "f" * 64),
    ],
)
def test_invalid_real_cost_receipt_keeps_reservation(worker, token, clock, field, value):
    from pydantic import ValidationError

    data = packet(clock)
    live, grant = ready_internal(worker, token, clock, data)
    live.claim_internal_generation(grant, data, token=token)
    bad = {**receipt(live, grant, data), field: value}
    with pytest.raises((RuleViolation, ValidationError)):
        live.reconcile_internal_test(grant, bad, token=token)
    assert worker.budget()["reserved_cents"] == 1000
    assert worker.budget()["confirmed_cents"] == 0


def test_over_quote_real_cost_is_recorded_and_pauses_generation(worker, token, clock, db):
    data = packet(clock)
    live, grant = ready_internal(worker, token, clock, data)
    live.claim_internal_generation(grant, data, token=token)
    final = receipt(live, grant, data, cents=26000, state="failed")
    live.reconcile_internal_test(grant, final, token=token)
    assert worker.budget()["real_confirmed_cents"] == 26000
    assert worker.budget()["available_cents"] == -1000
    assert db.one("SELECT value FROM settings WHERE key='pause_generation'")["value"] is True
    with pytest.raises(RuleViolation, match="reconciled"):
        live.reconcile_internal_test(grant, {**final, "actual_cents": 100}, token=token)


def test_cli_can_authorize_and_reserve_internal_test(
    worker, token, clock, db, monkeypatch, tmp_path, capsys
):
    import json

    from nixvert import cli

    data = packet(clock)
    approval_id = approve(worker, token, clock, data)
    path = tmp_path / "grant.json"
    path.write_text(json.dumps(data))
    monkeypatch.setattr(cli, "Database", lambda: db)
    monkeypatch.setattr(cli, "Worker", lambda *args, **kwargs: worker)
    monkeypatch.setattr("sys.argv", ["nixvert", "authorize-internal-test", str(path), approval_id])
    cli.main()
    grant = json.loads(capsys.readouterr().out)
    monkeypatch.setattr(
        "sys.argv", ["nixvert", "reserve-generation", str(path), "--internal-test-id", grant]
    )
    cli.main()
    assert json.loads(capsys.readouterr().out) == grant
    assert worker.budget()["reserved_cents"] == 1000


def test_same_real_provider_job_cannot_be_billed_to_two_grants(worker, token, clock):
    data = packet(clock)
    live, grant = ready_internal(worker, token, clock, data)
    live.claim_internal_generation(grant, data, token=token)
    live.reconcile_internal_test(grant, receipt(live, grant, data), token=token)
    another = {**data, "quote_reference": "second-quote"}
    _, second = ready_internal(worker, token, clock, another)
    live.claim_internal_generation(second, another, token=token)
    with pytest.raises(RuleViolation, match="another test"):
        live.reconcile_internal_test(second, receipt(live, second, another), token=token)
    assert worker.budget()["real_confirmed_cents"] == 650
    assert worker.budget()["real_reserved_cents"] == 1000


def test_only_unsubmitted_internal_reservations_can_be_released_after_expiry(worker, token, clock):
    data = packet(clock)
    live, grant = ready_internal(worker, token, clock, data)
    live.claim_internal_generation(grant, data, token=token)
    other = {**data, "quote_reference": "release-quote"}
    second = worker.authorize_internal_test(other, approve(worker, token, clock, other))
    worker.reserve_generation(other, internal_test_id=second)
    clock[0] += timedelta(days=3)
    with pytest.raises(RuleViolation, match="reconciliation"):
        worker.release_internal_test(grant, token=token)
    with pytest.raises(RuleViolation, match="authenticated"):
        worker.release_internal_test(second, token="wrong")
    worker.release_internal_test(second, token=token)
    worker.release_internal_test(second, token=token)
    assert worker.budget()["real_reserved_cents"] == 1000
    with pytest.raises(RuleViolation):
        worker.reserve_generation(other, internal_test_id=second)


def test_sandbox_mode_cannot_claim_real_provider_even_with_real_gates(worker, token, clock):
    from nixvert.worker import Worker

    data = packet(clock)
    _, grant = ready_internal(worker, token, clock, data)
    mixed = Worker(
        worker.db,
        founder_token=token,
        effects=FixtureRealProvider(),
        mode="sandbox",
        clock=lambda: clock[0],
        store=worker.store,
    )
    with pytest.raises(RuleViolation, match="live mode"):
        mixed.claim_internal_generation(grant, data, token=token)
    assert worker.budget()["real_reserved_cents"] == 1000


@pytest.mark.parametrize("gate_state", ["missing", "expired", "simulated"])
def test_internal_claim_requires_current_real_media_gates(worker, token, clock, db, gate_state):
    from nixvert.worker import MEDIA_GATES

    data = packet(clock)
    live, grant = ready_internal(worker, token, clock, data)
    with db.transaction() as conn:
        if gate_state == "missing":
            conn.execute("DELETE FROM gates WHERE name=%s", (MEDIA_GATES[0],))
        elif gate_state == "expired":
            conn.execute("UPDATE gates SET expires_at=%s", (clock[0] - timedelta(seconds=1),))
        else:
            conn.execute("UPDATE gates SET evidence='{" + '"simulated":true' + "}'")
    with pytest.raises(RuleViolation, match="gate|readiness"):
        live.claim_internal_generation(grant, data, token=token)
    assert worker.budget()["real_reserved_cents"] == 1000


def test_concurrent_internal_claim_has_one_winner(worker, token, clock):
    from concurrent.futures import ThreadPoolExecutor

    data = packet(clock)
    live, grant = ready_internal(worker, token, clock, data)

    def claim(_):
        try:
            return live.claim_internal_generation(grant, data, token=token)
        except RuleViolation:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(claim, [1, 2]))
    assert sum(result is not None for result in results) == 1
    assert worker.budget()["real_reserved_cents"] == 1000


def test_expired_internal_grant_cannot_be_claimed(worker, token, clock):
    data = packet(clock)
    live, grant = ready_internal(worker, token, clock, data)
    clock[0] += timedelta(hours=2)
    with pytest.raises(RuleViolation, match="approval|expired"):
        live.claim_internal_generation(grant, data, token=token)
    assert worker.budget()["real_reserved_cents"] == 1000
