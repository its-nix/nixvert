"""Validated proposals. These models confer no approval/effect authority."""

from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator


def now():
    return datetime.now(timezone.utc)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    source: str = Field(min_length=1)
    observed_at: AwareDatetime
    owner: str = Field(min_length=1)
    next_action_at: AwareDatetime
    deadline_at: AwareDatetime


class MarketCandidate(Record):
    cohort: Literal["performance-agencies", "dtc-ecommerce", "local-services"]
    observations: list[str] = Field(min_length=1)
    economic_hypothesis: str


class Prospect(Record):
    business_key: str = Field(min_length=3)
    business_name: str = Field(min_length=1)
    contact: str
    contact_source: str = Field(pattern=r"^https://")
    legitimate_business_contact: Literal[True]
    recipient_timezone: str
    cohort: Literal["performance-agencies", "dtc-ecommerce", "local-services"]
    ad_observation: str = Field(min_length=10)
    active_advertiser: Literal[True]
    segment_fit: bool
    creative_opportunity: bool
    decision_maker_reachable: bool
    recurring_need: bool

    @field_validator("source")
    @classmethod
    def source_url(cls, value):
        if not value.startswith("https://"):
            raise ValueError("prospects require an HTTPS evidence source")
        return value

    @field_validator("contact")
    @classmethod
    def normalize_contact(cls, value):
        value = value.strip().lower()
        if (
            value.count("@") != 1
            or any(c in value for c in "\r\n <>")
            or "." not in value.split("@")[-1]
        ):
            raise ValueError("valid business email required")
        return value

    @field_validator("business_key")
    @classmethod
    def normalize_business(cls, value):
        value = value.strip().lower()
        hostname = urlsplit(value if "://" in value else "https://" + value).hostname
        if not hostname or "." not in hostname:
            raise ValueError("canonical business domain required")
        return hostname.removeprefix("www.").rstrip(".")

    @field_validator("recipient_timezone")
    @classmethod
    def valid_timezone(cls, value):
        ZoneInfo(value)
        return value

    @property
    def score(self):
        return sum(
            w
            for field, w in [
                ("active_advertiser", 25),
                ("segment_fit", 25),
                ("creative_opportunity", 20),
                ("decision_maker_reachable", 15),
                ("recurring_need", 15),
            ]
            if getattr(self, field)
        )


class Audit(Record):
    prospect_id: str
    observations: list[str] = Field(min_length=3, max_length=3)
    creative_hypothesis: str = Field(min_length=10)
    performance_evidence: Literal["unknown", "customer-reported"] = "unknown"
    evidence: list[str] = Field(min_length=1)


class OutreachDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prospect_id: str
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=20)
    sender: str
    postal_address: str = Field(min_length=10)
    advertisement_disclosure: str = Field(min_length=1)
    opt_out: str = Field(min_length=10)
    attempt: int = Field(default=0, ge=0, le=2)

    @field_validator("subject", "sender")
    @classmethod
    def no_header_injection(cls, value):
        if "\n" in value or "\r" in value:
            raise ValueError("header injection rejected")
        return value


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    effect: str
    payload: dict
    version: int = Field(ge=1)
    expires_at: AwareDatetime


class Offer(Record):
    opportunity_id: str
    price_cents: Literal[49900] = 49900
    currency: Literal["USD"] = "USD"
    videos: Literal[2] = 2
    duration: Literal["10-15s"] = "10-15s"
    revisions_per_video: Literal[1] = 1
    terms_version: str = Field(min_length=1)
    terms_url: str = Field(pattern=r"^https://")
    buyer_acceptance_evidence: str = Field(min_length=10)
    accepted_at: AwareDatetime


class PaymentEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: str
    tx_id: str = Field(min_length=1)
    event_id: str = Field(min_length=1)
    offer_id: str
    amount_cents: Literal[49900]
    currency: Literal["USD"]
    status: Literal["settled"]
    occurred_at: AwareDatetime


class Order(Record):
    payment_id: str
    scope_videos: Literal[2] = 2
    price_cents: Literal[49900] = 49900
    currency: Literal["USD"] = "USD"


class LicensedAsset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    uri: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    license_evidence: str = Field(min_length=10)
    customer_authorized: Literal[True]
    reuse_consent: bool = False


class CreativeBrief(Record):
    order_id: str
    product: str = Field(min_length=1)
    audience: str = Field(min_length=1)
    desired_action: str = Field(min_length=1)
    brand_guidelines: str = Field(min_length=1)
    approved_claims: dict[str, str] = Field(min_length=1)
    mandatory_disclosures: list[str]
    assets: list[LicensedAsset] = Field(min_length=1)
    customer_signoff_evidence: str = Field(min_length=10)


