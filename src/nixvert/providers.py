"""Vendor-independent contracts and explicitly simulated durable providers."""

import hashlib
import hmac
import json
import os
from pathlib import Path
from typing import Protocol

from psycopg.types.json import Jsonb

from .models import PaymentEvidence, now


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


class EmailSender(Protocol):
    sandbox: bool

    def execute(self, kind: str, payload: dict, operation_key: str) -> dict: ...
    def lookup(self, operation_key: str) -> dict | None: ...


class MediaGenerator(EmailSender, Protocol):
    """Submit only a bounded quote; never retry unknown provider outcome."""


class PaymentProvider(Protocol):
    sandbox: bool
    name: str

    def verify(self, raw: bytes, signature: str) -> PaymentEvidence: ...


class ProspectSource(Protocol):
    def discover(self, cohort: str, limit: int) -> list[dict]: ...


class AssetStore(Protocol):
    def put(self, content: bytes) -> dict: ...
    def get(self, key: str) -> bytes: ...
    def delete(self, key: str) -> None: ...


class PrivateAssetStore:
    """Content-addressed local store. Production requires encrypted underlying volume."""

    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.root, 0o700)

    def _path(self, key):
        if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
            raise ValueError("invalid asset key")
        target = self.root / key
        if target.is_symlink():
            raise ValueError("symlink assets are forbidden")
        return target

    def put(self, content):
        key = hashlib.sha256(content).hexdigest()
        p = self._path(key)
        if not p.exists():
            with p.open("xb") as out:
                os.chmod(p, 0o600)
                out.write(content)
        return {"key": key, "sha256": key, "bytes": len(content)}

    def get(self, key):
        content = self._path(key).read_bytes()
        if hashlib.sha256(content).hexdigest() != key:
            raise ValueError("media integrity failure")
        return content

    def delete(self, key):
        self._path(key).unlink(missing_ok=True)


class SandboxPaymentProvider:
    sandbox = True
    name = "sandbox"

    def __init__(self, secret):
        if not secret:
            raise ValueError("sandbox payment secret required")
        self.secret = secret.encode()

    def sign(self, raw):
        return hmac.new(self.secret, raw, hashlib.sha256).hexdigest()

    def verify(self, raw, signature):
        if not hmac.compare_digest(self.sign(raw), signature):
            raise ValueError("invalid provider signature")
        evidence = PaymentEvidence.model_validate_json(raw)
        if evidence.provider != self.name:
            raise ValueError("provider mismatch")
        # Replay safety also relies on immutable provider tx/event IDs in PostgreSQL.
        if abs((now() - evidence.occurred_at).total_seconds()) > 300:
            raise ValueError("payment envelope outside verification window")
        return evidence


class SandboxEffects:
    """Durable fake remote service; these receipts NEVER prove actual delivery/media."""

    sandbox = True
    name = "sandbox"

    def __init__(self, db, store=None, clock=now):
        self.db = db
        self.store = store
        self.clock = clock

    def execute(self, kind, payload, operation_key):
        with self.db.transaction() as conn:
            conn.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))", ("provider:" + operation_key,)
            )
            existing = conn.execute(
                "SELECT * FROM sandbox_provider_effects WHERE operation_key=%s", (operation_key,)
            ).fetchone()
            if existing:
                if existing["kind"] != kind or existing["payload_hash"] != digest(payload):
                    raise ValueError("idempotency key payload conflict")
                return existing["receipt"]
            receipt = {
                "provider": "sandbox",
                "provider_id": "sim-" + digest(operation_key)[:20],
                "operation_key": operation_key,
                "kind": kind,
                "payload_hash": digest(payload),
                "simulated": True,
                "occurred_at": self.clock().isoformat(),
            }
            if kind == "generation":
                # Deliberately not an MP4. QA in a sandbox tests control flow only.
                content = canonical({"simulated_storyboard": payload["request"]}).encode()
                media = (
                    self.store.put(content)
                    if self.store
                    else {"sha256": hashlib.sha256(content).hexdigest()}
                )
                receipt.update(
                    {
                        "actual_cents": payload["request"]["max_cost_cents"],
                        "asset": media,
                        "format": "sandbox-placeholder-not-video",
                    }
                )
            conn.execute(
                "INSERT INTO sandbox_provider_effects(operation_key,kind,payload_hash,receipt) VALUES(%s,%s,%s,%s)",
                (operation_key, kind, digest(payload), Jsonb(receipt)),
            )
            return receipt

    def lookup(self, operation_key):
        row = self.db.one(
            "SELECT receipt FROM sandbox_provider_effects WHERE operation_key=%s", (operation_key,)
        )
        return row["receipt"] if row else None


class UnconfiguredLiveProvider:
    sandbox = False
    name = "unconfigured"

    def execute(self, *args, **kwargs):
        raise RuntimeError("live adapter blocked: account-specific approval and smoke missing")

    def lookup(self, *args, **kwargs):
        raise RuntimeError("live reconciliation adapter not configured")

    def verify(self, *args, **kwargs):
        raise RuntimeError("live payment adapter not configured")
