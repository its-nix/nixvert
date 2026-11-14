from datetime import timedelta

import pytest

from nixvert.business_email import reference
from nixvert.controlled_mail import ControlledMailTests
from nixvert.worker import RuleViolation


def packet(clock):
    return {
        "purpose": "controlled_mail_test",
        "provider": "hostinger-mail",
        "mailbox_id": "ACtest",
        "sender": "Lior at Nixvert <lior@example.invalid>",
        "recipient": "controlled@example.invalid",
        "operation_key": "controlled-mail-one",
        "subject": "Controlled test",
        "body": "A controlled test message, not prospect outreach.\n"
        + reference("controlled-mail-one"),
        "owner": "founder",
        "expires_at": (clock[0] + timedelta(hours=1)).isoformat(),
    }


def runner(worker, tmp_path, transport):
    key = tmp_path / "mail-token"
    key.write_text("test-secret")
    key.chmod(0o600)
    return ControlledMailTests(
        worker,
        token_file=key,
        state_dir=tmp_path / "mail-state",
        controlled_sender="Lior at Nixvert <lior@example.invalid>",
        controlled_recipient="controlled@example.invalid",
        transport=transport,
    )


def test_controlled_send_requires_exact_current_founder_approval(worker, token, clock, tmp_path):
    proposal = packet(clock)
    approval = worker.request_approval(
        "controlled_mail_test", proposal, clock[0] + timedelta(hours=1)
    )
    calls = []
    mail = runner(worker, tmp_path, lambda *args: calls.append(args))
    with pytest.raises(RuleViolation, match="approval"):
        mail.send(approval["id"], token=token)
    assert calls == []
    assert worker.db.one("SELECT count(*) n FROM records WHERE kind='ControlledMailTest'")["n"] == 0


def approved(worker, token, clock, proposal=None):
    approval = worker.request_approval(
        "controlled_mail_test", proposal or packet(clock), clock[0] + timedelta(hours=1)
    )
    worker.approve(approval["id"], approval["digest"], "approved", token=token)
    return approval["id"]


def test_one_approved_controlled_send_creates_no_customer_or_marketing_record(
    worker, token, clock, tmp_path
):
    from test_business_email import MailAPI

    api = MailAPI()
    worker.mode = "live"
    approval_id = approved(worker, token, clock)
    result = runner(worker, tmp_path, api).send(approval_id, token=token)
    assert result["state"] == "sent_copy_confirmed"
    assert result["delivery_verified"] is False
    assert len(api.sent) == 1
    for table in ("prospects", "opportunities", "orders", "payments", "outbox"):
        assert worker.db.one(f"SELECT count(*) n FROM {table}")["n"] == 0
    assert worker.db.one("SELECT count(*) n FROM records WHERE kind='ControlledMailTest'")["n"] == 1


def test_uncertain_send_is_reconciled_after_restart_and_approval_expiry(
    worker, token, clock, tmp_path
):
    from test_business_email import MailAPI

    api = MailAPI()
    api.lose_response = True
    worker.mode = "live"
    approval_id = approved(worker, token, clock)
    result = runner(worker, tmp_path, api).send(approval_id, token=token)
    assert result["state"] == "uncertain"
    with pytest.raises(RuleViolation, match="already claimed"):
        runner(worker, tmp_path, api).send(approval_id, token=token)
    clock[0] += timedelta(days=3)
    worker.mode = "sandbox"
    result = runner(worker, tmp_path, api).reconcile(result["id"], token=token)
    assert result["state"] == "sent_copy_confirmed"
    assert len(api.sent) == 1


@pytest.mark.parametrize(
    "case", ["wrong_founder", "sandbox", "paused", "suppressed", "scope", "expired"]
)
def test_controlled_guards_prevent_submission(worker, token, clock, tmp_path, case):
    from test_business_email import MailAPI

    api = MailAPI()
    worker.mode = "live"
    proposal = packet(clock)
    if case == "scope":
        proposal["recipient"] = "advertiser@example.invalid"
    approval_id = approved(worker, token, clock, proposal)
    if case == "sandbox":
        worker.mode = "sandbox"
    if case == "paused":
        worker.pause("outbound", True, token=token)
    if case == "suppressed":
        worker.suppress_contact(proposal["recipient"], "Prior opt-out")
    if case == "expired":
        clock[0] += timedelta(days=2)
    with pytest.raises(RuleViolation):
        runner(worker, tmp_path, api).send(
            approval_id, token="wrong" if case == "wrong_founder" else token
        )
    assert len(api.sent) == 0
    assert worker.db.one("SELECT count(*) n FROM records WHERE kind='ControlledMailTest'")["n"] == 0


@pytest.mark.parametrize("body,state", [("received", "replied"), ("STOP", "opted_out")])
def test_controlled_reply_stays_outside_customer_crm(worker, token, clock, tmp_path, body, state):
    from test_business_email import MailAPI, reply_api

    api = MailAPI()
    worker.mode = "live"
    first = runner(worker, tmp_path, api).send(approved(worker, token, clock), token=token)
    observed = runner(worker, tmp_path, reply_api(api, text=body)).record_reply(
        first["id"], 42, token=token
    )
    assert observed["state"] == state
    assert observed["reply_verified"] is True
    assert bool(
        worker.db.one("SELECT 1 FROM suppressions WHERE contact='controlled@example.invalid'")
    ) is (state == "opted_out")
    assert worker.db.one("SELECT count(*) n FROM prospects")["n"] == 0
    assert worker.db.one("SELECT count(*) n FROM orders")["n"] == 0


