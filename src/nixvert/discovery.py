"""Evidence-backed discovery inbox. Seeds never imply verified advertising or contact rights."""

import html
import ipaddress
from datetime import timedelta
from typing import Literal
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

from .models import Prospect, Record
from .research import research_links
from .worker import RuleViolation, encoded, uid, validated

COHORTS = ("performance-agencies", "dtc-ecommerce", "local-services")
WEIGHTS = {
    "active_advertiser": 25,
    "segment_fit": 25,
    "creative_opportunity": 20,
    "decision_maker_reachable": 15,
    "recurring_need": 15,
}


def public_url(value):
    p = urlsplit(value.strip())
    if p.scheme != "https" or not p.hostname or p.username is not None or p.password is not None:
        raise ValueError("public HTTPS URL without credentials required")
    if "." not in p.hostname or p.hostname.endswith((".local", ".localhost")):
        raise ValueError("public hostname required")
    try:
        ipaddress.ip_address(p.hostname)
    except ValueError:
        return value.strip()
    raise ValueError("use a business hostname, not an IP address")


class Seed(Record):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    business_name: str = Field(min_length=1, max_length=160)
    website: str
    cohort: Literal["performance-agencies", "dtc-ecommerce", "local-services"]
    source_observation: str = Field(min_length=10)

    _urls = field_validator("website", "source")(public_url)

    @property
    def business_key(self):
        return urlsplit(self.website).hostname.lower().removeprefix("www.").rstrip(".")


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    url: str
    observed_at: AwareDatetime
    observation: str = Field(min_length=10)
    _url = field_validator("url")(public_url)


class Review(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    reviewed_by: str = Field(min_length=1)
    active_advertiser: Evidence | None = None
    segment_fit: Evidence | None = None
    creative_opportunity: Evidence | None = None
    decision_maker_reachable: Evidence | None = None
    recurring_need: Evidence | None = None
    contact: str | None = None
    contact_source: Evidence | None = None
    legitimate_business_contact: bool = False
    recipient_timezone: str | None = None

    @field_validator("contact")
    @classmethod
    def contact_email(cls, value):
        return Prospect.normalize_contact(value) if value is not None else None

    @field_validator("recipient_timezone")
    @classmethod
    def timezone(cls, value):
        if value is not None:
            ZoneInfo(value)
        return value


def discovery_plan():
    queries = {
        "performance-agencies": [
            "US ecommerce paid social agency creative production contact",
            "US performance marketing agency Meta creative services",
        ],
        "dtc-ecommerce": [
            "US direct to consumer brand product launch partnerships contact",
            "US ecommerce brand Meta video ads",
        ],
        "local-services": [
            "US dental implant practice financing consultation",
            "US home remodeling company consultation service areas",
        ],
    }
    return {
        "country": "US",
        "target_per_cohort": 20,
        "network_requests": 0,
        "instructions": "Use permissible search/browser sources; save dated factual seeds. "
        "Review specific active ads and legitimate business contacts before promotion. "
        "Do not infer ROAS, guess emails, scrape blocked platforms or send outreach.",
        "cohorts": [
            {
                "cohort": c,
                "queries": [
                    {"query": q, "url": "https://www.google.com/search?" + urlencode({"q": q})}
                    for q in queries[c]
                ],
            }
            for c in COHORTS
        ],
    }


def review_report(rows):
    """Offline consumer view; all candidate/source content is escaped, never executable."""

    def esc(value):
        return html.escape(str(value), quote=True)

    cards = []
    for row in rows:
        links = " · ".join(
            f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(name.replace("_", " "))}</a>'
            for name, url in row["links"].items()
        )
        sources = "".join(
            f'<li><a href="{esc(source["url"])}">Source</a> · {esc(source["observed_at"])}'
            f" — {esc(source['observation'])}</li>"
            for source in row["sources"]
        )
        cards.append(
            f'<article><div class="meta">{esc(row["cohort"])} · {esc(row["state"])}</div>'
            f"<h2>{esc(row['business_name'])}</h2><b>{row['score']}/100 evidence-backed score</b>"
            f"<p>Still needed: {esc(', '.join(row['missing']) or 'Ready for CRM review; no send permission')}</p>"
            f"<p>{links}</p><ul>{sources}</ul><small>Owner: {esc(row['owner'])} · "
            f"Next action: {esc(row['next_action_at'])} · ID: {esc(row['id'])}</small></article>"
        )
    return (
        """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>Nixvert advertiser discovery</title><style>
*{box-sizing:border-box}body{margin:0;background:#f5f5ef;color:#172b36;font:16px/1.6 system-ui,sans-serif}
main{max-width:1080px;margin:auto;padding:40px 24px}h1{font-size:clamp(32px,5vw,54px);line-height:1.1;letter-spacing:-1.5px}
h2{margin:8px 0;font-size:23px}a{color:#006c61;overflow-wrap:anywhere}.meta,small{color:#536b76;font-size:12px}
.notice{border-left:4px solid #006c61;background:#e9f1e9;padding:20px;margin:24px 0}
article{background:white;border:1px solid #d8dfdc;border-radius:16px;padding:24px;margin:18px 0;overflow-wrap:anywhere}
li{font-size:14px}ul{padding-left:20px}small{display:block}a:focus-visible{outline:3px solid #147eaa}
</style></head><body><main><div class="meta">NIX / ADVERTISER DISCOVERY</div>
<h1>Research candidates.<br>Verify before contacting.</h1>
<div class="notice">This is a dated research snapshot, not a live dashboard. Website observations and search links do not prove active advertising, buying intent or performance. No one has been contacted. Scores reflect cited reviewer assertions. Missing evidence blocks CRM promotion; promotion never authorizes sending.</div>
"""
        + "".join(cards)
        + "</main></body></html>"
    )


