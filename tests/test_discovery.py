from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from nixvert.discovery import Discovery, review_report
from nixvert.worker import RuleViolation


def seed(clock, **overrides):
    at = clock[0]
    return {
        "business_name": "Example Brand",
        "website": "https://www.example.com/products?campaign=one",
        "cohort": "dtc-ecommerce",
        "source": "https://example.com/about",
        "source_observation": "The official website sells its own cookware products.",
        "observed_at": at.isoformat(),
        "owner": "growth",
        "next_action_at": (at + timedelta(days=1)).isoformat(),
        "deadline_at": (at + timedelta(days=2)).isoformat(),
        **overrides,
    }


def review(clock, **overrides):
    fact = {
        "url": "https://www.facebook.com/ads/library/?id=1234567890",
        "observed_at": clock[0].isoformat(),
        "observation": "Reviewed the brand identity and an ad marked active in the library.",
    }
    return {
        "reviewed_by": "growth-reviewer",
        "active_advertiser": fact,
        "segment_fit": {**fact, "url": "https://example.com/products"},
        "creative_opportunity": None,
        "decision_maker_reachable": None,
        "recurring_need": None,
        "contact": "Marketing@Example.com",
        "contact_source": {**fact, "url": "https://example.com/contact"},
        "legitimate_business_contact": True,
        "recipient_timezone": "America/New_York",
        **overrides,
    }


def test_seed_is_not_a_verified_advertiser_or_prospect(worker, clock):
    discovery = Discovery(worker)
    item = discovery.add(seed(clock))
    listed = discovery.queue()[0]
    assert listed["id"] == item["id"]
    assert listed["score"] == 0
    assert "active_advertiser" in listed["missing"]
    assert worker.db.one("SELECT count(*) n FROM prospects")["n"] == 0
    assert worker.db.one("SELECT count(*) n FROM outbox")["n"] == 0


def test_business_dedup_preserves_all_sources(worker, clock):
    discovery = Discovery(worker)
    first = discovery.add(seed(clock))
    second = discovery.add(
        seed(clock, website="https://example.com/", source="https://example.com/contact")
    )
    assert first["id"] == second["id"]
    assert len(discovery.queue()[0]["sources"]) == 2
    assert worker.db.one("SELECT count(*) n FROM discovery_candidates")["n"] == 1


def test_search_link_cannot_be_used_as_active_ad_evidence(worker, clock):
    discovery = Discovery(worker)
    item = discovery.add(seed(clock))
    proposal = review(clock)
    proposal["active_advertiser"]["url"] = "https://www.facebook.com/ads/library/?q=Example"
    with pytest.raises(ValueError, match="specific advertiser page or ad"):
        discovery.review(item["id"], proposal)


def test_explicit_reviews_score_and_promote_once_without_sending(worker, clock):
    discovery = Discovery(worker)
    item = discovery.add(seed(clock))
    assessed = discovery.review(item["id"], review(clock))
    assert assessed["score"] == 50
    assert assessed["missing"] == []
    result = discovery.promote(item["id"])
    assert discovery.promote(item["id"]) == result
    prospect = worker.db.one("SELECT * FROM prospects WHERE id=%s", (result["prospect_id"],))
    assert prospect["business_key"] == "example.com"
    assert prospect["contact"] == "marketing@example.com"
    assert prospect["score"] == 50
    assert worker.db.one("SELECT count(*) n FROM prospects")["n"] == 1
    assert worker.db.one("SELECT count(*) n FROM opportunities")["n"] == 1
    assert worker.db.one("SELECT count(*) n FROM outbox")["n"] == 0


def test_staleness_and_global_suppression_are_rechecked_at_promotion(worker, clock):
    discovery = Discovery(worker)
    item = discovery.add(seed(clock))
    discovery.review(item["id"], review(clock))
    clock[0] += timedelta(days=31)
    with pytest.raises(RuleViolation, match="active_advertiser"):
        discovery.promote(item["id"])
    clock[0] -= timedelta(days=31)
    worker.suppress_contact("marketing@example.com", "controlled opt-out")
    with pytest.raises(RuleViolation, match="suppressed"):
        discovery.promote(item["id"])
    assert worker.db.one("SELECT count(*) n FROM prospects")["n"] == 0


def test_reimport_does_not_reopen_archived_or_promoted_records(worker, clock):
    discovery = Discovery(worker)
    item = discovery.add(seed(clock))
    discovery.archive(item["id"], "No suitable business contact found")
    discovery.add(seed(clock))
    assert discovery.queue(state="archived")[0]["id"] == item["id"]
    with pytest.raises(RuleViolation, match="archived"):
        discovery.promote(item["id"])


def test_future_evidence_and_credential_urls_are_rejected(worker, clock):
    discovery = Discovery(worker)
    with pytest.raises(ValueError):
        discovery.add(seed(clock, website="https://user:secret@example.com/"))
    item = discovery.add(seed(clock))
    proposal = review(clock)
    proposal["active_advertiser"]["observed_at"] = (clock[0] + timedelta(days=1)).isoformat()
    with pytest.raises(RuleViolation, match="future"):
        discovery.review(item["id"], proposal)


def test_concurrent_promotion_has_one_prospect_and_one_opportunity(worker, clock):
    discovery = Discovery(worker)
    item = discovery.add(seed(clock))
    discovery.review(item["id"], review(clock))
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: discovery.promote(item["id"]), range(3)))
    assert results[0] == results[1] == results[2]
    assert worker.db.one("SELECT count(*) n FROM prospects")["n"] == 1
    assert worker.db.one("SELECT count(*) n FROM opportunities")["n"] == 1
    discovery.add(seed(clock))
    assert discovery.queue(state="promoted")[0]["promotion"] == results[0]


def test_report_escapes_untrusted_source_content(worker, clock):
    discovery = Discovery(worker)
    discovery.add(seed(clock, business_name='<img src=x onerror="alert(1)">'))
    report = review_report(discovery.queue())
    assert "<img src=x" not in report
    assert "&lt;img" in report
    assert "default-src 'none'" in report
    assert "Still needed:" in report
