"""Transactional business authority. Agent proposals cannot directly execute effects."""

import hmac
import os
import uuid
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

from .models import (
    Audit,
    ControlledMailTest,
    CreativeBrief,
    CreativeConcept,
    CreativePattern,
    CreativeQA,
    GenerationRequest,
    InternalTestGrant,
    InternalTestReceipt,
    MarketCandidate,
    Offer,
    OutreachDraft,
    Prospect,
    now,
)
from .providers import PrivateAssetStore, SandboxEffects, SandboxPaymentProvider, digest


class RuleViolation(ValueError):
    pass


class SimulatedCrash(BaseException):
    pass


OPPORTUNITY_TRANSITIONS = {
    "discovered": {"qualified", "lost", "suppressed", "blocked"},
    "qualified": {"audited", "lost", "suppressed", "blocked"},
    "audited": {"outreach_drafted", "lost", "suppressed", "blocked"},
    "outreach_drafted": {"awaiting_send_approval", "lost", "suppressed", "blocked"},
    "awaiting_send_approval": {"contacted", "lost", "suppressed", "blocked"},
    "contacted": {"replied", "lost", "suppressed", "blocked"},
    "replied": {"proposal_sent", "lost", "suppressed", "blocked"},
    "proposal_sent": {"won_pending_payment", "lost", "suppressed", "blocked"},
    "won_pending_payment": {"converted", "lost", "suppressed", "blocked"},
    "converted": set(),
    "lost": set(),
    "suppressed": set(),
    "blocked": set(),
}
COMMERCIAL_GATES = ("legal_seller", "provider_business_model", "invoicing", "customer_terms")
EMAIL_GATES = ("sender_authenticated", "postal_address", "email_compliance")
MEDIA_GATES = ("media_account_rights", "media_pricing_quotas", "media_export_smoke")


def uid(prefix):
    return prefix + "_" + uuid.uuid4().hex


def validated(cls, proposal):
    # Revalidate instances too: model_copy can bypass Pydantic field validators.
    return cls.model_validate(proposal.model_dump() if isinstance(proposal, cls) else proposal)


def encoded(model):
    return model.model_dump(mode="json")


