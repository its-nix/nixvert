from datetime import datetime, timezone

import pytest

from nixvert.business_email import HostingerControlledMail, MailUncertain, reference
from nixvert.providers import digest
from nixvert.worker import RuleViolation

OPERATION = "controlled-mail-one"
SENDER = "Lior at Nixvert <lior@example.invalid>"
RECIPIENT = "controlled@example.invalid"


class MailAPI:
    def __init__(self):
        self.calls = []
        self.sent = []
        self.bodies = {}
        self.lose_response = False

    def __call__(self, method, path, body=None):
        self.calls.append((method, path, body))
        if path == "/api/v1/me":
            return 200, {
                "data": {"mailboxes": [{"resourceId": "ACtest", "address": "lior@example.invalid"}]}
            }
        if path.endswith("/send"):
            uid = len(self.sent) + 1
            self.sent.append(
                {
                    "uid": uid,
                    "path": "INBOX.Sent",
                    "messageId": f"<actual-{uid}@mail.invalid>",
                    "date": "2026-11-13T09:00:00Z",
                    "subject": body["subject"],
                    "from": {"address": "lior@example.invalid", "name": body["displayName"]},
                    "to": [{"address": RECIPIENT, "name": ""}],
                    "cc": [],
                    "bcc": [],
                    "attachments": [],
                }
            )
            self.bodies[uid] = body["text"]
            if self.lose_response:
                raise TimeoutError("remote response lost")
            return 204, None
        if path.endswith("/folders?perPage=100"):
            return 200, {
                "data": [{"path": "INBOX.Sent", "specialUse": "\\Sent"}],
                "pagination": {"totalPages": 1},
            }
        if "/messages/search?" in path:
            return 200, {"data": self.sent, "pagination": {"totalPages": 1}}
        if path.endswith("/text"):
            return 200, {"data": {"text": self.bodies[int(path.split("/")[-2])], "html": ""}}
        raise AssertionError((method, path))


def message():
    return {
        "sender": SENDER,
        "recipient": RECIPIENT,
        "subject": "Controlled test",
        "body": "Controlled test only; no advertiser is contacted.\n" + reference(OPERATION),
    }


def adapter(tmp_path, api, payload=None, crm_target=None):
    return HostingerControlledMail(
        token="test-secret",
        mailbox_id="ACtest",
        sender=SENDER,
        recipient=RECIPIENT,
        operation_key=OPERATION,
        approved_payload_hash=digest(payload or message()),
        state_dir=tmp_path / "mail",
        transport=api,
        clock=lambda: datetime(2026, 11, 13, 9, tzinfo=timezone.utc),
        **({"crm_target": crm_target} if crm_target is not None else {}),
    )


def test_exact_controlled_message_has_real_sent_copy_receipt(tmp_path):
    api = MailAPI()
    sender = adapter(tmp_path, api)
    receipt = sender.execute("email", message(), OPERATION)
    sent = [c for c in api.calls if c[1].endswith("/send")]
    assert sent == [
        (
            "POST",
            "/api/v1/mailboxes/ACtest/send",
            {
                "displayName": "Lior at Nixvert",
                "to": [RECIPIENT],
                "subject": "Controlled test",
                "text": message()["body"],
            },
        )
    ]
    assert receipt["provider_id"] == "<actual-1@mail.invalid>"
    assert receipt["payload_hash"] == digest(message())
    assert receipt["simulated"] is False
    assert receipt["evidence"] == "sent_copy_confirmed"
    assert receipt["delivery_verified"] is False


def test_lost_response_reconciles_after_restart_without_a_second_send(tmp_path):
    api = MailAPI()
    api.lose_response = True
    with pytest.raises(MailUncertain, match="uncertain"):
        adapter(tmp_path, api).execute("email", message(), OPERATION)
    restarted = adapter(tmp_path, api)
    receipt = restarted.lookup(OPERATION)
    assert receipt["provider_id"] == "<actual-1@mail.invalid>"
    assert restarted.execute("email", message(), OPERATION) == receipt
    assert sum(path.endswith("/send") for _, path, _ in api.calls) == 1


def test_accepted_without_visible_sent_copy_stays_uncertain(tmp_path):
    api = MailAPI()
    original = api.__call__

    def delayed(method, path, body=None):
        if "/messages/search?" in path:
            return 200, {"data": [], "pagination": {"totalPages": 1}}
        return original(method, path, body)

    sender = adapter(tmp_path, delayed)
    with pytest.raises(MailUncertain):
        sender.execute("email", message(), OPERATION)
    with pytest.raises(MailUncertain):
        adapter(tmp_path, delayed).execute("email", message(), OPERATION)
    assert len(api.sent) == 1