def test_invalid_packet_errors_do_not_echo_credentials(worker, clock):
    proposal = packet(clock) | {"api_token": "do-not-print-this-secret"}
    with pytest.raises(RuleViolation) as error:
        worker.request_approval("controlled_mail_test", proposal, clock[0] + timedelta(hours=1))
    assert "do-not-print-this-secret" not in str(error.value)


def test_cli_uses_the_authenticated_controlled_send_path(
    worker, token, clock, tmp_path, monkeypatch, capsys
):
    import json
    import sys

    from test_business_email import MailAPI

    from nixvert import cli

    api = MailAPI()
    worker.mode = "live"
    approval_id = approved(worker, token, clock)
    monkeypatch.setattr(cli, "Database", lambda: worker.db)
    monkeypatch.setattr(cli, "Worker", lambda *args, **kwargs: worker)
    monkeypatch.setattr(
        cli, "controlled_mail_runner", lambda _worker: runner(worker, tmp_path, api), raising=False
    )
    monkeypatch.setenv("NIXVERT_FOUNDER_TOKEN", token)
    monkeypatch.setattr(sys, "argv", ["nixvert", "send-controlled-mail", approval_id])
    cli.main()
    assert json.loads(capsys.readouterr().out)["state"] == "sent_copy_confirmed"
    assert len(api.sent) == 1


def test_controlled_activity_is_reported_separately_from_marketing_and_revenue(
    worker, token, clock, tmp_path
):
    from test_business_email import MailAPI

    worker.mode = "live"
    runner(worker, tmp_path, MailAPI()).send(approved(worker, token, clock), token=token)
    report = worker.daily_status()
    assert report["controlled_mail_tests"] == [{"state": "sent_copy_confirmed", "n": 1}]
    assert report["sent"] == []
    assert report["collected_live_revenue_cents"] == 0


def test_timeout_cannot_downgrade_a_concurrently_reconciled_send(worker, token, clock, tmp_path):
    from test_business_email import MailAPI

    from nixvert.providers import digest

    api = MailAPI()
    worker.mode = "live"
    approval_id = approved(worker, token, clock)
    ident = "mailtest_" + digest(packet(clock)["operation_key"])

    def race(method, path, body=None):
        status, result = api(method, path, body)
        if path.endswith("/send"):
            assert (
                runner(worker, tmp_path, api).reconcile(ident, token=token)["state"]
                == "sent_copy_confirmed"
            )
            raise TimeoutError("sender loses response after another operator reconciles")
        return status, result

    result = runner(worker, tmp_path, race).send(approval_id, token=token)
    assert result["state"] == "sent_copy_confirmed"
    assert (
        worker.db.one("SELECT data FROM records WHERE id=%s", (ident,))["data"]["state"]
        == "sent_copy_confirmed"
    )


def test_reply_cannot_bind_to_a_replacement_sent_copy(worker, token, clock, tmp_path):
    from test_business_email import MailAPI, reply_api

    api = MailAPI()
    worker.mode = "live"
    sent = runner(worker, tmp_path, api).send(approved(worker, token, clock), token=token)
    api.sent[0]["messageId"] = "<replacement@mail.invalid>"
    changed = runner(worker, tmp_path, reply_api(api, in_reply_to="<replacement@mail.invalid>"))
    with pytest.raises(ValueError, match="identity"):
        changed.record_reply(sent["id"], 42, token=token)
    assert (
        worker.db.one("SELECT data FROM records WHERE id=%s", (sent["id"],))["data"]["state"]
        == "sent_copy_confirmed"
    )


@pytest.mark.parametrize("case", ["verified_parent", "unverified_parent", "wrong_sender"])
def test_stop_can_reply_to_a_previously_verified_reply(worker, token, clock, tmp_path, case):
    from test_business_email import MailAPI, reply_api

    api = MailAPI()
    worker.mode = "live"
    approval_id = approved(worker, token, clock)
    sent = runner(worker, tmp_path, api).send(approval_id, token=token)
    runner(worker, tmp_path, reply_api(api)).record_reply(sent["id"], 42, token=token)
    parent = "<unverified@mail.invalid>" if case == "unverified_parent" else "<reply-42@mail.invalid>"
    reply = reply_api(api, text="STOP", in_reply_to=parent)

    def nested(method, path, body=None):
        status, result = reply(method, path.replace("/messages/43", "/messages/42"), body)
        if path.endswith("/INBOX/messages/43"):
            result["data"].update(uid=43, messageId="<reply-43@mail.invalid>")
            if case == "wrong_sender":
                result["data"]["from"]["address"] = "stranger@example.invalid"
        return status, result

    mail = runner(worker, tmp_path, nested)
    if case == "verified_parent":
        assert mail.record_reply(sent["id"], 43, token=token)["state"] == "opted_out"
        assert worker.db.one("SELECT 1 FROM suppressions WHERE contact=%s", (mail.recipient,))
        with pytest.raises(RuleViolation, match="globally suppressed"):
            mail.send(approval_id, token=token)
    else:
        with pytest.raises(ValueError, match="thread"):
            mail.record_reply(sent["id"], 43, token=token)
        assert not worker.db.one("SELECT 1 FROM suppressions WHERE contact=%s", (mail.recipient,))
    assert len(api.sent) == 1
