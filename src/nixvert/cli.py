import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .business_email import MailUncertain
from .controlled_mail import ControlledMailTests
from .db import Database
from .discovery import COHORTS, Discovery, discovery_plan, review_report
from .models import now
from .research import research_links
from .sandbox import sandbox_smoke
from .worker import RuleViolation, Worker


def load(path):
    return json.loads(Path(path).read_text())


def controlled_mail_runner(worker):
    names = (
        "NIXVERT_MAIL_TOKEN_FILE",
        "NIXVERT_CONTROLLED_MAIL_SENDER",
        "NIXVERT_CONTROLLED_MAIL_RECIPIENT",
    )
    if any(not os.environ.get(name) for name in names):
        raise RuleViolation(
            "controlled mailbox token file, sender and recipient must be configured"
        )
    return ControlledMailTests(
        worker,
        token_file=os.environ[names[0]],
        controlled_sender=os.environ[names[1]],
        controlled_recipient=os.environ[names[2]],
        state_dir=os.environ.get("NIXVERT_MAIL_STATE_DIR", "state/controlled-mail"),
    )


def main():
    parser = argparse.ArgumentParser(
        description="Nixvert deterministic operations; live adapters fail closed"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("discovery-plan", help="public research work queue; no API or database required")
    for command in ("discover-candidate", "import-candidates"):
        p = sub.add_parser(command)
        p.add_argument("file")
    p = sub.add_parser("review-candidate")
    p.add_argument("id")
    p.add_argument("file")
    p = sub.add_parser("discovery-queue")
    p.add_argument("--state", choices=["pending", "promoted", "archived", "all"], default="pending")
    p.add_argument("--cohort", choices=COHORTS)
    p = sub.add_parser("discovery-report")
    p.add_argument("--output", type=Path, required=True)
    p = sub.add_parser("promote-candidate")
    p.add_argument("id")
    p = sub.add_parser("archive-candidate")
    p.add_argument("id")
    p.add_argument("reason")
    for command in (
        "migrate",
        "health",
        "readiness",
        "daily-status",
        "watchdog",
        "budget",
        "worker-loop",
    ):
        p = sub.add_parser(command)
        if command == "worker-loop":
            p.add_argument("--interval", type=int, default=30)
    p = sub.add_parser("sandbox-smoke")
    p.add_argument("--suffix", required=True)
    p.add_argument("--at", help="explicit simulated timezone-aware business-hour clock")
    p = sub.add_parser("approve")
    p.add_argument("approval_id")
    p.add_argument("digest")
    p.add_argument("decision", choices=["approved", "rejected"])
    p = sub.add_parser("request-approval")
    p.add_argument("effect")
    p.add_argument("file")
    p.add_argument("--expires-at", required=True)
    p = sub.add_parser("set-gate")
    p.add_argument("name")
    p.add_argument("file")
    p.add_argument("--expires-at", required=True)
    for command in ("send-controlled-mail", "reconcile-controlled-mail"):
        p = sub.add_parser(command)
        p.add_argument("id")
    p = sub.add_parser("record-controlled-mail-reply")
    p.add_argument("id")
    p.add_argument("uid", type=int)
    for command in ("pause-outbound", "pause-generation", "resume-outbound", "resume-generation"):
        sub.add_parser(command)
    for command in (
        "dispatch",
        "reconcile",
        "send-approved",
        "submit-generation",
        "release-generation",
        "refund-review",
        "release-internal-test",
    ):
        p = sub.add_parser(command)
        p.add_argument("id")
    for command in ("add-prospect", "record-audit", "reserve-generation", "feedback"):
        p = sub.add_parser(command)
        p.add_argument("file")
        if command == "reserve-generation":
            p.add_argument("--internal-test-id")
    p = sub.add_parser("authorize-internal-test")
    p.add_argument("file")
    p.add_argument("approval_id")
    p = sub.add_parser("reconcile-internal-test")
    p.add_argument("id")
    p.add_argument("file")
    p = sub.add_parser("transition")
    p.add_argument("id")
    p.add_argument("state")
    p = sub.add_parser("record-reply")
    p.add_argument("id")
    p.add_argument("evidence")
    p.add_argument("--bounce", action="store_true")
    p = sub.add_parser("suppress-contact")
    p.add_argument("contact")
    p.add_argument("reason")
    p = sub.add_parser("create-outreach-batch")
    p.add_argument("file")
    p.add_argument("--expires-at", required=True)
    for command in ("accept-offer", "approve-brief"):
        p = sub.add_parser(command)
        p.add_argument("file")
        p.add_argument("approval_id")
    p = sub.add_parser("approve-concepts")
    p.add_argument("order_id")
    p.add_argument("file")
    p.add_argument("approval_id")
    p = sub.add_parser("record-verified-payment")
    p.add_argument("file")
    p.add_argument("signature")
    p = sub.add_parser("revise-generation")
    p.add_argument("job_id")
    p.add_argument("file")
    p.add_argument("approval_id")
    p = sub.add_parser("save-research-record")
    p.add_argument("kind", choices=["MarketCandidate", "CreativePattern"])
    p.add_argument("file")
    p = sub.add_parser("repeat-opportunity")
    p.add_argument("order_id")
    p.add_argument("evidence")
    p = sub.add_parser("import-asset")
    p.add_argument("file")
    p = sub.add_parser("qa-asset")
    p.add_argument("id")
    p.add_argument("file")
    p = sub.add_parser("delivery-payload")
    p.add_argument("order_id")
    p.add_argument("copy_file")
    p.add_argument("rationale_file")
    p = sub.add_parser("deliver-order")
    p.add_argument("file")
    p.add_argument("approval_id")
    p = sub.add_parser("request-revision")
    p.add_argument("order_id")
    p.add_argument("slot", type=int)
    p.add_argument("evidence")
    p = sub.add_parser("record-acceptance")
    p.add_argument("order_id")
    p.add_argument("evidence")
    p.add_argument("--slots", type=int, nargs="+", required=True)
    p = sub.add_parser(
        "research-links", help="generate public research links offline; no API or database required"
    )
    p.add_argument("--advertiser", required=True)
    p.add_argument("--website")
    p.add_argument("--country", default="US")
    args = parser.parse_args()
    if args.command == "discovery-plan":
        print(json.dumps(discovery_plan(), indent=2))
        return
    if args.command == "research-links":
        try:
            result = research_links(args.advertiser, args.website, args.country)
        except ValueError as exc:
            parser.error(str(exc))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    db = Database()
    worker = Worker(db, mode=os.environ.get("NIXVERT_MODE", "sandbox"))
    # This separate token is read only by the founder CLI process, never agent proposals.
    token = os.environ.get("NIXVERT_FOUNDER_TOKEN")
    c = args.command
    try:
        if c == "migrate":
            db.migrate()
            result = db.one("SELECT max(version) AS schema_version FROM schema_version")
        elif c == "discover-candidate":
            result = Discovery(worker).add(load(args.file))
        elif c == "import-candidates":
            proposals = load(args.file)
            if not isinstance(proposals, list) or len(proposals) > 100:
                raise ValueError("import requires a JSON list of at most 100 candidates")
            # Individual receipts make successful rows visible if a later row fails.
            result = []
            for index, proposal in enumerate(proposals):
                try:
                    result.append({"index": index, **Discovery(worker).add(proposal)})
                except ValueError as exc:
                    result.append({"index": index, "error": str(exc)})
            print(json.dumps(result, indent=2))
            if any("error" in row for row in result):
                raise SystemExit(2)
            return
        elif c == "review-candidate":
            result = Discovery(worker).review(args.id, load(args.file))
        elif c == "discovery-queue":
            result = Discovery(worker).queue(args.state, args.cohort)
        elif c == "discovery-report":
            rows = Discovery(worker).queue(state="all")
            args.output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as report:
                report.write(review_report(rows))
            result = {"output": str(args.output), "candidates": len(rows), "sent": 0}
        elif c == "promote-candidate":
            result = Discovery(worker).promote(args.id)
        elif c == "archive-candidate":
            result = Discovery(worker).archive(args.id, args.reason)
        elif c in ("health", "readiness", "watchdog", "budget"):
            result = getattr(worker, c.replace("-", "_"))()
        elif c == "daily-status":
            result = worker.daily_status()
        elif c == "sandbox-smoke":
            if args.at:
                if worker.mode != "sandbox":
                    raise RuleViolation("simulated clock only in sandbox")
                stamp = datetime.fromisoformat(args.at)
                if stamp.tzinfo is None:
                    raise RuleViolation("simulated clock must be timezone aware")
                worker.clock = lambda: stamp
                worker.effects.clock = worker.clock
            result = sandbox_smoke(worker, token, args.suffix)
        elif c == "approve":
            result = worker.approve(args.approval_id, args.digest, args.decision, token=token)
        elif c == "request-approval":
            result = worker.request_approval(
                args.effect, load(args.file), datetime.fromisoformat(args.expires_at)
            )
        elif c == "set-gate":
            result = worker.set_gate(
                args.name, load(args.file), datetime.fromisoformat(args.expires_at), token=token
            )
        elif c == "send-controlled-mail":
            result = controlled_mail_runner(worker).send(args.id, token=token)
        elif c == "reconcile-controlled-mail":
            result = controlled_mail_runner(worker).reconcile(args.id, token=token)
        elif c == "record-controlled-mail-reply":
            result = controlled_mail_runner(worker).record_reply(args.id, args.uid, token=token)
        elif c.startswith(("pause-", "resume-")):
            result = worker.pause(c.split("-")[1], c.startswith("pause-"), token=token)
        elif c in ("dispatch", "reconcile", "send-approved", "submit-generation"):
            result = getattr(worker, c.replace("-", "_"))(args.id)
        elif c in ("release-generation", "refund-review", "release-internal-test"):
            result = getattr(worker, c.replace("-", "_"))(args.id, token=token)
        elif c == "authorize-internal-test":
            result = worker.authorize_internal_test(load(args.file), args.approval_id)
        elif c == "reconcile-internal-test":
            result = worker.reconcile_internal_test(args.id, load(args.file), token=token)
        elif c == "reserve-generation":
            result = worker.reserve_generation(
                load(args.file), internal_test_id=args.internal_test_id
            )
        elif c in ("add-prospect", "record-audit"):
            result = getattr(worker, c.replace("-", "_"))(load(args.file))
        elif c == "transition":
            result = worker.transition_opportunity(args.id, args.state)
        elif c == "record-reply":
            result = worker.record_reply(args.id, args.evidence, bounce=args.bounce)
        elif c == "suppress-contact":
            result = worker.suppress_contact(args.contact, args.reason)
        elif c == "create-outreach-batch":
            result = worker.create_outreach_batch(
                load(args.file), datetime.fromisoformat(args.expires_at)
            )
        elif c in ("accept-offer", "approve-brief"):
            result = getattr(worker, c.replace("-", "_"))(load(args.file), args.approval_id)
        elif c == "approve-concepts":
            result = worker.approve_concepts(args.order_id, load(args.file), args.approval_id)
        elif c == "record-verified-payment":
            result = worker.record_verified_payment(Path(args.file).read_bytes(), args.signature)
        elif c == "revise-generation":
            result = worker.revise_generation(args.job_id, load(args.file), args.approval_id)
        elif c == "save-research-record":
            result = worker.save_research_record(args.kind, load(args.file))
        elif c == "repeat-opportunity":
            result = worker.repeat_opportunity(args.order_id, args.evidence)
        elif c == "import-asset":
            result = worker.store.put(Path(args.file).read_bytes())
        elif c == "qa-asset":
            result = worker.qa_asset(args.id, load(args.file))
        elif c == "delivery-payload":
            result = worker.delivery_payload(
                args.order_id,
                Path(args.copy_file).read_text(),
                Path(args.rationale_file).read_text(),
            )
        elif c == "deliver-order":
            result = worker.deliver_order(load(args.file), args.approval_id)
        elif c == "request-revision":
            result = worker.request_revision(args.order_id, args.slot, args.evidence)
        elif c == "record-acceptance":
            result = worker.record_acceptance(args.order_id, args.slots, args.evidence)
        elif c == "feedback":
            result = worker.feedback(**load(args.file))
        elif c == "worker-loop":
            if args.interval < 1:
                parser.error("interval must be positive")
            db.migrate()
            while True:
                try:
                    # Claims/leases are in PostgreSQL; multiple worker processes are safe.
                    if not db.one(
                        "SELECT 1 FROM reports WHERE data ? 'stale_submissions' AND created_at>now()-interval '15 minutes'"
                    ):
                        worker.watchdog()
                    local = now().astimezone(ZoneInfo("Asia/Jerusalem"))
                    if local.hour >= 18 and not db.one(
                        "SELECT 1 FROM reports WHERE data ? 'report_timezone' AND (created_at AT TIME ZONE 'Asia/Jerusalem')::date=%s",
                        (local.date(),),
                    ):
                        worker.daily_status()
                    for row in db.all(
                        "SELECT id FROM outbox WHERE state='pending' AND due_at<=%s ORDER BY due_at LIMIT 50",
                        (now(),),
                    ):
                        try:
                            worker.dispatch(row["id"])
                        except RuleViolation:
                            pass  # Durable pending/uncertain records stay visible to watchdog.
                except Exception as exc:
                    # No database => no effects. Independent host monitor must alert.
                    print(
                        json.dumps({"worker": "halted", "error_class": type(exc).__name__}),
                        flush=True,
                    )
                time.sleep(args.interval)
        else:
            parser.error("unsupported command")
        print(json.dumps(result if result is not None else {"ok": True}, default=str, indent=2))
        if c == "health" and result.get("database") != "ready":
            raise SystemExit(1)
    except (RuleViolation, ValueError, MailUncertain) as exc:
        print(json.dumps({"error": str(exc)}))
        raise SystemExit(2)


if __name__ == "__main__":
    main()
