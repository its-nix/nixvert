CREATE TABLE IF NOT EXISTS schema_version (version integer PRIMARY KEY, installed_at timestamptz NOT NULL DEFAULT now());
INSERT INTO schema_version(version) VALUES(1) ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS settings (key text PRIMARY KEY, value jsonb NOT NULL);
INSERT INTO settings VALUES ('pause_outbound','false'),('pause_generation','false'),('budget_cap_cents','25000') ON CONFLICT DO NOTHING;
CREATE TABLE IF NOT EXISTS gates (name text PRIMARY KEY, evidence jsonb NOT NULL, actor text NOT NULL, verified_at timestamptz NOT NULL, expires_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS events (
 id bigserial PRIMARY KEY, operation_id text NOT NULL UNIQUE, entity_type text NOT NULL, entity_id text NOT NULL,
 kind text NOT NULL, payload jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
CREATE OR REPLACE FUNCTION reject_event_change() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'events are append-only'; END; $$;
DROP TRIGGER IF EXISTS events_immutable ON events;
CREATE TRIGGER events_immutable BEFORE UPDATE OR DELETE ON events FOR EACH ROW EXECUTE FUNCTION reject_event_change();
CREATE TABLE IF NOT EXISTS prospects (
 id text PRIMARY KEY, business_key text NOT NULL UNIQUE, contact text NOT NULL UNIQUE,
 cohort text NOT NULL, score integer NOT NULL CHECK(score BETWEEN 0 AND 100), data jsonb NOT NULL,
 owner text NOT NULL, next_action_at timestamptz NOT NULL, deadline_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS suppressions (contact text PRIMARY KEY, reason text NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS opportunities (
 id text PRIMARY KEY, prospect_id text NOT NULL UNIQUE REFERENCES prospects(id), state text NOT NULL,
 data jsonb NOT NULL DEFAULT '{}', owner text NOT NULL, next_action_at timestamptz NOT NULL, deadline_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS records (
 id text PRIMARY KEY, kind text NOT NULL, data jsonb NOT NULL, owner text NOT NULL,
 next_action_at timestamptz NOT NULL, deadline_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS approvals (
 id text PRIMARY KEY, effect text NOT NULL, version integer NOT NULL, payload jsonb NOT NULL, digest text NOT NULL,
 state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','approved','rejected','revoked')),
 actor text, policy_version text NOT NULL, expires_at timestamptz NOT NULL, decided_at timestamptz);
CREATE TABLE IF NOT EXISTS batches (
 id text PRIMARY KEY, approval_id text NOT NULL REFERENCES approvals(id), version integer NOT NULL,
 payload jsonb NOT NULL, owner text NOT NULL, next_action_at timestamptz NOT NULL, deadline_at timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS offers (
 id text PRIMARY KEY, opportunity_id text NOT NULL UNIQUE REFERENCES opportunities(id), terms_version text NOT NULL,
 accepted_at timestamptz NOT NULL, data jsonb NOT NULL);
CREATE TABLE IF NOT EXISTS payments (
 id text PRIMARY KEY, provider text NOT NULL, tx_id text NOT NULL, event_id text NOT NULL, offer_id text NOT NULL UNIQUE REFERENCES offers(id),
 amount_cents integer NOT NULL CHECK(amount_cents=49900), currency text NOT NULL CHECK(currency='USD'), status text NOT NULL,
 evidence jsonb NOT NULL, verified_at timestamptz NOT NULL, UNIQUE(provider,tx_id), UNIQUE(provider,event_id));
CREATE TABLE IF NOT EXISTS orders (
 id text PRIMARY KEY, payment_id text NOT NULL UNIQUE REFERENCES payments(id), state text NOT NULL, data jsonb NOT NULL,
 owner text NOT NULL, next_action_at timestamptz NOT NULL, deadline_at timestamptz NOT NULL,
 brief_approved_at timestamptz, delivery_deadline timestamptz, delivered_at timestamptz,
 revision_1 integer NOT NULL DEFAULT 0 CHECK(revision_1 BETWEEN 0 AND 1), revision_2 integer NOT NULL DEFAULT 0 CHECK(revision_2 BETWEEN 0 AND 1));
CREATE TABLE IF NOT EXISTS briefs (
 order_id text PRIMARY KEY REFERENCES orders(id), data jsonb NOT NULL, approval_id text NOT NULL REFERENCES approvals(id));
CREATE TABLE IF NOT EXISTS concepts (
 order_id text PRIMARY KEY REFERENCES orders(id), data jsonb NOT NULL, approval_id text NOT NULL REFERENCES approvals(id));
CREATE TABLE IF NOT EXISTS jobs (
 id text PRIMARY KEY, order_id text NOT NULL REFERENCES orders(id), slot integer NOT NULL CHECK(slot IN (1,2)), input_hash text NOT NULL,
 data jsonb NOT NULL, state text NOT NULL, reserved_cents integer NOT NULL CHECK(reserved_cents>=0),
 actual_cents integer NOT NULL DEFAULT 0 CHECK(actual_cents>=0), revision integer NOT NULL DEFAULT 0, attempts integer NOT NULL DEFAULT 0,
 owner text NOT NULL, next_action_at timestamptz NOT NULL, deadline_at timestamptz NOT NULL,
 UNIQUE(order_id,slot));
CREATE TABLE IF NOT EXISTS assets (
 id text PRIMARY KEY, job_id text NOT NULL UNIQUE REFERENCES jobs(id), order_id text NOT NULL REFERENCES orders(id),
 slot integer NOT NULL CHECK(slot IN (1,2)), data jsonb NOT NULL, qa jsonb, qa_failures integer NOT NULL DEFAULT 0,
 accepted boolean NOT NULL DEFAULT false, UNIQUE(order_id,slot));
CREATE TABLE IF NOT EXISTS outbox (
 id text PRIMARY KEY, kind text NOT NULL CHECK(kind IN ('email','generation','delivery','report')), entity_id text NOT NULL,
 operation_key text NOT NULL UNIQUE, payload jsonb NOT NULL, approval_id text REFERENCES approvals(id),
 state text NOT NULL CHECK(state IN ('pending','submitted','uncertain','completed','cancelled','blocked')),
 receipt jsonb, submitted_at timestamptz, due_at timestamptz NOT NULL, lease_until timestamptz,
 owner text NOT NULL, deadline_at timestamptz NOT NULL);
CREATE INDEX IF NOT EXISTS outbox_due ON outbox(state,due_at);
CREATE TABLE IF NOT EXISTS feedback (
 id text PRIMARY KEY, order_id text NOT NULL REFERENCES orders(id), data jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS reports (id text PRIMARY KEY, data jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
-- Sandbox provider ledger models a separate provider's durable idempotency store.
-- This table is never evidence of a real external effect or real spend.
CREATE TABLE IF NOT EXISTS sandbox_provider_effects (
 operation_key text PRIMARY KEY, kind text NOT NULL, payload_hash text NOT NULL, receipt jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now());
-- A returning buyer can have a new opportunity; one active sales cycle per business.
ALTER TABLE opportunities DROP CONSTRAINT IF EXISTS opportunities_prospect_id_key;
ALTER TABLE opportunities ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now();
CREATE UNIQUE INDEX IF NOT EXISTS opportunity_one_active ON opportunities(prospect_id) WHERE state NOT IN ('converted','lost','suppressed');

-- Discovery is separate from verified prospects; seeds have no effect authority.
CREATE TABLE IF NOT EXISTS discovery_candidates (
 id text PRIMARY KEY,
 business_key text NOT NULL UNIQUE,
 state text NOT NULL CHECK(state IN ('pending','promoted','archived')),
 data jsonb NOT NULL,
 sources jsonb NOT NULL,
 assessment jsonb,
 promotion jsonb,
 updated_at timestamptz NOT NULL
);
INSERT INTO schema_version(version) VALUES(2) ON CONFLICT DO NOTHING;

-- Independent of orders/payments: a grant authorizes just one exact internal test.
CREATE TABLE IF NOT EXISTS internal_tests (
 id text PRIMARY KEY, approval_id text NOT NULL UNIQUE REFERENCES approvals(id),
 payload jsonb NOT NULL, state text NOT NULL CHECK(state IN ('authorized','budget_reserved','submitted','uncertain','succeeded','failed','cancelled')),
 reserved_cents integer NOT NULL DEFAULT 0 CHECK(reserved_cents>=0),
 actual_cents integer NOT NULL DEFAULT 0 CHECK(actual_cents>=0),
 receipt jsonb
);
INSERT INTO schema_version(version) VALUES(3) ON CONFLICT DO NOTHING;
CREATE UNIQUE INDEX IF NOT EXISTS internal_test_provider_job ON internal_tests ((payload->>'provider'),(receipt->>'provider_job_id')) WHERE receipt IS NOT NULL;