@pytest.mark.parametrize(
    "change",
    [
        {"recipient": "advertiser@example.invalid"},
        {"sender": "Lior at Nixvert <alias@example.invalid>"},
        {"subject": "Subject\r\nBcc: other@example.invalid"},
        {"cc": [RECIPIENT]},
        {"body": "A message with its operation reference removed."},
    ],
)
def test_even_approved_payload_cannot_exceed_controlled_scope(tmp_path, change):
    api = MailAPI()
    payload = message() | change
    with pytest.raises(ValueError):
        adapter(tmp_path, api, payload).execute("email", payload, OPERATION)
    assert api.calls == []


def test_changed_approved_content_is_rejected(tmp_path):
    api = MailAPI()
    with pytest.raises(ValueError, match="approved"):
        adapter(tmp_path, api).execute(
            "email", message() | {"body": message()["body"] + "changed"}, OPERATION
        )
    assert api.calls == []


@pytest.mark.parametrize(
    "change",
    [
        {"subject": "Another message"},
        {"from": {"name": "Other", "address": "lior@example.invalid"}},
        {"to": [{"address": "someone@example.invalid", "name": ""}]},
        {"bcc": [{"address": RECIPIENT, "name": ""}]},
        {"messageId": None},
        {"date": "2026-11-13T09:00:00"},
    ],
)
def test_sent_body_match_alone_is_not_an_authoritative_receipt(tmp_path, change):
    api = MailAPI()

    def altered(method, path, body=None):
        status, result = api(method, path, body)
        if "/messages/search?" in path:
            result = {**result, "data": [result["data"][0] | change]}
        return status, result

    with pytest.raises(MailUncertain):
        adapter(tmp_path, altered).execute("email", message(), OPERATION)
    assert len(api.sent) == 1


def test_duplicate_sent_matches_are_quarantined(tmp_path):
    api = MailAPI()

    def duplicated(method, path, body=None):
        status, result = api(method, path, body)
        if "/messages/search?" in path:
            result["data"] = result["data"] * 2
        return status, result

    with pytest.raises(MailUncertain):
        adapter(tmp_path, duplicated).execute("email", message(), OPERATION)


def test_partial_search_page_cannot_establish_unique_receipt(tmp_path):
    api = MailAPI()

    def truncated(method, path, body=None):
        status, result = api(method, path, body)
        if "/messages/search?" in path:
            result["pagination"]["totalPages"] = 2
        return status, result

    with pytest.raises(MailUncertain):
        adapter(tmp_path, truncated).execute("email", message(), OPERATION)


def test_token_with_extra_mailbox_scope_cannot_send(tmp_path):
    api = MailAPI()

    def broader(method, path, body=None):
        status, result = api(method, path, body)
        if path == "/api/v1/me":
            result["data"]["mailboxes"].append(
                {"resourceId": "ACother", "address": "other@example.invalid"}
            )
        return status, result

    with pytest.raises(ValueError, match="scope"):
        adapter(tmp_path, broader).execute("email", message(), OPERATION)
    assert not api.sent


def test_tampered_durable_claim_cannot_be_reconciled(tmp_path):
    import json

    api = MailAPI()
    sender = adapter(tmp_path, api)
    sender.execute("email", message(), OPERATION)
    record = json.loads(sender.journal.read_text())
    record["payload"]["body"] += "changed"
    sender.journal.write_text(json.dumps(record))
    with pytest.raises(MailUncertain):
        adapter(tmp_path, api).lookup(OPERATION)


def test_default_transport_authenticates_only_to_official_https_host(tmp_path, monkeypatch):
    import io
    import json
    from urllib.request import OpenerDirector

    calls = []

    def open_request(_self, request, timeout):
        calls.append(request)
        assert request.full_url == "https://api.mail.hostinger.com/api/v1/me"
        assert request.get_header("Authorization") == "Bearer test-secret"
        assert request.get_header("User-agent") == "Nixvert/0.1"
        assert 0 < timeout <= 30
        result = io.BytesIO(
            json.dumps(
                {
                    "data": {
                        "mailboxes": [
                            {"resourceId": "ACtest", "address": "lior@example.invalid"},
                        ]
                    }
                }
            ).encode()
        )
        result.status = 200
        return result

    monkeypatch.setattr(OpenerDirector, "open", open_request)
    sender = adapter(tmp_path, None)
    assert sender.verify_account()["sending_enabled_in_worker"] is False
    assert len(calls) == 1