def business_day(anchor, days, tzname):
    local = anchor.astimezone(ZoneInfo(tzname))
    for _ in range(days):
        local += timedelta(days=1)
        while local.weekday() >= 5:
            local += timedelta(days=1)
    return local.replace(hour=10, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def contact_window(instant, tzname):
    local = instant.astimezone(ZoneInfo(tzname))
    if local.weekday() < 5 and 9 <= local.hour < 17:
        return instant
    if local.hour >= 17:
        local += timedelta(days=1)
    while local.weekday() >= 5:
        local += timedelta(days=1)
    return local.replace(hour=9, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


class Worker:
    def __init__(
        self,
        db,
        *,
        founder_token=None,
        founder_actor="founder",
        mode="sandbox",
        effects=None,
        payment_provider=None,
        store=None,
        clock=now,
    ):
        if mode not in ("sandbox", "live"):
            raise ValueError("mode must be sandbox or live")
        self.db, self.mode, self.clock = db, mode, clock
        self.founder_token = founder_token or os.environ.get("NIXVERT_FOUNDER_TOKEN")
        self.founder_actor = founder_actor
        self.store = store or PrivateAssetStore(os.environ.get("NIXVERT_MEDIA_DIR", "state/media"))
        self.effects = effects or SandboxEffects(db, self.store, clock=self.clock)
        self.payment = payment_provider or SandboxPaymentProvider(
            os.environ.get("NIXVERT_SANDBOX_PAYMENT_SECRET", "sandbox-only-not-live")
        )

    def _founder(self, token):
        if (
            not self.founder_token
            or not token
            or not hmac.compare_digest(token, self.founder_token)
        ):
            raise RuleViolation("authenticated founder required")

    def _sandbox_only(self, provider):
        if self.mode != "sandbox" or not getattr(provider, "sandbox", False):
            raise RuleViolation(
                "live adapter disabled until account-specific approval and smoke tests"
            )

    def _event(self, conn, operation, entity_type, entity_id, kind, payload):
        conn.execute(
            "INSERT INTO events(operation_id,entity_type,entity_id,kind,payload) VALUES(%s,%s,%s,%s,%s)",
            (operation, entity_type, entity_id, kind, Jsonb(payload)),
        )

    def _get(self, conn, table, ident, column="id", lock=False):
        # Identifiers come only from internal constant callers, never agent strings.
        from psycopg import sql

        row = conn.execute(
            sql.SQL("SELECT * FROM {} WHERE {}=%s" + (" FOR UPDATE" if lock else "")).format(
                sql.Identifier(table), sql.Identifier(column)
            ),
            (ident,),
        ).fetchone()
        if not row:
            raise RuleViolation(f"{table} record missing")
        return row

    def _lock(self, conn, name):
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", ("nixvert:" + name,))

    def _assert_gates(self, conn, names):
        for name in names:
            gate = conn.execute(
                "SELECT * FROM gates WHERE name=%s AND expires_at>%s", (name, self.clock())
            ).fetchone()
            if not gate:
                raise RuleViolation(f"external gate blocked: {name}")

    def _unpaused(self, conn, kind):
        row = self._get(conn, "settings", "pause_" + kind, "key")
        if row["value"]:
            raise RuleViolation(kind + " paused")

    def set_gate(self, name, evidence, expires_at, *, token):
        self._founder(token)
        if name not in COMMERCIAL_GATES + EMAIL_GATES + MEDIA_GATES + (
            "infrastructure",
            "backup_restore",
        ):
            raise RuleViolation("unknown readiness gate")
        if (
            not isinstance(evidence, dict)
            or not evidence.get("reference")
            or expires_at.tzinfo is None
            or expires_at <= self.clock()
        ):
            raise RuleViolation("dated independent readiness evidence required")
        if self.mode == "sandbox" and evidence.get("simulated") is not True:
            raise RuleViolation("sandbox gate must be explicitly simulated")
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            conn.execute(
                "INSERT INTO gates(name,evidence,actor,verified_at,expires_at) VALUES(%s,%s,%s,%s,%s) ON CONFLICT(name) DO UPDATE SET evidence=EXCLUDED.evidence,actor=EXCLUDED.actor,verified_at=EXCLUDED.verified_at,expires_at=EXCLUDED.expires_at",
                (name, Jsonb(evidence), self.founder_actor, self.clock(), expires_at),
            )
            self._event(conn, uid("gate"), "gate", name, "readiness_recorded", evidence)

    def pause(self, kind, paused, *, token):
        self._founder(token)
        if kind not in ("outbound", "generation") or not isinstance(paused, bool):
            raise RuleViolation("invalid kill switch")
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            conn.execute(
                "UPDATE settings SET value=%s WHERE key=%s", (Jsonb(paused), "pause_" + kind)
            )
            self._event(conn, uid("switch"), "setting", kind, "paused" if paused else "resumed", {})

    def _approval(self, conn, effect, payload, expires_at, version=1):
        if expires_at.tzinfo is None or not self.clock() < expires_at <= self.clock() + timedelta(
            days=14 if effect == "email_batch" else 2
        ):
            raise RuleViolation(
                "approval expiry must be aware and within policy window (14 days email; 48h other effects)"
            )
        ident = uid("approval")
        hashed = digest({"effect": effect, "version": version, "policy": "1.0", "payload": payload})
        conn.execute(
            "INSERT INTO approvals(id,effect,version,payload,digest,policy_version,expires_at) VALUES(%s,%s,%s,%s,%s,%s,%s)",
            (ident, effect, version, Jsonb(payload), hashed, "1.0", expires_at),
        )
        self._event(
            conn,
            ident,
            "approval",
            ident,
            "requested",
            {"effect": effect, "digest": hashed, "version": version},
        )
        return {
            "id": ident,
            "digest": hashed,
            "effect": effect,
            "expires_at": expires_at.isoformat(),
        }

    def request_approval(self, effect, payload, expires_at, version=1):
        if effect == "internal_test":
            payload = encoded(validated(InternalTestGrant, payload))
        if effect == "controlled_mail_test":
            try:
                payload = encoded(validated(ControlledMailTest, payload))
            except ValueError:
                raise RuleViolation("invalid controlled-mail test packet") from None
        if effect not in (
            "offer",
            "brief",
            "concepts",
            "delivery",
            "refund",
            "reuse",
            "generation_revision",
            "internal_test",
            "controlled_mail_test",
        ):
            raise RuleViolation("unsupported approval effect")
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            return self._approval(conn, effect, payload, expires_at, version)

    def approve(self, approval_id, exact_payload_digest, decision, *, token):
        self._founder(token)
        if decision not in ("approved", "rejected"):
            raise RuleViolation("invalid approval decision")
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            row = self._get(conn, "approvals", approval_id, lock=True)
            if (
                row["state"] != "pending"
                or row["expires_at"] <= self.clock()
                or row["digest"] != exact_payload_digest
            ):
                raise RuleViolation("approval expired, changed or already decided")
            conn.execute(
                "UPDATE approvals SET state=%s,actor=%s,decided_at=%s WHERE id=%s",
                (decision, self.founder_actor, self.clock(), approval_id),
            )
            self._event(
                conn,
                uid("decision"),
                "approval",
                approval_id,
                decision,
                {"digest": row["digest"], "actor": self.founder_actor},
            )

    def _approved(self, conn, approval_id, effect, payload, version=1):
        row = self._get(conn, "approvals", approval_id)
        expected = digest(
            {"effect": effect, "version": version, "policy": "1.0", "payload": payload}
        )
        if (
            row["state"] != "approved"
            or row["actor"] != self.founder_actor
            or row["expires_at"] <= self.clock()
            or row["digest"] != expected
            or row["effect"] != effect
        ):
            raise RuleViolation("no current approval for exact payload/version/effect")
        return row

    def authorize_internal_test(self, payload, approval_id):
        grant = validated(InternalTestGrant, payload)
        data = encoded(grant)
        if grant.expires_at <= self.clock():
            raise RuleViolation("internal test grant expired")
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            approval = self._approved(conn, approval_id, "internal_test", data)
            if grant.expires_at > approval["expires_at"]:
                raise RuleViolation("grant expiry exceeds approval expiry")
            old = conn.execute(
                "SELECT id FROM internal_tests WHERE approval_id=%s", (approval_id,)
            ).fetchone()
            if old:
                return old["id"]
            ident = uid("internal_test")
            conn.execute(
                "INSERT INTO internal_tests(id,approval_id,payload,state) VALUES(%s,%s,%s,'authorized')",
                (ident, approval_id, Jsonb(data)),
            )
            self._event(conn, ident, "internal_test", ident, "authorized", data)
            return ident

    def add_prospect(self, proposal):
        p = validated(Prospect, proposal)
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            return self._insert_prospect(conn, p)

    def _insert_prospect(self, conn, p):
        if (
            not self.clock() - timedelta(days=30)
            <= p.observed_at
            <= self.clock() + timedelta(minutes=5)
        ):
            raise RuleViolation("advertiser evidence must be current (30 days)")
        ident, opp = uid("prospect"), uid("opportunity")
        if conn.execute("SELECT 1 FROM suppressions WHERE contact=%s", (p.contact,)).fetchone():
            raise RuleViolation("contact globally suppressed")
        conn.execute(
            "INSERT INTO prospects(id,business_key,contact,cohort,score,data,owner,next_action_at,deadline_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                ident,
                p.business_key,
                p.contact,
                p.cohort,
                p.score,
                Jsonb(encoded(p)),
                p.owner,
                p.next_action_at,
                p.deadline_at,
            ),
        )
        conn.execute(
            "INSERT INTO opportunities(id,prospect_id,state,owner,next_action_at,deadline_at) VALUES(%s,%s,%s,%s,%s,%s)",
            (opp, ident, "discovered", p.owner, p.next_action_at, p.deadline_at),
        )
        self._event(
            conn, ident, "prospect", ident, "discovered", {"cohort": p.cohort, "score": p.score}
        )
        return {"prospect_id": ident, "opportunity_id": opp, "score": p.score}

    def transition_opportunity(self, opportunity_id, state):
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            row = self._get(conn, "opportunities", opportunity_id, lock=True)
            # Effect-owned transitions cannot be asserted by agent text.
            if state in {
                "contacted",
                "replied",
                "won_pending_payment",
                "converted",
                "audited",
                "suppressed",
                "blocked",
            }:
                raise RuleViolation("transition requires its deterministic workflow operation")
            self._transition(conn, row, state)

    def _transition(self, conn, row, state):
        if state not in OPPORTUNITY_TRANSITIONS.get(row["state"], set()):
            raise RuleViolation("invalid CRM transition: " + row["state"] + " -> " + state)
        conn.execute(
            "UPDATE opportunities SET state=%s,next_action_at=%s WHERE id=%s",
            (state, self.clock() + timedelta(days=1), row["id"]),
        )
        self._event(
            conn, uid("transition"), "opportunity", row["id"], state, {"from": row["state"]}
        )
        row["state"] = state

    def record_audit(self, proposal):
        audit = validated(Audit, proposal)
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._get(conn, "prospects", audit.prospect_id)
            opp = conn.execute(
                "SELECT * FROM opportunities WHERE prospect_id=%s ORDER BY created_at DESC LIMIT 1 FOR UPDATE",
                (audit.prospect_id,),
            ).fetchone()
            self._transition(conn, opp, "audited")
            ident = uid("audit")
            conn.execute(
                "INSERT INTO records(id,kind,data,owner,next_action_at,deadline_at) VALUES(%s,%s,%s,%s,%s,%s)",
                (
                    ident,
                    "Audit",
                    Jsonb(encoded(audit)),
                    audit.owner,
                    audit.next_action_at,
                    audit.deadline_at,
                ),
            )
        return ident

    def suppress_contact(self, contact, reason):
        contact = contact.strip().lower()
        if not reason.strip():
            raise RuleViolation("suppression reason required")
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            conn.execute(
                "INSERT INTO suppressions(contact,reason) VALUES(%s,%s) ON CONFLICT DO NOTHING",
                (contact, reason),
            )
            ps = conn.execute("SELECT id FROM prospects WHERE contact=%s", (contact,)).fetchall()
            for p in ps:
                conn.execute(
                    "UPDATE opportunities SET state='suppressed' WHERE prospect_id=%s",
                    (p["id"],),
                )
                conn.execute(
                    "UPDATE outbox SET state='cancelled' WHERE kind='email' AND payload->>'prospect_id'=%s AND state='pending'",
                    (p["id"],),
                )
            self._event(
                conn, uid("suppress"), "contact", digest(contact), "suppressed", {"reason": reason}
            )

    def record_reply(self, prospect_id, evidence, *, bounce=False, opportunity_id=None):
        if not evidence:
            raise RuleViolation("reply evidence required")
        p = self.db.one("SELECT * FROM prospects WHERE id=%s", (prospect_id,))
        if not p:
            raise RuleViolation("prospect missing")
        if bounce:
            return self.suppress_contact(p["contact"], "bounce: " + evidence)
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            if opportunity_id is None:
                opp = conn.execute(
                    "SELECT * FROM opportunities WHERE prospect_id=%s ORDER BY created_at DESC LIMIT 1 FOR UPDATE",
                    (prospect_id,),
                ).fetchone()
            else:
                opp = self._get(conn, "opportunities", opportunity_id, lock=True)
                if opp["prospect_id"] != prospect_id:
                    raise RuleViolation("reply opportunity belongs to another prospect")
            if opp["state"] == "contacted":
                self._transition(conn, opp, "replied")
            conn.execute(
                "UPDATE opportunities SET data=data||%s WHERE id=%s",
                (
                    Jsonb({"reply_evidence": evidence, "replied_at": self.clock().isoformat()}),
                    opp["id"],
                ),
            )
            conn.execute(
                "UPDATE outbox SET state='cancelled' WHERE kind='email' AND payload->>'prospect_id'=%s AND state='pending' "
                "AND (%s::text IS NULL OR payload->>'opportunity_id'=%s)",
                (prospect_id, opportunity_id, opportunity_id),
            )
            self._event(
                conn,
                uid("reply"),
                "prospect",
                prospect_id,
                "reply_recorded",
                {"evidence": evidence},
            )

    def create_outreach_batch(self, drafts, expires_at, *, owner="growth"):
        drafts = [validated(OutreachDraft, d) for d in drafts]
        if not 1 <= len(drafts) <= 20 or len({(d.prospect_id, d.attempt) for d in drafts}) != len(
            drafts
        ):
            raise RuleViolation("batch requires 1..20 unique recipient/attempts")
        messages = []
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            for d in drafts:
                p = self._get(conn, "prospects", d.prospect_id)
                opp = conn.execute(
                    "SELECT * FROM opportunities WHERE prospect_id=%s ORDER BY created_at DESC LIMIT 1 FOR UPDATE",
                    (p["id"],),
                ).fetchone()
                if conn.execute(
                    "SELECT 1 FROM suppressions WHERE contact=%s", (p["contact"],)
                ).fetchone() or opp["data"].get("reply_evidence"):
                    raise RuleViolation("suppressed or replied prospect")
                if d.attempt == 0:
                    if opp["state"] not in (
                        "audited",
                        "outreach_drafted",
                        "awaiting_send_approval",
                    ):
                        raise RuleViolation("audit and valid CRM stage required")
                    if opp["state"] == "audited":
                        self._transition(conn, opp, "outreach_drafted")
                    if opp["state"] == "outreach_drafted":
                        self._transition(conn, opp, "awaiting_send_approval")
                    due = contact_window(self.clock(), p["data"]["recipient_timezone"])
                else:
                    if opp["state"] != "contacted" or not opp["data"].get("first_sent_at"):
                        raise RuleViolation("follow-up requires original sent receipt and no reply")
                    if (
                        d.attempt == 2
                        and not conn.execute(
                            "SELECT 1 FROM outbox WHERE operation_key=%s AND state='completed'",
                            ("email:" + p["id"] + ":1",),
                        ).fetchone()
                    ):
                        raise RuleViolation("first follow-up must complete before second")
                    anchor = datetime.fromisoformat(opp["data"]["first_sent_at"])
                    due = business_day(
                        anchor, 3 if d.attempt == 1 else 7, p["data"]["recipient_timezone"]
                    )
                    due = contact_window(max(due, self.clock()), p["data"]["recipient_timezone"])
                messages.append(
                    {
                        **encoded(d),
                        "opportunity_id": opp["id"],
                        "recipient": p["contact"],
                        "due_at": due.isoformat(),
                    }
                )
            ident = uid("batch")
            payload = {"batch_id": ident, "messages": messages}
            approval = self._approval(conn, "email_batch", payload, expires_at)
            conn.execute(
                "INSERT INTO batches(id,approval_id,version,payload,owner,next_action_at,deadline_at) VALUES(%s,%s,1,%s,%s,%s,%s)",
                (ident, approval["id"], Jsonb(payload), owner, self.clock(), expires_at),
            )
        return {"batch_id": ident, "approval": approval, "payload": payload}

    def edit_outreach_batch(self, batch_id, messages, expires_at):
        # Rebuild validation from typed drafts. Retire the old approval atomically first.
        # Any pending old send is cancelled; submitted uncertainty is never erased.
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            batch = self._get(conn, "batches", batch_id, lock=True)
            if conn.execute(
                "SELECT 1 FROM outbox WHERE approval_id=%s AND state IN ('submitted','uncertain','completed')",
                (batch["approval_id"],),
            ).fetchone():
                raise RuleViolation("submitted batch cannot be edited")
            conn.execute(
                "UPDATE approvals SET state='revoked' WHERE id=%s", (batch["approval_id"],)
            )
            conn.execute(
                "UPDATE outbox SET state='cancelled' WHERE approval_id=%s AND state='pending'",
                (batch["approval_id"],),
            )
            self._event(conn, uid("edit"), "batch", batch_id, "revoked_for_edit", {})
        return self.create_outreach_batch(messages, expires_at, owner=batch["owner"])

    def _enqueue(
        self, conn, kind, entity_id, key, payload, approval_id, due_at, owner, deadline_at
    ):
        old = conn.execute(
            "SELECT * FROM outbox WHERE operation_key=%s FOR UPDATE", (key,)
        ).fetchone()
        if old:
            if old["payload"] != payload and old["state"] != "cancelled":
                raise RuleViolation("operation key already binds different payload")
            if old["state"] == "cancelled":
                # A cancelled, unsubmitted draft can be replaced after fresh approval.
                conn.execute(
                    "UPDATE outbox SET payload=%s,approval_id=%s,state='pending',due_at=%s,deadline_at=%s WHERE id=%s",
                    (Jsonb(payload), approval_id, due_at, deadline_at, old["id"]),
                )
            return old["id"]
        ident = uid("effect")
        conn.execute(
            "INSERT INTO outbox(id,kind,entity_id,operation_key,payload,approval_id,state,due_at,owner,deadline_at) VALUES(%s,%s,%s,%s,%s,%s,'pending',%s,%s,%s)",
            (ident, kind, entity_id, key, Jsonb(payload), approval_id, due_at, owner, deadline_at),
        )
        self._event(conn, ident, "outbox", ident, "queued", {"kind": kind, "operation_key": key})
        return ident

    def send_approved(self, batch_id):
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._unpaused(conn, "outbound")
            self._assert_gates(conn, EMAIL_GATES)
            batch = self._get(conn, "batches", batch_id)
            self._approved(
                conn, batch["approval_id"], "email_batch", batch["payload"], batch["version"]
            )
            result = []
            for m in batch["payload"]["messages"]:
                result.append(
                    self._enqueue(
                        conn,
                        "email",
                        batch_id,
                        "email:" + m["prospect_id"] + ":" + str(m["attempt"]),
                        {"batch_id": batch_id, **m},
                        batch["approval_id"],
                        datetime.fromisoformat(m["due_at"]),
                        batch["owner"],
                        batch["deadline_at"],
                    )
                )
            return result

    def accept_offer(self, proposal, approval_id):
        offer = validated(Offer, proposal)
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._assert_gates(conn, COMMERCIAL_GATES)
            self._approved(conn, approval_id, "offer", encoded(offer))
            opp = self._get(conn, "opportunities", offer.opportunity_id, lock=True)
            self._transition(conn, opp, "won_pending_payment")
            ident = uid("offer")
            conn.execute(
                "INSERT INTO offers(id,opportunity_id,terms_version,accepted_at,data) VALUES(%s,%s,%s,%s,%s)",
                (
                    ident,
                    offer.opportunity_id,
                    offer.terms_version,
                    offer.accepted_at,
                    Jsonb(encoded(offer)),
                ),
            )
            self._event(
                conn,
                ident,
                "offer",
                ident,
                "customer_accepted",
                {"terms_version": offer.terms_version},
            )
        return ident

    def record_verified_payment(self, raw, signature):
        self._sandbox_only(self.payment)
        evidence = self.payment.verify(raw, signature)
        data = encoded(evidence)
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._lock(conn, "payment:" + evidence.tx_id)
            self._assert_gates(conn, COMMERCIAL_GATES)
            offer = self._get(conn, "offers", evidence.offer_id, lock=True)
            existing = conn.execute(
                "SELECT * FROM payments WHERE provider=%s AND (tx_id=%s OR event_id=%s)",
                (evidence.provider, evidence.tx_id, evidence.event_id),
            ).fetchone()
            if existing:
                if existing["evidence"] != data:
                    raise RuleViolation("conflicting/replayed payment evidence")
                return self._get(conn, "orders", existing["id"], "payment_id")["id"]
            if offer["accepted_at"] > evidence.occurred_at:
                raise RuleViolation("buyer must accept terms before payment")
            payment_id, order_id = uid("payment"), uid("order")
            conn.execute(
                "INSERT INTO payments(id,provider,tx_id,event_id,offer_id,amount_cents,currency,status,evidence,verified_at) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    payment_id,
                    evidence.provider,
                    evidence.tx_id,
                    evidence.event_id,
                    evidence.offer_id,
                    49900,
                    "USD",
                    "verified",
                    Jsonb(data),
                    self.clock(),
                ),
            )
            conn.execute(
                "INSERT INTO orders(id,payment_id,state,data,owner,next_action_at,deadline_at) VALUES(%s,%s,%s,%s,%s,%s,%s)",
                (
                    order_id,
                    payment_id,
                    "brief_pending",
                    Jsonb({"offer_id": offer["id"], "simulated": True, "scope_videos": 2}),
                    offer["data"]["owner"],
                    self.clock(),
                    self.clock() + timedelta(hours=24),
                ),
            )
            opp = self._get(conn, "opportunities", offer["opportunity_id"], lock=True)
            self._transition(conn, opp, "converted")
            self._event(
                conn,
                "payment:" + evidence.provider + ":" + evidence.tx_id,
                "order",
                order_id,
                "payment_verified",
                {"payment_id": payment_id, "simulated": True},
            )
        return order_id

    def approve_brief(self, proposal, approval_id):
        brief = validated(CreativeBrief, proposal)
        for asset in brief.assets:
            try:
                self.store.get(asset.sha256)
            except (FileNotFoundError, ValueError) as exc:
                raise RuleViolation(
                    "brief assets must be usable in this private store before approval"
                ) from exc
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            order = self._get(conn, "orders", brief.order_id, lock=True)
            if order["state"] not in ("brief_pending", "payment_verified"):
                raise RuleViolation("order not awaiting approved brief")
            self._approved(conn, approval_id, "brief", encoded(brief))
            payment = self._get(conn, "payments", order["payment_id"])
            if payment["status"] != "verified":
                raise RuleViolation("verified payment required")
            stamp = self.clock()
            deadline = max(stamp, payment["verified_at"]) + timedelta(hours=72)
            conn.execute(
                "INSERT INTO briefs(order_id,data,approval_id) VALUES(%s,%s,%s)",
                (brief.order_id, Jsonb(encoded(brief)), approval_id),
            )
            conn.execute(
                "UPDATE orders SET state='brief_approved',brief_approved_at=%s,delivery_deadline=%s,deadline_at=%s,next_action_at=%s WHERE id=%s",
                (stamp, deadline, deadline, stamp + timedelta(hours=4), brief.order_id),
            )
            self._event(
                conn,
                uid("brief"),
                "order",
                brief.order_id,
                "brief_approved",
                {"deadline": deadline.isoformat(), "approval_id": approval_id},
            )
        return deadline

    def approve_concepts(self, order_id, proposals, approval_id):
        concepts = [validated(CreativeConcept, p) for p in proposals]
        if (
            len(concepts) != 3
            or len({p.mechanism.lower().strip() for p in concepts}) != 3
            or any(p.order_id != order_id for p in concepts)
        ):
            raise RuleViolation("three distinct original mechanisms required for this order")
        payload = {"order_id": order_id, "concepts": [encoded(p) for p in concepts]}
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            order = self._get(conn, "orders", order_id, lock=True)
            if order["state"] != "brief_approved":
                raise RuleViolation("approved brief required")
            brief = self._get(conn, "briefs", order_id, "order_id")
            if any(set(p.claim_keys) - set(brief["data"]["approved_claims"]) for p in concepts):
                raise RuleViolation("unsupported concept claim")
            self._approved(conn, approval_id, "concepts", payload)
            conn.execute(
                "INSERT INTO concepts(order_id,data,approval_id) VALUES(%s,%s,%s)",
                (order_id, Jsonb(payload), approval_id),
            )
            conn.execute(
                "UPDATE orders SET state='concept_approved',next_action_at=%s WHERE id=%s",
                (self.clock(), order_id),
            )
            self._event(
                conn,
                uid("concepts"),
                "order",
                order_id,
                "concepts_approved",
                {"approval_id": approval_id},
            )

    def budget(self, conn=None):
        def read(c):
            row = c.execute(
                "SELECT COALESCE(sum(actual_cents),0)::bigint AS confirmed_cents, COALESCE(sum(CASE WHEN state IN ('budget_reserved','submitted','polling','uncertain') THEN reserved_cents ELSE 0 END),0)::bigint AS reserved_cents FROM jobs"
            ).fetchone()
            internal = c.execute(
                "SELECT COALESCE(sum(actual_cents),0)::bigint confirmed_cents, COALESCE(sum(reserved_cents),0)::bigint reserved_cents FROM internal_tests"
            ).fetchone()
            separated = {
                **{"simulated_" + k: v for k, v in row.items()},
                **{"real_" + k: v for k, v in internal.items()},
            }
            row = {k: row[k] + internal[k] for k in row}
            cap = self._get(c, "settings", "budget_cap_cents", "key")["value"]
            return {
                "cap_cents": cap,
                **row,
                **separated,
                "available_cents": cap - row["confirmed_cents"] - row["reserved_cents"],
            }

        if conn:
            return read(conn)
        with self.db.transaction() as c:
            return read(c)

    def _internal_test(self, conn, ident, proposal):
        data = encoded(validated(InternalTestGrant, proposal))
        row = self._get(conn, "internal_tests", ident, lock=True)
        if data != row["payload"]:
            raise RuleViolation("internal test requires exact approved payload")
        self._approved(conn, row["approval_id"], "internal_test", data)
        if datetime.fromisoformat(data["expires_at"]) <= self.clock():
            raise RuleViolation("internal test grant expired")
        return row

    def _reserve_internal_generation(self, ident, proposal):
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._lock(conn, "budget")
            self._unpaused(conn, "generation")
            row = self._internal_test(conn, ident, proposal)
            if row["state"] == "authorized":
                cost = row["payload"]["max_cost_cents"]
                if cost > self.budget(conn)["available_cents"]:
                    raise RuleViolation("$250 media/API hard cap exceeded")
                conn.execute(
                    "UPDATE internal_tests SET state='budget_reserved',reserved_cents=%s WHERE id=%s",
                    (cost, ident),
                )
                self._event(
                    conn,
                    uid("reserve"),
                    "internal_test",
                    ident,
                    "budget_reserved",
                    {"max_cents": cost},
                )
            elif row["state"] != "budget_reserved":
                raise RuleViolation("internal test already consumed or cancelled")
        return ident

    def reserve_generation(self, proposal, *, internal_test_id=None):
        if internal_test_id is not None:
            return self._reserve_internal_generation(internal_test_id, proposal)
        request = validated(GenerationRequest, proposal)
        self._sandbox_only(self.effects)
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._lock(conn, "budget")
            self._unpaused(conn, "generation")
            if self.mode == "live":
                self._assert_gates(conn, MEDIA_GATES)
            order = self._get(conn, "orders", request.order_id, lock=True)
            payment = self._get(conn, "payments", order["payment_id"])
            if (
                order["state"]
                not in ("concept_approved", "rendering", "qa_review", "revision_requested")
                or payment["status"] != "verified"
            ):
                raise RuleViolation(
                    "verified payment, approved brief/concepts and active order required"
                )
            self._get(conn, "concepts", request.order_id, "order_id")
            brief = self._get(conn, "briefs", request.order_id, "order_id")
            allowed = {a["sha256"] for a in brief["data"]["assets"]}
            if set(request.input_asset_hashes) - allowed:
                raise RuleViolation("unlicensed input or unauthorized media reuse")
            if request.provider != "sandbox":
                raise RuleViolation("provider not enabled")
            data = encoded(request)
            old = conn.execute(
                "SELECT * FROM jobs WHERE order_id=%s AND slot=%s FOR UPDATE",
                (request.order_id, request.slot),
            ).fetchone()
            if old:
                if old["input_hash"] != digest(data):
                    raise RuleViolation("slot already binds a different request")
                if old["state"] == "failed":
                    if request.max_cost_cents > self.budget(conn)["available_cents"]:
                        raise RuleViolation("$250 media/API hard cap exceeded")
                    conn.execute(
                        "UPDATE jobs SET state='budget_reserved',reserved_cents=%s,next_action_at=%s WHERE id=%s",
                        (request.max_cost_cents, self.clock(), old["id"]),
                    )
                    self._event(
                        conn,
                        uid("reserve_again"),
                        "job",
                        old["id"],
                        "unsubmitted_job_reserved_again",
                        {"max_cents": request.max_cost_cents},
                    )
                return old["id"]
            budget = self.budget(conn)
            if request.max_cost_cents > budget["available_cents"]:
                raise RuleViolation("$250 media/API hard cap exceeded")
            ident = uid("job")
            conn.execute(
                "INSERT INTO jobs(id,order_id,slot,input_hash,data,state,reserved_cents,owner,next_action_at,deadline_at) VALUES(%s,%s,%s,%s,%s,'budget_reserved',%s,%s,%s,%s)",
                (
                    ident,
                    request.order_id,
                    request.slot,
                    digest(data),
                    Jsonb(data),
                    request.max_cost_cents,
                    request.owner,
                    request.next_action_at,
                    order["delivery_deadline"],
                ),
            )
            conn.execute(
                "UPDATE orders SET state='rendering',next_action_at=%s WHERE id=%s",
                (self.clock() + timedelta(minutes=15), request.order_id),
            )
            self._event(
                conn, ident, "job", ident, "budget_reserved", {"max_cents": request.max_cost_cents}
            )
        return ident

    def claim_internal_generation(self, ident, proposal, *, token):
        """Consume one submission claim, before an account-backed adapter calls out.

        This method makes no network call. A crash after claiming requires lookup
        or operator reconciliation; another claim must never blindly resubmit.
        """
        self._founder(token)
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._unpaused(conn, "generation")
            row = self._internal_test(conn, ident, proposal)
            data = row["payload"]
            if (
                getattr(self.effects, "sandbox", None) is not False
                or getattr(self.effects, "provider", None) != data["provider"]
            ):
                raise RuleViolation("matching real provider required for internal test")
            if self.mode != "live":
                raise RuleViolation("explicit live mode required to claim an internal test")
            self._assert_gates(conn, MEDIA_GATES)
            for name in MEDIA_GATES:
                if self._get(conn, "gates", name, "name")["evidence"].get("simulated") is not False:
                    raise RuleViolation("real account readiness evidence required")
            if row["state"] != "budget_reserved":
                raise RuleViolation("test already claimed; provider reconciliation required")
            operation_key = "internal-generation:" + ident
            conn.execute("UPDATE internal_tests SET state='submitted' WHERE id=%s", (ident,))
            self._event(
                conn,
                uid("claim"),
                "internal_test",
                ident,
                "submission_claimed",
                {"operation_key": operation_key},
            )
            return {"operation_key": operation_key, **data}

    def release_internal_test(self, ident, *, token):
        """Release an unused grant, including after expiry; never submitted spend."""
        self._founder(token)
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._lock(conn, "budget")
            row = self._get(conn, "internal_tests", ident, lock=True)
            if row["state"] == "cancelled":
                return ident
            if row["state"] not in ("authorized", "budget_reserved"):
                raise RuleViolation("submitted test requires provider reconciliation")
            conn.execute(
                "UPDATE internal_tests SET state='cancelled',reserved_cents=0 WHERE id=%s", (ident,)
            )
            self._event(
                conn, uid("release"), "internal_test", ident, "unsubmitted_reservation_released", {}
            )
        return ident

    def reconcile_internal_test(self, ident, proposal, *, token):
        """Record a real charge even after expiry; never retry an uncertain request."""
        self._founder(token)
        receipt = encoded(validated(InternalTestReceipt, proposal))
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._lock(conn, "budget")
            row = self._get(conn, "internal_tests", ident, lock=True)
            data = row["payload"]
            if (
                receipt["operation_key"] != "internal-generation:" + ident
                or receipt["provider"] != data["provider"]
                or receipt["model"] != data["model"]
                or receipt["request_digest"] != digest(data)
            ):
                raise RuleViolation("receipt differs from exact internal request")
            if row["state"] in ("succeeded", "failed"):
                if receipt == row["receipt"]:
                    return ident
                raise RuleViolation("test already reconciled; cost cannot be overwritten")
            if row["state"] not in ("submitted", "uncertain"):
                raise RuleViolation("unsubmitted test has no provider cost to reconcile")
            if conn.execute(
                "SELECT 1 FROM internal_tests WHERE id<>%s AND payload->>'provider'=%s AND receipt->>'provider_job_id'=%s",
                (ident, receipt["provider"], receipt["provider_job_id"]),
            ).fetchone():
                raise RuleViolation("provider job already belongs to another test")
            if row["receipt"] and receipt["provider_job_id"] != row["receipt"]["provider_job_id"]:
                raise RuleViolation("provider job identity changed")
            uncertain = receipt["state"] == "uncertain"
            cost = receipt["actual_cents"] or 0
            conn.execute(
                "UPDATE internal_tests SET state=%s,actual_cents=%s,reserved_cents=%s,receipt=%s WHERE id=%s",
                (
                    receipt["state"],
                    cost,
                    row["reserved_cents"] if uncertain else 0,
                    Jsonb(receipt),
                    ident,
                ),
            )
            self._event(
                conn, uid("reconcile"), "internal_test", ident, "provider_reconciled", receipt
            )
            if cost > data["max_cost_cents"] or self.budget(conn)["available_cents"] < 0:
                conn.execute("UPDATE settings SET value='true' WHERE key='pause_generation'")
                self._event(
                    conn,
                    uid("overrun"),
                    "internal_test",
                    ident,
                    "cost_overrun_paused",
                    {"actual_cents": cost},
                )
        return ident

    def submit_generation(self, job_id):
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._unpaused(conn, "generation")
            job = self._get(conn, "jobs", job_id, lock=True)
            if job["state"] not in (
                "budget_reserved",
                "submitted",
                "polling",
                "uncertain",
                "succeeded",
                "accepted",
            ):
                raise RuleViolation("job not eligible for submission")
            return self._enqueue(
                conn,
                "generation",
                job_id,
                "generation:" + job_id + ":" + str(job["revision"]),
                {"job_id": job_id, "request": job["data"]},
                None,
                self.clock(),
                job["owner"],
                job["deadline_at"],
            )

    def release_generation(self, job_id, *, token):
        self._founder(token)
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._lock(conn, "budget")
            job = self._get(conn, "jobs", job_id, lock=True)
            effect = conn.execute(
                "SELECT * FROM outbox WHERE kind='generation' AND entity_id=%s ORDER BY submitted_at DESC NULLS FIRST LIMIT 1 FOR UPDATE",
                (job_id,),
            ).fetchone()
            if job["state"] != "budget_reserved" or (effect and effect["state"] != "pending"):
                raise RuleViolation(
                    "submitted or uncertain reservation requires provider reconciliation"
                )
            if effect:
                conn.execute("UPDATE outbox SET state='cancelled' WHERE id=%s", (effect["id"],))
            conn.execute("UPDATE jobs SET state='failed' WHERE id=%s", (job_id,))
            self._event(conn, uid("release"), "job", job_id, "unsubmitted_reservation_released", {})

    def revise_generation(self, job_id, proposal, approval_id):
        """Bounded in-concept repair; all prior spend/receipts remain in the ledger."""
        request = validated(GenerationRequest, proposal)
        self._sandbox_only(self.effects)
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._lock(conn, "budget")
            self._unpaused(conn, "generation")
            job = self._get(conn, "jobs", job_id, lock=True)
            order = self._get(conn, "orders", job["order_id"], lock=True)
            asset = conn.execute(
                "SELECT * FROM assets WHERE job_id=%s FOR UPDATE", (job_id,)
            ).fetchone()
            if not asset or job["state"] not in ("succeeded", "accepted") or job["revision"] >= 2:
                raise RuleViolation("no completed job eligible for bounded repair")
            if asset["qa_failures"] >= 2 or order["state"] in (
                "blocked",
                "refund_review",
                "closed",
                "cancelled",
            ):
                raise RuleViolation("recovery exhausted or order inactive")
            revision_requests = order["data"].get("revision_requests", {})
            revision_record = revision_requests.get(str(job["slot"]), {})
            customer_revision = bool(revision_record) and not revision_record.get("applied")
            failed_qa = asset["qa"] and not CreativeQA.model_validate(asset["qa"]).passes
            if not customer_revision and not failed_qa:
                raise RuleViolation("repair requires failed QA or included customer revision")
            if (
                request.order_id != job["order_id"]
                or request.slot != job["slot"]
                or request.concept_index != job["data"]["concept_index"]
            ):
                raise RuleViolation("new angle/product requires a new quote and buyer consent")
            brief = self._get(conn, "briefs", order["id"], "order_id")
            if (
                set(request.input_asset_hashes) - {a["sha256"] for a in brief["data"]["assets"]}
                or request.provider != "sandbox"
            ):
                raise RuleViolation("unauthorized media/provider")
            payload = {
                "job_id": job_id,
                "request": encoded(request),
                "revision": job["revision"] + 1,
            }
            self._approved(conn, approval_id, "generation_revision", payload)
            if request.max_cost_cents > self.budget(conn)["available_cents"]:
                raise RuleViolation("$250 hard cap exceeded by repair")
            conn.execute(
                "UPDATE jobs SET state='budget_reserved',revision=revision+1,reserved_cents=%s,data=%s,input_hash=%s,next_action_at=%s WHERE id=%s",
                (
                    request.max_cost_cents,
                    Jsonb(encoded(request)),
                    digest(encoded(request)),
                    self.clock(),
                    job_id,
                ),
            )
            if customer_revision:
                revision_requests[str(job["slot"])] = {**revision_record, "applied": True}
            conn.execute(
                "UPDATE orders SET state='rendering',data=data||%s,next_action_at=%s WHERE id=%s",
                (
                    Jsonb({"revision_requests": revision_requests}),
                    self.clock() + timedelta(minutes=15),
                    order["id"],
                ),
            )
            conn.execute("UPDATE assets SET qa=NULL,accepted=false WHERE job_id=%s", (job_id,))
            self._event(conn, uid("repair"), "job", job_id, "repair_budget_reserved", payload)
        return job_id

    def _validate_effect(self, conn, effect):
        self._sandbox_only(self.effects)
        if effect["kind"] == "email":
            self._unpaused(conn, "outbound")
            self._assert_gates(conn, EMAIL_GATES)
            batch = self._get(conn, "batches", effect["entity_id"])
            self._approved(
                conn, effect["approval_id"], "email_batch", batch["payload"], batch["version"]
            )
            m = effect["payload"]
            if m not in [{**x, "batch_id": batch["id"]} for x in batch["payload"]["messages"]]:
                raise RuleViolation("message differs from approved batch")
            p = self._get(conn, "prospects", m["prospect_id"])
            opp = self._get(conn, "opportunities", m.get("opportunity_id"))
            if (
                p["contact"] != m["recipient"]
                or conn.execute(
                    "SELECT 1 FROM suppressions WHERE contact=%s", (p["contact"],)
                ).fetchone()
                or opp["data"].get("reply_evidence")
                or opp["state"] in ("lost", "suppressed", "blocked")
            ):
                raise RuleViolation("recipient suppressed, replied or no longer eligible")
            local = self.clock().astimezone(ZoneInfo(p["data"]["recipient_timezone"]))
            if local.weekday() >= 5 or not 9 <= local.hour < 17:
                raise RuleViolation("outside recipient business hours")
            if m["attempt"] == 0:
                start = self.clock().replace(hour=0, minute=0, second=0, microsecond=0)
                count = conn.execute(
                    "SELECT count(*) AS n FROM outbox WHERE kind='email' AND payload->>'attempt'='0' AND state IN ('submitted','uncertain','completed') AND submitted_at>=%s",
                    (start,),
                ).fetchone()["n"]
                if count >= 20:
                    raise RuleViolation("daily new outbound cap reached")
            elif not opp["data"].get("first_sent_at"):
                raise RuleViolation("follow-up without original send")
        elif effect["kind"] == "generation":
            self._unpaused(conn, "generation")
            job = self._get(conn, "jobs", effect["entity_id"], lock=True)
            order = self._get(conn, "orders", job["order_id"])
            payment = self._get(conn, "payments", order["payment_id"])
            if (
                job["state"] != "budget_reserved"
                or payment["status"] != "verified"
                or order["state"] in ("blocked", "cancelled", "refund_review", "closed")
            ):
                raise RuleViolation("generation no longer eligible")
        elif effect["kind"] == "delivery":
            order = self._get(conn, "orders", effect["entity_id"])
            payment = self._get(conn, "payments", order["payment_id"])
            if payment["status"] != "verified" or order["state"] != "qa_review":
                raise RuleViolation("delivery no longer eligible")
            self._approved(conn, effect["approval_id"], "delivery", effect["payload"])

    def dispatch(self, effect_id, *, crash_after_effect=False):
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            effect = self._get(conn, "outbox", effect_id, lock=True)
            if effect["state"] == "completed":
                return effect["receipt"]
            if effect["state"] != "pending":
                raise RuleViolation(
                    "effect is quarantined, cancelled or already submitted; reconcile first"
                )
            if effect["due_at"] > self.clock():
                raise RuleViolation("effect is not due")
            self._validate_effect(conn, effect)
            conn.execute(
                "UPDATE outbox SET state='submitted',submitted_at=%s,lease_until=%s WHERE id=%s",
                (self.clock(), self.clock() + timedelta(minutes=5), effect_id),
            )
            if effect["kind"] == "generation":
                conn.execute(
                    "UPDATE jobs SET state='submitted',attempts=attempts+1 WHERE id=%s",
                    (effect["entity_id"],),
                )
            self._event(
                conn,
                uid("attempt"),
                "outbox",
                effect_id,
                "submission_attempted",
                {"operation_key": effect["operation_key"]},
            )
        try:
            receipt = self.effects.execute(
                effect["kind"], effect["payload"], effect["operation_key"]
            )
        except Exception as exc:
            with self.db.transaction() as conn:
                self._lock(conn, "effects")
                conn.execute("UPDATE outbox SET state='uncertain' WHERE id=%s", (effect_id,))
                if effect["kind"] == "generation":
                    conn.execute(
                        "UPDATE jobs SET state='uncertain' WHERE id=%s", (effect["entity_id"],)
                    )
                self._event(
                    conn,
                    uid("uncertain"),
                    "outbox",
                    effect_id,
                    "provider_uncertain",
                    {"error_class": type(exc).__name__},
                )
            raise RuleViolation(
                "provider outcome uncertain; reservation retained; reconciliation required"
            ) from exc
        if crash_after_effect:
            raise SimulatedCrash("crash after remote effect, before local receipt")
        return self._finish(effect_id, receipt)

    def _finish(self, effect_id, receipt):
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._lock(conn, "budget")
            effect = self._get(conn, "outbox", effect_id, lock=True)
            if effect["state"] == "completed":
                return effect["receipt"]
            if (
                effect["state"] not in ("submitted", "uncertain")
                or receipt.get("operation_key") != effect["operation_key"]
                or receipt.get("payload_hash") != digest(effect["payload"])
                or receipt.get("kind") != effect["kind"]
                or not receipt.get("simulated")
            ):
                raise RuleViolation("invalid provider receipt binding")
            if effect["kind"] == "generation":
                job = self._get(conn, "jobs", effect["entity_id"], lock=True)
                charge = receipt.get("actual_cents")
                if type(charge) is not int or not 0 <= charge <= job["reserved_cents"]:
                    conn.execute("UPDATE outbox SET state='uncertain' WHERE id=%s", (effect_id,))
                    conn.execute("UPDATE jobs SET state='uncertain' WHERE id=%s", (job["id"],))
                    self._event(
                        conn,
                        uid("overrun"),
                        "job",
                        job["id"],
                        "charge_outside_quote",
                        {"receipt": receipt},
                    )
                    return {"blocked": "provider charge outside bounded quote; reconcile manually"}
                conn.execute(
                    "UPDATE jobs SET state='succeeded',actual_cents=actual_cents+%s,next_action_at=%s WHERE id=%s",
                    (charge, self.clock(), job["id"]),
                )
                asset_id = uid("asset")
                conn.execute(
                    "INSERT INTO assets(id,job_id,order_id,slot,data) VALUES(%s,%s,%s,%s,%s) ON CONFLICT(job_id) DO UPDATE SET data=EXCLUDED.data,qa=NULL,accepted=false",
                    (
                        asset_id,
                        job["id"],
                        job["order_id"],
                        job["slot"],
                        Jsonb(
                            {
                                "provider_receipt": receipt,
                                "request_hash": job["input_hash"],
                                "rights_brief": job["order_id"],
                                "simulated": True,
                            }
                        ),
                    ),
                )
                conn.execute(
                    "UPDATE orders SET state='qa_review',next_action_at=%s WHERE id=%s",
                    (self.clock(), job["order_id"]),
                )
            elif effect["kind"] == "email":
                m = effect["payload"]
                opp = self._get(conn, "opportunities", m.get("opportunity_id"), lock=True)
                sent_at = datetime.fromisoformat(receipt["occurred_at"])
                if sent_at.tzinfo is None:
                    raise RuleViolation("provider receipt timestamp must be timezone-aware")
                update = {"last_sent_at": sent_at.isoformat(), "last_attempt": m["attempt"]}
                if m["attempt"] == 0:
                    update["first_sent_at"] = sent_at.isoformat()
                    if opp["state"] == "awaiting_send_approval":
                        self._transition(conn, opp, "contacted")
                prospect = self._get(conn, "prospects", m["prospect_id"])
                anchor = (
                    sent_at
                    if m["attempt"] == 0
                    else datetime.fromisoformat(opp["data"]["first_sent_at"])
                )
                next_action = business_day(
                    anchor,
                    3 if m["attempt"] == 0 else 7 if m["attempt"] == 1 else 12,
                    prospect["data"]["recipient_timezone"],
                )
                conn.execute(
                    "UPDATE opportunities SET data=data||%s,next_action_at=%s WHERE id=%s",
                    (Jsonb(update), next_action, opp["id"]),
                )
            elif effect["kind"] == "delivery":
                conn.execute(
                    "UPDATE orders SET state='customer_review',delivered_at=COALESCE(delivered_at,%s),next_action_at=%s WHERE id=%s",
                    (self.clock(), self.clock() + timedelta(days=1), effect["entity_id"]),
                )
            conn.execute(
                "UPDATE outbox SET state='completed',receipt=%s,lease_until=NULL WHERE id=%s",
                (Jsonb(receipt), effect_id),
            )
            self._event(
                conn,
                "receipt:" + effect["operation_key"],
                "outbox",
                effect_id,
                "receipt_confirmed",
                receipt,
            )
        return receipt

    def reconcile(self, effect_id):
        self._sandbox_only(self.effects)
        effect = self.db.one("SELECT * FROM outbox WHERE id=%s", (effect_id,))
        if not effect:
            raise RuleViolation("effect missing")
        if effect["state"] == "completed":
            return effect["receipt"]
        if effect["state"] not in ("submitted", "uncertain"):
            raise RuleViolation("effect not awaiting reconciliation")
        receipt = self.effects.lookup(effect["operation_key"])
        if not receipt:
            # Missing lookup is not proof that an external call did not occur.
            raise RuleViolation("no authoritative receipt; remain quarantined, never blind retry")
        return self._finish(effect_id, receipt)

    def qa_asset(self, asset_id, proposal):
        qa = validated(CreativeQA, proposal)
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            asset = self._get(conn, "assets", asset_id, lock=True)
            order = self._get(conn, "orders", asset["order_id"], lock=True)
            if order["state"] not in ("qa_review", "revision_requested", "rendering"):
                raise RuleViolation("asset is not awaiting QA")
            if asset["qa_failures"] >= 2:
                raise RuleViolation("QA recovery exhausted; founder intervention required")
            conn.execute(
                "UPDATE assets SET qa=%s,qa_failures=qa_failures+%s WHERE id=%s",
                (Jsonb(encoded(qa)), 0 if qa.passes else 1, asset_id),
            )
            if qa.passes:
                conn.execute("UPDATE jobs SET state='accepted' WHERE id=%s", (asset["job_id"],))
            elif asset["qa_failures"] + 1 >= 2:
                blocker = {
                    "reason": "two QA failures",
                    "owner": order["owner"],
                    "recovery_action": "human intervention, customer extension or refund review",
                    "deadline": self.clock().isoformat(),
                }
                conn.execute(
                    "UPDATE orders SET state='blocked',data=data||%s,next_action_at=%s WHERE id=%s",
                    (Jsonb({"blocker": blocker}), self.clock(), order["id"]),
                )
            self._event(
                conn,
                uid("qa"),
                "asset",
                asset_id,
                "qa_passed" if qa.passes else "qa_failed",
                encoded(qa),
            )
        return qa.passes

    def delivery_payload(self, order_id, copy, rationale):
        if not copy.strip() or not rationale.strip():
            raise RuleViolation("captions/copy and concept rationale required")
        assets = self.db.all("SELECT * FROM assets WHERE order_id=%s ORDER BY slot", (order_id,))
        if len(assets) != 2 or any(
            not a["qa"] or not CreativeQA.model_validate(a["qa"]).passes for a in assets
        ):
            raise RuleViolation("two conforming QA assets required; no image substitution")
        for asset in assets:
            try:
                self.store.get(asset["data"]["provider_receipt"]["asset"]["sha256"])
            except (FileNotFoundError, ValueError) as exc:
                raise RuleViolation(
                    "private delivery asset missing or corrupt; restore the matching media store"
                ) from exc
        return {
            "order_id": order_id,
            "asset_ids": [a["id"] for a in assets],
            "asset_hashes": [a["data"]["provider_receipt"]["asset"]["sha256"] for a in assets],
            "copy": copy,
            "rationale": rationale,
            "export_package": {
                "format": "MP4",
                "aspect": "9:16",
                "seconds": "10-15",
                "provenance": True,
            },
            "simulated": True,
        }

    def deliver_order(self, payload, approval_id):
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            order = self._get(conn, "orders", payload["order_id"], lock=True)
            if any(
                not r.get("applied") for r in order["data"].get("revision_requests", {}).values()
            ):
                raise RuleViolation("requested included revisions remain unfulfilled")
            expected = self.delivery_payload(order["id"], payload["copy"], payload["rationale"])
            if expected != payload or order["state"] != "qa_review":
                raise RuleViolation("delivery differs from QA scope")
            self._approved(conn, approval_id, "delivery", payload)
            return self._enqueue(
                conn,
                "delivery",
                order["id"],
                "delivery:"
                + order["id"]
                + ":"
                + str(order["revision_1"])
                + ":"
                + str(order["revision_2"]),
                payload,
                approval_id,
                self.clock(),
                order["owner"],
                order["deadline_at"],
            )

    def request_revision(self, order_id, slot, evidence):
        if slot not in (1, 2) or len(evidence) < 10:
            raise RuleViolation("slot and in-scope revision request evidence required")
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            order = self._get(conn, "orders", order_id, lock=True)
            if (
                order["state"] not in ("customer_review", "revision_requested")
                or not order["delivered_at"]
                or self.clock() > order["delivered_at"] + timedelta(days=7)
            ):
                raise RuleViolation("outside revision window or invalid order stage")
            field = "revision_" + str(slot)
            if order[field] >= 1:
                raise RuleViolation(
                    "included revision already used; new quote and explicit consent required"
                )
            requests = order["data"].get("revision_requests", {})
            requests[str(slot)] = {"slot": slot, "evidence": evidence, "applied": False}
            conn.execute(
                "UPDATE orders SET "
                + field
                + "="
                + field
                + "+1,state='revision_requested',data=data||%s,next_action_at=%s WHERE id=%s",
                (Jsonb({"revision_requests": requests}), self.clock(), order_id),
            )
            self._event(
                conn,
                uid("revision"),
                "order",
                order_id,
                "revision_requested",
                {"slot": slot, "evidence": evidence},
            )

    def record_acceptance(self, order_id, slots, evidence):
        if not slots or set(slots) - {1, 2} or len(evidence) < 10:
            raise RuleViolation("customer acceptance evidence required")
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            order = self._get(conn, "orders", order_id, lock=True)
            if order["state"] not in ("customer_review", "revision_requested"):
                raise RuleViolation("delivery required before acceptance")
            for slot in slots:
                conn.execute(
                    "UPDATE assets SET accepted=true WHERE order_id=%s AND slot=%s",
                    (order_id, slot),
                )
            count = conn.execute(
                "SELECT count(*) n FROM assets WHERE order_id=%s AND accepted=true", (order_id,)
            ).fetchone()["n"]
            if count == 2:
                conn.execute(
                    "UPDATE orders SET state='closed',next_action_at=%s WHERE id=%s",
                    (self.clock() + timedelta(days=7), order_id),
                )
            self._event(
                conn,
                uid("acceptance"),
                "order",
                order_id,
                "customer_accepted",
                {"slots": slots, "evidence": evidence},
            )

    def refund_review(self, order_id, *, token):
        self._founder(token)
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            self._get(conn, "orders", order_id, lock=True)
            n = conn.execute(
                "SELECT count(*) n FROM assets WHERE order_id=%s AND accepted=true", (order_id,)
            ).fetchone()["n"]
            amount = 49900 if n == 0 else 24950 if n == 1 else 0
            if amount:
                conn.execute(
                    "UPDATE orders SET state='refund_review',next_action_at=%s WHERE id=%s",
                    (self.clock(), order_id),
                )
            self._event(
                conn,
                uid("refund_review"),
                "order",
                order_id,
                "refund_proposed",
                {"amount_cents": amount, "requires_legal_terms_and_provider_operation": True},
            )
            return {
                "order_id": order_id,
                "proposed_cents": amount,
                "status": "review_only_no_refund_initiated",
            }

    def record_payment_problem(self, order_id, status, evidence, *, token):
        self._founder(token)
        if status not in ("refunded", "disputed") or len(evidence) < 10:
            raise RuleViolation("verified provider evidence required")
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            order = self._get(conn, "orders", order_id, lock=True)
            conn.execute("UPDATE payments SET status=%s WHERE id=%s", (status, order["payment_id"]))
            conn.execute(
                "UPDATE orders SET state='blocked',data=data||%s,next_action_at=%s WHERE id=%s",
                (
                    Jsonb(
                        {
                            "blocker": {
                                "reason": status,
                                "owner": order["owner"],
                                "recovery_action": "founder reconcile provider record",
                                "deadline": self.clock().isoformat(),
                            }
                        }
                    ),
                    self.clock(),
                    order_id,
                ),
            )
            conn.execute(
                "UPDATE outbox SET state='cancelled' WHERE state='pending' AND (entity_id=%s OR entity_id IN (SELECT id FROM jobs WHERE order_id=%s))",
                (order_id, order_id),
            )
            self._event(
                conn,
                uid("payment_problem"),
                "order",
                order_id,
                status,
                {"provider_evidence": evidence},
            )

    def feedback(
        self,
        order_id,
        acceptance_notes,
        *,
        result_data=None,
        result_evidence=None,
        human_minutes=0,
        payment_fee_cents=0,
        other_cost_cents=0,
        refunds_cents=0,
        hourly_rate_cents=0,
    ):
        if result_data and not result_evidence:
            raise RuleViolation("actual campaign results require independent customer evidence")
        if any(
            type(x) is not int or x < 0
            for x in (
                human_minutes,
                payment_fee_cents,
                other_cost_cents,
                refunds_cents,
                hourly_rate_cents,
            )
        ):
            raise RuleViolation("costs must be nonnegative integer units")
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            order = self._get(conn, "orders", order_id)
            if order["state"] not in ("closed", "customer_review", "revision_requested"):
                raise RuleViolation("feedback requires delivered output")
            spend = conn.execute(
                "SELECT COALESCE(sum(actual_cents),0) n FROM jobs WHERE order_id=%s", (order_id,)
            ).fetchone()["n"]
            total = (
                payment_fee_cents
                + other_cost_cents
                + refunds_cents
                + spend
                + (human_minutes * hourly_rate_cents // 60)
            )
            data = {
                "acceptance_notes": acceptance_notes,
                "campaign_results": result_data,
                "result_evidence": result_evidence,
                "learning_basis": "customer-reported campaign"
                if result_data
                else "acceptance only",
                "retention_next_action": {
                    "owner": order["owner"],
                    "next_action_at": (self.clock() + timedelta(days=3)).isoformat(),
                    "action": "review actual feedback and propose fresh hypotheses; no automatic send",
                },
                "human_minutes": human_minutes,
                "payment_fee_cents": payment_fee_cents,
                "other_cost_cents": other_cost_cents,
                "refunds_cents": refunds_cents,
                "media_cents": spend,
                "estimated_labor_cents": human_minutes * hourly_rate_cents // 60,
                "contribution_cents": 49900 - total,
                "simulated": self.mode == "sandbox",
            }
            ident = uid("feedback")
            conn.execute(
                "INSERT INTO feedback(id,order_id,data) VALUES(%s,%s,%s)",
                (ident, order_id, Jsonb(data)),
            )
            self._event(conn, ident, "order", order_id, "feedback_recorded", data)
        return data

    def save_research_record(self, kind, proposal):
        models = {"MarketCandidate": MarketCandidate, "CreativePattern": CreativePattern}
        if kind not in models:
            raise RuleViolation("research records cannot mutate business authority")
        record = validated(models[kind], proposal)
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            ident = uid("record")
            conn.execute(
                "INSERT INTO records(id,kind,data,owner,next_action_at,deadline_at) VALUES(%s,%s,%s,%s,%s,%s)",
                (
                    ident,
                    kind,
                    Jsonb(encoded(record)),
                    record.owner,
                    record.next_action_at,
                    record.deadline_at,
                ),
            )
            self._event(
                conn,
                ident,
                "record",
                ident,
                "research_recorded",
                {"kind": kind, "source": record.source},
            )
        return ident

    def repeat_opportunity(self, order_id, buyer_interest_evidence):
        if len(buyer_interest_evidence) < 10:
            raise RuleViolation("actual returning-buyer interest evidence required")
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            order = self._get(conn, "orders", order_id)
            if order["state"] != "closed":
                raise RuleViolation("complete and accept original order before a repeat offer")
            offer = self._get(conn, "offers", order["data"]["offer_id"])
            original = self._get(conn, "opportunities", offer["opportunity_id"])
            p = self._get(conn, "prospects", original["prospect_id"])
            if conn.execute(
                "SELECT 1 FROM suppressions WHERE contact=%s", (p["contact"],)
            ).fetchone():
                raise RuleViolation(
                    "marketing remains globally suppressed; no automatic repeat campaign"
                )
            ident = uid("opportunity")
            data = {
                "repeat_of_order": order_id,
                "reply_evidence": buyer_interest_evidence,
                "replied_at": self.clock().isoformat(),
            }
            conn.execute(
                "INSERT INTO opportunities(id,prospect_id,state,data,owner,next_action_at,deadline_at) VALUES(%s,%s,'replied',%s,%s,%s,%s)",
                (
                    ident,
                    p["id"],
                    Jsonb(data),
                    order["owner"],
                    self.clock() + timedelta(hours=24),
                    self.clock() + timedelta(days=2),
                ),
            )
            self._event(conn, ident, "opportunity", ident, "returning_buyer_interest", data)
        return ident

    def watchdog(self):
        stamp = self.clock()
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            stale = conn.execute(
                "SELECT * FROM outbox WHERE state='submitted' AND lease_until<%s FOR UPDATE",
                (stamp,),
            ).fetchall()
            for item in stale:
                conn.execute("UPDATE outbox SET state='uncertain' WHERE id=%s", (item["id"],))
                if item["kind"] == "generation":
                    conn.execute(
                        "UPDATE jobs SET state='uncertain' WHERE id=%s", (item["entity_id"],)
                    )
                self._event(
                    conn, uid("stale"), "outbox", item["id"], "stale_submission_quarantined", {}
                )
            blockers = []
            for table in ("opportunities", "orders", "jobs", "batches"):
                rows = conn.execute(
                    "SELECT * FROM " + table + " WHERE next_action_at<%s OR deadline_at<%s",
                    (stamp, stamp),
                ).fetchall()
                for row in rows:
                    if row.get("state") in (
                        "closed",
                        "lost",
                        "suppressed",
                        "cancelled",
                        "accepted",
                        "failed",
                    ):
                        continue
                    blockers.append(
                        {
                            "entity_type": table,
                            "entity_id": row["id"],
                            "owner": row["owner"],
                            "reason": "overdue next action or deadline",
                            "deadline": row["deadline_at"].isoformat(),
                            "recovery_action": "review and reconcile; communicate any customer extension in writing",
                        }
                    )
            uncertain = conn.execute("SELECT * FROM outbox WHERE state='uncertain'").fetchall()
            for row in uncertain:
                blockers.append(
                    {
                        "entity_type": "outbox",
                        "entity_id": row["id"],
                        "owner": row["owner"],
                        "reason": "provider outcome uncertain",
                        "deadline": row["deadline_at"].isoformat(),
                        "recovery_action": "authoritative provider reconciliation; never blind retry",
                    }
                )
            pending = conn.execute(
                "SELECT * FROM outbox WHERE state IN ('pending','blocked') AND due_at<%s", (stamp,)
            ).fetchall()
            for row in pending:
                blockers.append(
                    {
                        "entity_type": "outbox",
                        "entity_id": row["id"],
                        "owner": row["owner"],
                        "reason": "due effect pending; approval/gate/cap review required",
                        "deadline": row["deadline_at"].isoformat(),
                        "recovery_action": "review exact approval, provider readiness, suppression and cap; do not bypass safeguards",
                    }
                )
            expired = conn.execute(
                "SELECT id,expires_at FROM approvals WHERE state='pending' AND expires_at<%s",
                (stamp,),
            ).fetchall()
            blockers += [
                {
                    "entity_type": "approval",
                    "entity_id": r["id"],
                    "owner": self.founder_actor,
                    "reason": "approval expired",
                    "deadline": r["expires_at"].isoformat(),
                    "recovery_action": "review and create fresh exact-payload approval",
                }
                for r in expired
            ]
            report = {
                "at": stamp.isoformat(),
                "blockers": blockers,
                "stale_submissions": len(stale),
            }
            ident = uid("watchdog")
            conn.execute("INSERT INTO reports(id,data) VALUES(%s,%s)", (ident, Jsonb(report)))
            self._event(conn, ident, "report", ident, "watchdog", report)
        return report

    def health(self):
        try:
            version = self.db.one("SELECT max(version) AS version FROM schema_version")["version"]
            return {
                "database": "ready",
                "schema_version": version,
                "mode": self.mode,
                "live_effects": "blocked",
            }
        except Exception:
            return {"database": "blocked", "mode": self.mode, "effects": "halted"}

    def readiness(self):
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            records = conn.execute(
                "SELECT * FROM gates WHERE expires_at>%s", (self.clock(),)
            ).fetchall()
        return {
            "mode": self.mode,
            "outbound": "blocked",
            "payment": "blocked",
            "media": "blocked",
            "production": "blocked",
            "reason": "only sandbox adapters tested; external account approvals and real smoke absent",
            "evidence_recorded": [
                {
                    "gate": r["name"],
                    "simulated": r["evidence"].get("simulated", False),
                    "expires_at": r["expires_at"].isoformat(),
                }
                for r in records
            ],
            "required_gates": {
                "outbound": EMAIL_GATES,
                "payment": COMMERCIAL_GATES,
                "media": MEDIA_GATES,
            },
            "nixkit_workflow": "located: its-nix/kit; integration plan recorded; real end-to-end acceptance pending",
        }

    def daily_status(self):
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            funnel = conn.execute(
                "SELECT p.cohort,o.state,count(*) n FROM prospects p JOIN opportunities o ON o.prospect_id=p.id GROUP BY p.cohort,o.state ORDER BY p.cohort,o.state"
            ).fetchall()
            sent = conn.execute(
                "SELECT p.cohort,count(*) n FROM outbox x JOIN prospects p ON p.id=x.payload->>'prospect_id' WHERE x.kind='email' AND x.state='completed' GROUP BY p.cohort"
            ).fetchall()
            payments = conn.execute(
                "SELECT count(*) n,COALESCE(sum(amount_cents),0) cents FROM payments WHERE status='verified'"
            ).fetchone()
            accepted = conn.execute("SELECT count(*) n FROM assets WHERE accepted=true").fetchone()[
                "n"
            ]
            profit = conn.execute(
                "SELECT COALESCE(sum((data->>'contribution_cents')::bigint),0) cents FROM (SELECT DISTINCT ON (order_id) * FROM feedback ORDER BY order_id,created_at DESC) latest"
            ).fetchone()["cents"]
            internal_tests = conn.execute(
                "SELECT state,count(*) n FROM internal_tests GROUP BY state ORDER BY state"
            ).fetchall()
            controlled_mail_tests = conn.execute(
                "SELECT data->>'state' state,count(*) n FROM records WHERE kind='ControlledMailTest' "
                "GROUP BY data->>'state' ORDER BY data->>'state'"
            ).fetchall()
        data = {
            "at": self.clock().isoformat(),
            "report_timezone": "Asia/Jerusalem",
            "mode": self.mode,
            "funnel": funnel,
            "sent": sent,
            "verified_transactions": payments["n"],
            "sandbox_revenue_cents": payments["cents"] if self.mode == "sandbox" else 0,
            "collected_live_revenue_cents": 0,
            "budget": self.budget(),
            "internal_tests": internal_tests,
            "controlled_mail_tests": controlled_mail_tests,
            "accepted_ads": accepted,
            "estimated_contribution_cents": int(profit),
            "readiness": self.readiness(),
            "exceptions": self.watchdog()["blockers"],
        }
        with self.db.transaction() as conn:
            self._lock(conn, "effects")
            ident = uid("daily")
            conn.execute("INSERT INTO reports(id,data) VALUES(%s,%s)", (ident, Jsonb(data)))
            self._event(conn, ident, "report", ident, "daily_status", data)
            self._enqueue(
                conn,
                "report",
                ident,
                "report:" + ident,
                {"report_id": ident, "data": data},
                None,
                self.clock(),
                "operator",
                self.clock() + timedelta(hours=24),
            )
        return data