class Beat(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: float = Field(ge=0)
    end: float = Field(gt=0, le=15)
    visual: str = Field(min_length=1)
    text: str

    @model_validator(mode="after")
    def timing(self):
        if self.end <= self.start:
            raise ValueError("invalid shot timing")
        return self


class CreativeConcept(Record):
    order_id: str
    mechanism: str = Field(min_length=1)
    hook: str = Field(min_length=1)
    consumer_insight: str = Field(min_length=1)
    product_integration: str = Field(min_length=1)
    cta: str = Field(min_length=1)
    hypothesis: str = Field(min_length=10)
    beats: list[Beat] = Field(min_length=2)
    claim_keys: list[str]
    original: Literal[True]

    @model_validator(mode="after")
    def complete_timing(self):
        if self.beats[0].start != 0 or not 10 <= self.beats[-1].end <= 15:
            raise ValueError("storyboard must cover 10-15 seconds from zero")
        if any(a.end != b.start for a, b in zip(self.beats, self.beats[1:])):
            raise ValueError("storyboard beats must be contiguous")
        return self


class CreativePattern(Record):
    mechanism: str
    applicability: str
    contraindications: str
    provenance: str
    confidence: Literal[
        "hypothesis", "observed-attention", "customer-acceptance", "verified-campaign"
    ]
    rights_notes: str
    evidence: list[str] = Field(min_length=1)


class GenerationRequest(Record):
    order_id: str
    slot: int = Field(ge=1, le=2)
    provider: str
    model: str
    concept_index: int = Field(ge=0, le=2)
    max_cost_cents: int = Field(gt=0, le=25000)
    input_asset_hashes: list[str] = Field(min_length=1)
    prompt: str = Field(min_length=10)


class ControlledMailTest(BaseModel):
    """One controlled message; does not create a prospect or commercial order."""

    model_config = ConfigDict(extra="forbid")
    purpose: Literal["controlled_mail_test"]
    provider: Literal["hostinger-mail"]
    mailbox_id: str = Field(pattern=r"^AC[A-Za-z0-9]+$")
    sender: str = Field(min_length=1, max_length=512)
    recipient: str = Field(min_length=3, max_length=320)
    operation_key: str = Field(pattern=r"^[\x21-\x7e]{1,255}$")
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=20, max_length=50000)
    owner: str = Field(min_length=1, max_length=255)
    expires_at: AwareDatetime

    def message(self):
        return self.model_dump(include={"sender", "recipient", "subject", "body"})


class InternalTestGrant(BaseModel):
    """One exact real-cost request; conveys no commercial or sending authority."""

    model_config = ConfigDict(extra="forbid")
    purpose: Literal["internal_test"]
    advertiser: str = Field(min_length=3)
    assets: list[LicensedAsset] = Field(min_length=1)
    recipient_allowlist: list[str] = Field(min_length=1)
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    request: dict = Field(min_length=1)
    quote_reference: str = Field(min_length=1)
    max_cost_cents: int = Field(strict=True, gt=0, le=25000)
    currency: Literal["USD"]
    owner: str = Field(min_length=1)
    expires_at: AwareDatetime

    @field_validator("recipient_allowlist")
    @classmethod
    def exact_recipients(cls, values):
        for value in values:
            if value != Prospect.normalize_contact(value):
                raise ValueError("recipient addresses must be canonical")
        if len(set(values)) != len(values):
            raise ValueError("duplicate recipients")
        return values


class InternalTestReceipt(BaseModel):
    """Account-backed adapter or founder reconciliation, never a sandbox receipt."""

    model_config = ConfigDict(extra="forbid")
    operation_key: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    request_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    provider_job_id: str = Field(min_length=1)
    reference: str = Field(min_length=10)
    simulated: Literal[False]
    state: Literal["uncertain", "succeeded", "failed"]
    actual_cents: int | None = Field(strict=True, ge=0)

    @model_validator(mode="after")
    def known_final_cost(self):
        if (self.state == "uncertain") != (self.actual_cents is None):
            raise ValueError("terminal receipt needs exact cost; unknown cost stays uncertain")
        return self


RUBRIC = {
    "hook",
    "relevance",
    "story",
    "original_integration",
    "fidelity",
    "claim_safety",
    "pacing",
    "clarity",
    "cta",
}


class CreativeQA(BaseModel):
    model_config = ConfigDict(extra="forbid")
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    duration_seconds: float = Field(ge=0)
    mime_type: Literal["video/mp4"]
    claims_supported: bool
    rights_verified: bool
    no_material_defect: bool
    text_legible: bool
    audio_intelligible: bool
    rubric_reasons: dict[str, str]
    inspector: str = Field(min_length=1)
    evidence: str = Field(min_length=10)

    @field_validator("rubric_reasons")
    @classmethod
    def all_reasons(cls, value):
        if set(value) != RUBRIC or any(not v.strip() for v in value.values()):
            raise ValueError("all creative rubric reasons are required")
        return value

    @property
    def passes(self):
        return (
            self.width * 16 == self.height * 9
            and 10 <= self.duration_seconds <= 15
            and all(
                (
                    self.claims_supported,
                    self.rights_verified,
                    self.no_material_defect,
                    self.text_legible,
                    self.audio_intelligible,
                )
            )
        )


class DeliveryReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: str
    provider_id: str
    operation_key: str
    asset_ids: list[str] = Field(min_length=2, max_length=2)
    delivered_at: AwareDatetime
    evidence: str