def test_http_failure_cannot_expose_credential_in_exception(tmp_path, monkeypatch):
    from urllib.request import OpenerDirector

    def failed(*args, **kwargs):
        raise OSError("Bearer test-secret should never reach operator logs")

    monkeypatch.setattr(OpenerDirector, "open", failed)
    with pytest.raises(MailUncertain) as caught:
        adapter(tmp_path, None).verify_account()
    assert "test-secret" not in str(caught.value)


def reply_api(api, *, text="Thanks, let's discuss", in_reply_to="<actual-1@mail.invalid>"):
    def respond(method, path, body=None):
        if path.endswith("/INBOX/messages/42"):
            return 200, {
                "data": {
                    "uid": 42,
                    "path": "INBOX",
                    "messageId": "<reply-42@mail.invalid>",
                    "from": {"address": RECIPIENT, "name": "Tester"},
                    "to": [{"address": "lior@example.invalid", "name": "Lior"}],
                    "cc": [],
                    "bcc": [],
                    "inReplyTo": in_reply_to,
                }
            }
        if path.endswith("/INBOX/messages/42/text"):
            return 200, {"data": {"text": text, "html": ""}}
        return api(method, path, body)

    return respond


@pytest.mark.parametrize(
    "text,opt_out", [("Thanks, let's discuss", False), ("no thanks\nquoted message", True)]
)
def test_threaded_reply_cancels_pending_followup_and_opt_out_suppresses(
    worker,
    token,
    tmp_path,
    text,
    opt_out,
):
    from test_acceptance import audited, batch

    _, records, draft = audited(worker, "controlled")
    first = batch(worker, token, draft)
    effect = worker.send_approved(first["batch_id"])[0]
    worker.dispatch(effect)
    followup = batch(worker, token, draft.model_copy(update={"attempt": 1}))
    pending = worker.send_approved(followup["batch_id"])[0]
    api = MailAPI()
    target = (records["prospect_id"], records["opportunity_id"])
    adapter(tmp_path, api, crm_target=target).execute("email", message(), OPERATION)
    sender = adapter(tmp_path, reply_api(api, text=text), crm_target=target)
    evidence = sender.apply_reply(worker, records["prospect_id"], 42)
    assert evidence["opt_out"] is opt_out
    assert worker.db.one("SELECT state FROM outbox WHERE id=%s", (pending,))["state"] == "cancelled"
    suppression = worker.db.one("SELECT 1 FROM suppressions WHERE contact=%s", (RECIPIENT,))
    assert bool(suppression) is opt_out
    with pytest.raises(RuleViolation):
        batch(worker, token, draft.model_copy(update={"attempt": 1}))


def test_unrelated_thread_cannot_change_crm(worker, tmp_path):
    from test_acceptance import audited

    _, records, _ = audited(worker, "controlled")
    api = MailAPI()
    target = (records["prospect_id"], records["opportunity_id"])
    adapter(tmp_path, api, crm_target=target).execute("email", message(), OPERATION)
    sender = adapter(
        tmp_path, reply_api(api, in_reply_to="<unrelated@mail.invalid>"), crm_target=target
    )
    with pytest.raises(ValueError, match="thread"):
        sender.apply_reply(worker, records["prospect_id"], 42)
    assert not worker.db.one(
        "SELECT data FROM opportunities WHERE id=%s", (records["opportunity_id"],)
    )["data"].get("reply_evidence")


def test_operation_journal_cannot_move_to_another_mailbox(tmp_path):
    api = MailAPI()
    adapter(tmp_path, api).execute("email", message(), OPERATION)

    def other_mailbox(method, path, body=None):
        status, result = api(method, path, body)
        if path == "/api/v1/me":
            result["data"]["mailboxes"][0]["resourceId"] = "ACother"
        return status, result

    moved = HostingerControlledMail(
        token="test-secret",
        mailbox_id="ACother",
        sender=SENDER,
        recipient=RECIPIENT,
        operation_key=OPERATION,
        approved_payload_hash=digest(message()),
        state_dir=tmp_path / "mail",
        transport=other_mailbox,
    )
    with pytest.raises(MailUncertain, match="journal"):
        moved.lookup(OPERATION)


