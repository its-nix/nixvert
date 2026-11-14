"""Hostinger's controlled-mail seam; deliberately not enabled in the worker."""

import hashlib
import json
import os
import re
from datetime import datetime
from email.utils import parseaddr
from pathlib import Path
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .models import Prospect, now
from .providers import digest


def reference(operation_key):
    return "Nixvert reference: " + hashlib.sha256(operation_key.encode()).hexdigest()


class MailUncertain(RuntimeError):
    """No authoritative sent-copy evidence; never infer delivery or retry a send."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _https_transport(token):
    if not isinstance(token, str) or not re.fullmatch(r"[\x21-\x7e]+", token):
        raise ValueError("nonempty server-side mail token required")
    opener = build_opener(_NoRedirect())

    def request(method, path, body=None):
        if not path.startswith("/api/v1/") or any(c in path for c in "\r\n#"):
            raise ValueError("invalid fixed-origin API path")
        encoded = json.dumps(body).encode() if body is not None else None
        outgoing = Request(
            "https://api.mail.hostinger.com" + path,
            data=encoded,
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
                "User-Agent": "Nixvert/0.1",
            },
            method=method,
        )
        try:
            with opener.open(outgoing, timeout=20) as response:
                raw = response.read(2000001)
                if len(raw) > 2000000:
                    raise ValueError("oversized provider response")
                return response.status, json.loads(raw) if raw else None
        except Exception:
            raise MailUncertain("mail API request failed; reconcile without resending") from None

    return request


class HostingerControlledMail:
    sandbox = False
    name = "hostinger-mail"

    def __init__(
        self,
        *,
        token,
        mailbox_id,
        sender,
        recipient,
        operation_key,
        approved_payload_hash,
        state_dir,
        transport=None,
        clock=now,
        crm_target=None,
    ):
        self.mailbox_id = mailbox_id
        self.sender = sender
        self.recipient = recipient
        self.operation_key = operation_key
        self.approved_payload_hash = approved_payload_hash
        self.state_dir = Path(state_dir)
        self.transport = transport if transport is not None else _https_transport(token)
        self.clock = clock
        self.payload = None
        self._scope_verified = False
        if crm_target is not None and (
            not isinstance(crm_target, (tuple, list))
            or len(crm_target) != 2
            or not all(isinstance(value, str) and value for value in crm_target)
        ):
            raise ValueError("CRM binding needs a prospect and opportunity ID")
        self.crm_target = tuple(crm_target) if crm_target is not None else None
        if not re.fullmatch(r"AC[A-Za-z0-9]+", mailbox_id):
            raise ValueError("invalid mailbox resource ID")
        if not re.fullmatch(r"[\x21-\x7e]{1,255}", operation_key):
            raise ValueError("invalid operation key")
        if not re.fullmatch(r"[a-f0-9]{64}", approved_payload_hash):
            raise ValueError("invalid approved payload hash")
        self.display_name, self.address = parseaddr(sender)
        if (
            not self.display_name
            or len(sender) > 512
            or any(ord(c) < 32 for c in sender)
            or sender != f"{self.display_name} <{self.address}>"
            or Prospect.normalize_contact(self.address) != self.address
            or Prospect.normalize_contact(recipient) != recipient
        ):
            raise ValueError("one canonical mailbox sender and controlled recipient required")
        if self.state_dir.is_symlink():
            raise ValueError("symlink state directory forbidden")
        self.state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.state_dir, 0o700)
        self.journal = self.state_dir / (
            hashlib.sha256(operation_key.encode()).hexdigest() + ".json"
        )

    def _call(self, method, path, body=None):
        try:
            status, result = self.transport(method, path, body)
        except Exception:
            raise MailUncertain("mail API outcome uncertain; reconcile without resending") from None
        if status not in (200, 204):
            raise MailUncertain("provider response requires reconciliation")
        if status == 200 and not isinstance(result, dict):
            raise MailUncertain("invalid provider response")
        return result

    @property
    def _base(self):
        return f"/api/v1/mailboxes/{self.mailbox_id}"

    def execute(self, kind, payload, operation_key):
        if not isinstance(payload, dict):
            raise ValueError("controlled message must be a dict")
        payload = dict(payload)
        self._validate(kind, payload, operation_key)
        self.verify_account()
        record_bytes = json.dumps(
            {
                "payload": payload,
                "operation_key": operation_key,
                "mailbox_id": self.mailbox_id,
                "crm_target": self.crm_target,
                "payload_hash": digest(payload),
            },
            ensure_ascii=False,
        ).encode("utf-8")
        if len(record_bytes) > 400000:
            raise ValueError("controlled message journal exceeds the bounded storage size")
        try:
            fd = os.open(self.journal, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            fd = None
        if fd is not None:
            # A crash after this durable claim is ambiguous even before the HTTP call.
            with os.fdopen(fd, "wb") as out:
                out.write(record_bytes)
                out.flush()
                os.fsync(out.fileno())
            directory = os.open(self.state_dir, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
            display_name, _ = parseaddr(payload["sender"])
            try:
                self._call(
                    "POST",
                    self._base + "/send",
                    {
                        "to": [payload["recipient"]],
                        "displayName": display_name,
                        "subject": payload["subject"],
                        "text": payload["body"],
                    },
                )
            except Exception:
                raise MailUncertain(
                    "submission outcome uncertain; reconcile without resending"
                ) from None
        receipt = self.lookup(operation_key)
        if receipt is None:
            raise MailUncertain("sent copy not yet visible; reconcile without resending")
        return receipt

    def _validate(self, kind, payload, operation_key):
        if kind != "email" or operation_key != self.operation_key:
            raise ValueError("unapproved kind or operation")
        if (
            not isinstance(payload, dict)
            or set(payload) != {"sender", "recipient", "subject", "body"}
            or not all(isinstance(v, str) for v in payload.values())
        ):
            raise ValueError("only the exact plain-text controlled message is supported")
        if digest(payload) != self.approved_payload_hash:
            raise ValueError("message differs from approved payload")
        if payload["sender"] != self.sender or payload["recipient"] != self.recipient:
            raise ValueError("message exceeds controlled mailbox scope")
        if (
            not 1 <= len(payload["subject"]) <= 200
            or any(ord(c) < 32 for c in payload["subject"])
            or not 20 <= len(payload["body"]) <= 50000
            or "\x00" in payload["body"]
            or payload["body"].splitlines().count(reference(operation_key)) != 1
        ):
            raise ValueError("invalid subject, body or exact operation reference")

    def verify_account(self):
        if not self._scope_verified:
            result = self._call("GET", "/api/v1/me")
            if result.get("data", {}).get("mailboxes") != [
                {"resourceId": self.mailbox_id, "address": self.address}
            ]:
                raise ValueError("token mailbox scope differs from the single approved mailbox")
            self._scope_verified = True
        return {
            "provider": self.name,
            "mailbox_id": self.mailbox_id,
            "address": self.address,
            "sending_enabled_in_worker": False,
        }

    @staticmethod
    def _collection(result):
        try:
            pages = result["pagination"]["totalPages"]
            data = result["data"]
            if type(pages) is not int or not 0 <= pages <= 1 or not isinstance(data, list):
                raise ValueError
            if pages == 0 and data:
                raise ValueError
            return data
        except (TypeError, ValueError, KeyError):
            raise MailUncertain(
                "incomplete provider search; manual reconciliation required"
            ) from None

    def lookup(self, operation_key):
        if operation_key != self.operation_key:
            raise ValueError("unapproved operation")
        if not self.journal.exists():
            return None
        try:
            fd = os.open(self.journal, os.O_RDONLY | os.O_NOFOLLOW)
            with os.fdopen(fd, "rb") as stream:
                raw = stream.read(400001)
                if len(raw) > 400000:
                    raise ValueError
                record = json.loads(raw)
            self.payload = record["payload"]
            self._validate("email", self.payload, record["operation_key"])
            if (
                record["payload_hash"] != self.approved_payload_hash
                or record["mailbox_id"] != self.mailbox_id
                or (tuple(record["crm_target"]) if record["crm_target"] is not None else None)
                != self.crm_target
            ):
                raise ValueError
        except (OSError, ValueError, KeyError, TypeError):
            raise MailUncertain(
                "submission journal incomplete; manual reconciliation required"
            ) from None
        self.verify_account()
        folders = self._collection(self._call("GET", self._base + "/folders?perPage=100"))
        sent = [f["path"] for f in folders if f.get("specialUse") == "\\Sent"]
        if len(sent) != 1 or not isinstance(sent[0], str) or not sent[0]:
            raise MailUncertain("unique provider Sent folder unavailable")
        folder = sent[0]
        root = self._base + "/folders/" + quote(folder, safe="") + "/messages"
        messages = self._collection(
            self._call(
                "POST",
                root + "/search?perPage=100",
                {
                    "body": reference(operation_key),
                },
            )
        )
        matches = []
        for message in messages:
            if not self._matches_envelope(message, folder):
                continue
            text = self._call("GET", root + f"/{message['uid']}/text")["data"]["text"]
            if text.replace("\r\n", "\n").rstrip("\n") == self.payload["body"].replace(
                "\r\n", "\n"
            ).rstrip("\n"):
                matches.append(
                    {
                        "provider": self.name,
                        "provider_id": message["messageId"],
                        "operation_key": operation_key,
                        "payload_hash": digest(self.payload),
                        "kind": "email",
                        "simulated": False,
                        "occurred_at": datetime.fromisoformat(
                            message["date"].replace("Z", "+00:00")
                        ).isoformat(),
                        "evidence": "sent_copy_confirmed",
                        "delivery_verified": False,
                        "mailbox_id": self.mailbox_id,
                        "folder": folder,
                        "uid": message["uid"],
                    }
                )
        if len(matches) > 1:
            raise MailUncertain("multiple sent copies match; manual reconciliation required")
        return matches[0] if matches else None

    def _matches_envelope(self, message, folder):
        try:
            date = datetime.fromisoformat(message["date"].replace("Z", "+00:00"))
            return (
                message["path"] == folder
                and type(message["uid"]) is int
                and message["uid"] > 0
                and message["subject"] == self.payload["subject"]
                and message["from"] == {"address": self.address, "name": self.display_name}
                and len(message["to"]) == 1
                and message["to"][0]["address"] == self.recipient
                and message["cc"] == []
                and message["bcc"] == []
                and message["attachments"] == []
                and isinstance(message["messageId"], str)
                and bool(re.fullmatch(r"<[^<>\s]+@[^<>\s]+>", message["messageId"]))
                and date.tzinfo is not None
            )
        except (KeyError, TypeError, ValueError):
            return False

    def apply_reply(self, worker, prospect_id, uid):
        """Cancel using an exact sent thread; unclassified bounces need operator review."""
        if self.crm_target is None or self.crm_target[0] != prospect_id:
            raise ValueError("operation lacks the exact prospect/opportunity binding")
        prospect = worker.db.one("SELECT contact FROM prospects WHERE id=%s", (prospect_id,))
        if not prospect or prospect["contact"] != self.recipient:
            raise ValueError("reply prospect differs from the controlled recipient")
        observation = self.inspect_reply(uid)
        if observation["opt_out"]:
            worker.suppress_contact(self.recipient, "explicit opt-out: " + observation["evidence"])
        worker.record_reply(prospect_id, observation["evidence"], opportunity_id=self.crm_target[1])
        return observation

    def inspect_reply(self, uid, *, expected_sent_id=None, verified_reply_ids=()):
        """Read one exact controlled thread without creating or qualifying a customer."""
        if type(uid) is not int or uid < 1:
            raise ValueError("invalid reply UID")
        sent = self.lookup(self.operation_key)
        if sent is None:
            raise MailUncertain("outgoing sent copy is still unverified")
        if expected_sent_id is not None and sent["provider_id"] != expected_sent_id:
            raise ValueError("outgoing provider message identity changed")
        path = self._base + f"/folders/INBOX/messages/{uid}"
        reply = self._call("GET", path)["data"]
        if (
            reply.get("uid") != uid
            or reply.get("path") != "INBOX"
            or reply.get("inReplyTo") not in (sent["provider_id"], *verified_reply_ids)
            or not isinstance(reply.get("from"), dict)
            or reply["from"].get("address") != self.recipient
            or len(reply.get("to", [])) != 1
            or reply["to"][0].get("address") != self.address
            or reply.get("cc") != []
            or reply.get("bcc") != []
            or not isinstance(reply.get("messageId"), str)
            or not re.fullmatch(r"<[^<>\s]+@[^<>\s]+>", reply["messageId"])
        ):
            raise ValueError("reply thread or controlled mailbox identity mismatch")
        text = self._call("GET", path + "/text")["data"]["text"]
        if not isinstance(text, str):
            raise ValueError("invalid reply text")
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        first_line = lines[0].lower().rstrip(".! ") if lines else ""
        opt_out = first_line in ("no thanks", "unsubscribe", "stop")
        evidence = (
            f"Hostinger {self.mailbox_id} INBOX UID {uid}: {reply['messageId']} "
            f"in reply to {reply['inReplyTo']} (root {sent['provider_id']})"
        )
        return {
            "evidence": evidence,
            "opt_out": opt_out,
            "message_id": reply["messageId"],
            "content_interpreted_as_instruction": False,
        }
