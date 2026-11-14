"""Authenticated controlled-mail tests, separate from marketing dispatch."""

import stat
from datetime import timedelta
from pathlib import Path

from psycopg.types.json import Jsonb

from .business_email import HostingerControlledMail, MailUncertain
from .models import ControlledMailTest
from .providers import digest
from .worker import RuleViolation, encoded, uid, validated


class ControlledMailTests:
    def __init__(
        self,
        worker,
        *,
        token_file,
        state_dir,
        controlled_sender,
        controlled_recipient,
        transport=None,
    ):
        self.worker = worker
        self.token_file = Path(token_file)
        self.state_dir = Path(state_dir)
        self.sender = controlled_sender
        self.recipient = controlled_recipient
        self.transport = transport

    def send(self, approval_id, *, token):
        w = self.worker
        w._founder(token)
        with w.db.transaction() as conn:
            approval = w._get(conn, "approvals", approval_id)
            data = encoded(validated(ControlledMailTest, approval["payload"]))
            w._approved(conn, approval_id, "controlled_mail_test", data)
        if w.mode != "live":
            raise RuleViolation("explicit live mode required for controlled mail")
        if data["sender"] != self.sender or data["recipient"] != self.recipient:
            raise RuleViolation("message exceeds independently configured controlled mailbox scope")
        expires = validated(ControlledMailTest, data).expires_at
        if not w.clock() < expires <= approval["expires_at"]:
            raise RuleViolation("controlled message expiry must be current and within its approval")
        client = self._client(data)
        client.verify_account()
        ident = "mailtest_" + digest(data["operation_key"])
        with w.db.transaction() as conn:
            w._lock(conn, "effects")
            w._approved(conn, approval_id, "controlled_mail_test", data)
            w._unpaused(conn, "outbound")
            if expires <= w.clock():
                raise RuleViolation("controlled message expired before submission")
            if conn.execute(
                "SELECT 1 FROM suppressions WHERE contact=%s", (self.recipient,)
            ).fetchone():
                raise RuleViolation("controlled recipient is globally suppressed")
            if conn.execute("SELECT 1 FROM records WHERE id=%s", (ident,)).fetchone():
                raise RuleViolation("operation already claimed; reconcile without resending")
            value = {
                "approval_id": approval_id,
                "packet": data,
                "state": "claimed",
                "claimed_at": w.clock().isoformat(),
                "receipt": None,
            }
            conn.execute(
                "INSERT INTO records(id,kind,data,owner,next_action_at,deadline_at) VALUES(%s,'ControlledMailTest',%s,%s,%s,%s)",
                (ident, Jsonb(value), data["owner"], w.clock() + timedelta(minutes=5), expires),
            )
            w._event(
                conn,
                uid("mailclaim"),
                "controlled_mail_test",
                ident,
                "controlled_send_claimed",
                {"approval_id": approval_id, "operation_key": data["operation_key"]},
            )
        try:
            receipt = client.execute(
                "email", validated(ControlledMailTest, data).message(), data["operation_key"]
            )
        except MailUncertain:
            with w.db.transaction() as conn:
                w._lock(conn, "effects")
                current = w._get(conn, "records", ident, lock=True)["data"]
                if current["state"] == "claimed" and current["receipt"] is None:
                    current["state"] = "uncertain"
                    conn.execute("UPDATE records SET data=%s WHERE id=%s", (Jsonb(current), ident))
                    w._event(
                        conn,
                        uid("mailuncertain"),
                        "controlled_mail_test",
                        ident,
                        "controlled_send_uncertain",
                        {"operation_key": data["operation_key"]},
                    )
            return {"id": ident, "state": current["state"], "delivery_verified": False}
        return self._finish(ident, receipt)

    def _client(self, data):
        try:
            metadata = self.token_file.stat()
            if (
                self.token_file.is_symlink()
                or not stat.S_ISREG(metadata.st_mode)
                or stat.S_IMODE(metadata.st_mode) & 0o077
            ):
                raise RuleViolation("mail token must be a private regular file")
            credential = self.token_file.read_text().strip()
        except (OSError, UnicodeError):
            raise RuleViolation("controlled mail credential unavailable") from None
        packet = validated(ControlledMailTest, data)
        client = HostingerControlledMail(
            token=credential,
            mailbox_id=packet.mailbox_id,
            sender=packet.sender,
            recipient=packet.recipient,
            operation_key=packet.operation_key,
            approved_payload_hash=digest(packet.message()),
            state_dir=self.state_dir,
            transport=self.transport,
            clock=self.worker.clock,
        )
        client._validate("email", packet.message(), packet.operation_key)
        return client

    def _finish(self, ident, receipt):
        w = self.worker
        with w.db.transaction() as conn:
            w._lock(conn, "effects")
            row = w._get(conn, "records", ident, lock=True)
            value = row["data"]
            packet = validated(ControlledMailTest, value["packet"])
            if (
                row["kind"] != "ControlledMailTest"
                or receipt.get("provider") != "hostinger-mail"
                or receipt.get("simulated") is not False
                or receipt.get("kind") != "email"
                or receipt.get("operation_key") != packet.operation_key
                or receipt.get("payload_hash") != digest(packet.message())
                or receipt.get("mailbox_id") != packet.mailbox_id
                or receipt.get("evidence") != "sent_copy_confirmed"
                or not receipt.get("provider_id")
            ):
                raise RuleViolation("controlled-mail receipt binding mismatch")
            reused = conn.execute(
                "SELECT 1 FROM records WHERE kind='ControlledMailTest' AND id<>%s "
                "AND data->'receipt'->>'provider_id'=%s AND data->'packet'->>'mailbox_id'=%s",
                (ident, receipt["provider_id"], packet.mailbox_id),
            ).fetchone()
            if reused or (value["receipt"] is not None and value["receipt"] != receipt):
                raise RuleViolation("controlled provider receipt reused or changed")
            if value["receipt"] is None:
                value.update(state="sent_copy_confirmed", receipt=receipt)
                conn.execute("UPDATE records SET data=%s WHERE id=%s", (Jsonb(value), ident))
                w._event(
                    conn,
                    uid("mailsent"),
                    "controlled_mail_test",
                    ident,
                    "controlled_sent_copy_confirmed",
                    {"provider_id": receipt["provider_id"]},
                )
        return {
            "id": ident,
            "state": value["state"],
            "delivery_verified": False,
            "provider_id": receipt["provider_id"],
        }

    def _record(self, ident, *, token):
        w = self.worker
        w._founder(token)
        with w.db.transaction() as conn:
            row = w._get(conn, "records", ident)
            if row["kind"] != "ControlledMailTest":
                raise RuleViolation("controlled mail test record required")
            value = row["data"]
            packet = encoded(validated(ControlledMailTest, value["packet"]))
            approval = w._get(conn, "approvals", value["approval_id"])
            expected = digest(
                {"effect": "controlled_mail_test", "version": 1, "policy": "1.0", "payload": packet}
            )
            if (
                approval["digest"] != expected
                or approval["effect"] != "controlled_mail_test"
                or approval["actor"] != w.founder_actor
                or approval["state"] not in ("approved", "revoked")
                or ident != "mailtest_" + digest(packet["operation_key"])
                or packet["sender"] != self.sender
                or packet["recipient"] != self.recipient
            ):
                raise RuleViolation("controlled mail test authority binding mismatch")
        return value

    def reconcile(self, ident, *, token):
        value = self._record(ident, token=token)
        receipt = value["receipt"]
        if receipt is None:
            try:
                receipt = self._client(value["packet"]).lookup(value["packet"]["operation_key"])
            except MailUncertain:
                receipt = None
        if receipt is None:
            return {"id": ident, "state": "uncertain", "delivery_verified": False}
        return self._finish(ident, receipt)

    def record_reply(self, ident, reply_uid, *, token):
        value = self._record(ident, token=token)
        if value["receipt"] is None:
            raise RuleViolation("reconcile the outgoing sent copy before recording a reply")
        observed = self._client(value["packet"]).inspect_reply(
            reply_uid,
            expected_sent_id=value["receipt"]["provider_id"],
            verified_reply_ids=value.get("reply_ids", ()),
        )
        if observed["opt_out"]:
            self.worker.suppress_contact(
                self.recipient, "controlled opt-out test: " + observed["evidence"]
            )
        w = self.worker
        with w.db.transaction() as conn:
            w._lock(conn, "effects")
            row = w._get(conn, "records", ident, lock=True)
            value = row["data"]
            replies = value.setdefault("reply_ids", [])
            if observed["message_id"] not in replies:
                replies.append(observed["message_id"])
                value["reply_evidence"] = observed["evidence"]
                value["state"] = (
                    "opted_out"
                    if observed["opt_out"] or value["state"] == "opted_out"
                    else "replied"
                )
                conn.execute("UPDATE records SET data=%s WHERE id=%s", (Jsonb(value), ident))
                w._event(
                    conn,
                    uid("mailreply"),
                    "controlled_mail_test",
                    ident,
                    "controlled_reply_verified",
                    observed,
                )
        return {
            "id": ident,
            "state": value["state"],
            "reply_verified": True,
            "delivery_verified": False,
        }