def test_concurrent_attempts_cannot_send_twice(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    api = MailAPI()

    def attempt(_):
        try:
            return adapter(tmp_path, api).execute("email", message(), OPERATION)
        except MailUncertain:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, range(2)))
    assert len(api.sent) == 1
    assert any(results)
    assert adapter(tmp_path, api).lookup(OPERATION)["provider_id"] == "<actual-1@mail.invalid>"


def test_live_adapter_cannot_bypass_worker_sandbox_guard(worker, token, tmp_path):
    from test_acceptance import audited, batch

    _, _, draft = audited(worker, "controlled")
    approved = batch(worker, token, draft)
    effect = worker.send_approved(approved["batch_id"])[0]
    api = MailAPI()
    worker.effects = adapter(tmp_path, api)
    with pytest.raises(RuleViolation, match="live adapter disabled"):
        worker.dispatch(effect)
    assert api.calls == []


def test_caller_mutation_during_account_lookup_cannot_change_wire_message(tmp_path):
    api = MailAPI()
    payload = message()

    def mutate(method, path, body=None):
        if path == "/api/v1/me":
            payload["recipient"] = "unapproved@example.invalid"
            payload["body"] = "Unapproved altered body"
        return api(method, path, body)

    receipt = adapter(tmp_path, mutate).execute("email", payload, OPERATION)
    wire = next(body for _, path, body in api.calls if path.endswith("/send"))
    assert wire["to"] == [RECIPIENT]
    assert wire["text"] == message()["body"]
    assert receipt["payload_hash"] == digest(message())


@pytest.mark.parametrize("content", ["שלום" * 5000, "😀" * 40000])
def test_long_unicode_message_can_be_reconciled_after_restart(tmp_path, content):
    api = MailAPI()
    payload = message() | {"body": content + "\n" + reference(OPERATION)}
    sender = adapter(tmp_path, api, payload)
    sent = sender.execute("email", payload, OPERATION)
    assert adapter(tmp_path, api, payload).lookup(OPERATION) == sent


def test_explicit_reply_target_does_not_mark_newer_sales_cycle_replied(worker):
    from test_acceptance import audited

    _, records, _ = audited(worker, "controlled")
    with worker.db.transaction() as conn:
        conn.execute(
            "UPDATE opportunities SET state='converted' WHERE id=%s", (records["opportunity_id"],)
        )
        conn.execute(
            "INSERT INTO opportunities(id,prospect_id,state,data,owner,next_action_at,deadline_at,created_at) "
            "SELECT 'later-opportunity',prospect_id,'contacted','{}',owner,next_action_at,deadline_at,created_at+interval '1 second' "
            "FROM opportunities WHERE id=%s",
            (records["opportunity_id"],),
        )
    worker.record_reply(
        records["prospect_id"],
        "Provider evidence for the original thread",
        opportunity_id=records["opportunity_id"],
    )
    assert worker.db.one(
        "SELECT data FROM opportunities WHERE id=%s", (records["opportunity_id"],)
    )["data"]["reply_evidence"]
    assert worker.db.one("SELECT data,state FROM opportunities WHERE id='later-opportunity'") == {
        "data": {},
        "state": "contacted",
    }


def test_unbound_controlled_reply_cannot_write_to_a_sales_cycle(worker, tmp_path):
    from test_acceptance import audited

    _, records, _ = audited(worker, "controlled")
    api = MailAPI()
    adapter(tmp_path, api).execute("email", message(), OPERATION)
    sender = adapter(tmp_path, reply_api(api))
    with pytest.raises(ValueError, match="binding"):
        sender.apply_reply(worker, records["prospect_id"], 42)


def test_opt_out_is_durable_even_if_reply_recording_fails(worker, tmp_path, monkeypatch):
    from test_acceptance import audited

    _, records, _ = audited(worker, "controlled")
    target = (records["prospect_id"], records["opportunity_id"])
    api = MailAPI()
    adapter(tmp_path, api, crm_target=target).execute("email", message(), OPERATION)
    sender = adapter(tmp_path, reply_api(api, text="STOP"), crm_target=target)

    def fail(*args, **kwargs):
        raise RuntimeError("simulated reply-record failure")

    monkeypatch.setattr(worker, "record_reply", fail)
    with pytest.raises(RuntimeError, match="simulated"):
        sender.apply_reply(worker, records["prospect_id"], 42)
    assert worker.db.one("SELECT 1 FROM suppressions WHERE contact=%s", (RECIPIENT,))