class Discovery:
    def __init__(self, worker):
        self.worker, self.db = worker, worker.db

    def add(self, proposal):
        seed = validated(Seed, proposal)
        if seed.observed_at > self.worker.clock() + timedelta(minutes=5):
            raise RuleViolation("discovery observation cannot be in the future")
        source = {
            "url": seed.source,
            "observed_at": seed.observed_at.isoformat(),
            "observation": seed.source_observation,
        }
        with self.db.transaction() as conn:
            self.worker._lock(conn, "effects")
            row = conn.execute(
                "SELECT * FROM discovery_candidates WHERE business_key=%s FOR UPDATE",
                (seed.business_key,),
            ).fetchone()
            if row:
                sources = row["sources"]
                if source not in sources:
                    sources.append(source)
                    conn.execute(
                        "UPDATE discovery_candidates SET sources=%s,updated_at=%s WHERE id=%s",
                        (Jsonb(sources), self.worker.clock(), row["id"]),
                    )
                    self.worker._event(
                        conn,
                        uid("source"),
                        "candidate",
                        row["id"],
                        "candidate_source_added",
                        source,
                    )
                return {"id": row["id"], "created": False, "state": row["state"]}
            ident = uid("candidate")
            conn.execute(
                "INSERT INTO discovery_candidates(id,business_key,state,data,sources,updated_at) "
                "VALUES(%s,%s,'pending',%s,%s,%s)",
                (
                    ident,
                    seed.business_key,
                    Jsonb(encoded(seed)),
                    Jsonb([source]),
                    self.worker.clock(),
                ),
            )
            self.worker._event(
                conn,
                ident,
                "candidate",
                ident,
                "candidate_discovered",
                {"business_key": seed.business_key, "cohort": seed.cohort},
            )
            return {"id": ident, "created": True, "state": "pending"}

    def _summary(self, conn, row):
        seed = Seed.model_validate(row["data"])
        review = Review.model_validate(row["assessment"] or {"reviewed_by": "not-reviewed"})
        stamp = self.worker.clock()

        def fresh(e):
            return e is not None and stamp - timedelta(
                days=30
            ) <= e.observed_at <= stamp + timedelta(minutes=5)

        factors = {k: fresh(getattr(review, k)) for k in WEIGHTS}
        missing = [k for k in ("active_advertiser", "segment_fit") if not factors[k]]
        if not review.contact:
            missing.append("business_contact")
        if not fresh(review.contact_source):
            missing.append("contact_source")
        if not review.legitimate_business_contact:
            missing.append("legitimate_business_contact")
        if not review.recipient_timezone:
            missing.append("recipient_timezone")
        if (
            review.contact
            and conn.execute(
                "SELECT 1 FROM suppressions WHERE contact=%s", (review.contact,)
            ).fetchone()
        ):
            missing.append("globally_suppressed")
        return {
            "id": row["id"],
            "business_key": row["business_key"],
            "business_name": seed.business_name,
            "cohort": seed.cohort,
            "state": row["state"],
            "score": sum(WEIGHTS[k] for k, v in factors.items() if v),
            "factors": factors,
            "missing": missing,
            "contact": review.contact,
            "sources": row["sources"],
            "assessment": row["assessment"],
            "owner": seed.owner,
            "next_action_at": seed.next_action_at.isoformat(),
            "deadline_at": seed.deadline_at.isoformat(),
            "links": research_links(seed.business_name, seed.website)["links"],
            "promotion": row["promotion"],
            "note": "Scores reflect reviewer assertions with dated citations, not independent API verification. "
            "A CRM prospect is not permission to send.",
        }

    def review(self, ident, proposal):
        review = validated(Review, proposal)
        facts = [getattr(review, k) for k in WEIGHTS] + [review.contact_source]
        if any(e and e.observed_at > self.worker.clock() + timedelta(minutes=5) for e in facts):
            raise RuleViolation("review evidence cannot be in the future")
        if review.active_advertiser:
            p = urlsplit(review.active_advertiser.url)
            query = parse_qs(p.query)
            meta = (
                p.hostname.lower().removeprefix("www.") == "facebook.com"
                and "/ads/library" in p.path
            )
            if (meta and not (query.get("id") or query.get("view_all_page_id"))) or (
                p.hostname.lower().removeprefix("www.")
                in {"google.com", "bing.com", "duckduckgo.com"}
            ):
                raise ValueError(
                    "active-ad evidence requires a specific advertiser page or ad, not a search link"
                )
        with self.db.transaction() as conn:
            self.worker._lock(conn, "effects")
            row = self.worker._get(conn, "discovery_candidates", ident, lock=True)
            if row["state"] != "pending":
                raise RuleViolation("only pending discovery candidates can be reviewed")
            row["assessment"] = encoded(review)
            conn.execute(
                "UPDATE discovery_candidates SET assessment=%s,updated_at=%s WHERE id=%s",
                (Jsonb(row["assessment"]), self.worker.clock(), ident),
            )
            self.worker._event(
                conn,
                uid("review"),
                "candidate",
                ident,
                "candidate_reviewed",
                {"reviewed_by": review.reviewed_by, "assessment": row["assessment"]},
            )
            return self._summary(conn, row)

    def queue(self, state="pending", cohort=None):
        if state not in {"pending", "promoted", "archived", "all"} or (
            cohort and cohort not in COHORTS
        ):
            raise ValueError("invalid discovery queue filter")
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT * FROM discovery_candidates WHERE (%s='all' OR state=%s) "
                "AND (%s::text IS NULL OR data->>'cohort'=%s) ORDER BY business_key",
                (state, state, cohort, cohort),
            ).fetchall()
            return sorted(
                [self._summary(conn, row) for row in rows],
                key=lambda x: (-x["score"], x["business_key"]),
            )

    def promote(self, ident):
        with self.db.transaction() as conn:
            self.worker._lock(conn, "effects")
            row = self.worker._get(conn, "discovery_candidates", ident, lock=True)
            if row["state"] == "promoted":
                return row["promotion"]
            if row["state"] == "archived":
                raise RuleViolation("archived candidate cannot be promoted")
            summary = self._summary(conn, row)
            if summary["missing"]:
                raise RuleViolation("candidate needs review: " + ", ".join(summary["missing"]))
            review = Review.model_validate(row["assessment"])
            seed = Seed.model_validate(row["data"])
            if conn.execute(
                "SELECT 1 FROM prospects WHERE business_key=%s OR contact=%s",
                (row["business_key"], review.contact),
            ).fetchone():
                raise RuleViolation(
                    "business or contact already exists in CRM; review the existing record"
                )
            proposal = {
                k: v for k, v in encoded(seed).items() if k not in {"website", "source_observation"}
            }
            proposal.update(
                business_key=row["business_key"],
                contact=review.contact,
                contact_source=review.contact_source.url,
                legitimate_business_contact=True,
                recipient_timezone=review.recipient_timezone,
                source=review.active_advertiser.url,
                observed_at=review.active_advertiser.observed_at.isoformat(),
                ad_observation=review.active_advertiser.observation,
                **summary["factors"],
            )
            # One transaction and advisory lock: promotion cannot leave an orphan prospect.
            result = self.worker._insert_prospect(conn, validated(Prospect, proposal))
            conn.execute(
                "UPDATE discovery_candidates SET state='promoted',promotion=%s,updated_at=%s WHERE id=%s",
                (Jsonb(result), self.worker.clock(), ident),
            )
            self.worker._event(
                conn, uid("promote"), "candidate", ident, "candidate_promoted", result
            )
            return result

    def archive(self, ident, reason):
        if not reason.strip():
            raise ValueError("archive reason required")
        with self.db.transaction() as conn:
            self.worker._lock(conn, "effects")
            row = self.worker._get(conn, "discovery_candidates", ident, lock=True)
            if row["state"] == "promoted":
                raise RuleViolation("manage promoted prospects through the CRM workflow")
            conn.execute(
                "UPDATE discovery_candidates SET state='archived',updated_at=%s WHERE id=%s",
                (self.worker.clock(), ident),
            )
            self.worker._event(
                conn, uid("archive"), "candidate", ident, "candidate_archived", {"reason": reason}
            )
            return {"id": ident, "state": "archived"}
