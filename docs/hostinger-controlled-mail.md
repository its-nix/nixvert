# Hostinger controlled-mail integration

Status, 14 November 2026: the controlled provider and authenticated manual CLI path
exist. The actual saved token passed account preflight for exactly one approved
mailbox, and the live folder listing matches the documented contract. No email
has been sent. The exact test-message approval and account-backed round trip are
pending. The VPS and its generic worker remain sandbox-only; this change is in a
draft PR and is not deployed.

## Account and API findings

The official [Mail API OpenAPI document](https://api.mail.hostinger.com/openapi/openapi.json)
was retrieved successfully on 13 November. This is a separate API/token from the
Hostinger infrastructure API. Its documented contract establishes:

- `GET /api/v1/me` identifies accessible mailboxes. The adapter rejects a token
  whose reported mailbox set differs from the single configured mailbox.
- `POST /api/v1/mailboxes/{mailboxResourceId}/send` accepts plain text and a display
  name. Its documented 204 response is acceptance only, without a message ID;
  failures can happen later. It exposes neither a custom Message-ID/header field
  nor a sender-alias field. Use the approved primary mailbox, not an assumed alias.
- The special-use `\\Sent` folder and body search allow later reconciliation.
  Body, subject, sender/display name, recipient, message identity and timezone-aware
  date must match. Additional recipients/attachments, multiple matches and partial
  pages cannot establish a receipt. A Sent copy does not prove recipient delivery.
- Inbox envelopes expose `inReplyTo`, and the text endpoint does not change the
  Seen flag. Reply handling requires the exact sent message ID, controlled sender,
  mailbox recipient and journal-bound CRM prospect/opportunity. A reply cancels
  that opportunity's pending follow-ups; explicit first-line `no thanks`,
  `unsubscribe` or `stop` also enters
  global suppression. Other opt-outs/bounces need operator review; there is no
  semantic intent classifier or verified DSN ingestion in this slice.

The token form inspected on 12 November allows selected-mailbox scope but displays
all SMTP/IMAP actions and webhook management. It does not isolate `vert@` from the
general `lior@itsnix.cloud` mailbox. Lior approved proceeding with that scope and,
on 13 November, confirmed the owner-controlled test inbox. The
proposed display identity is `Lior at Nixvert`. Do not store credentials in this doc.

## Exact-message and uncertainty boundaries

`HostingerControlledMail` implements the provider's `execute`/`lookup` seam for
one configured operation and controlled recipient. Its four-field plain-text
payload contains `sender`, `recipient`, `subject` and `body`. The caller supplies
the digest of the approved payload; the body must already contain the unique
`reference(operation_key)` line. The adapter never adds tracking text or changes
an approved footer after hashing. It snapshots the caller's dictionary before
preflight so concurrent mutation cannot alter the submitted content.

**The supplied hash is a comparison value, not founder approval evidence.**
`ControlledMailTests` authenticates the founder and checks the exact
`controlled_mail_test` approval before invoking the provider. Independent operator
configuration fixes the sender and controlled recipient; a proposal cannot widen
them. Explicit live mode, unexpired packet/approval, pause and suppression checks
are required. The generic worker dispatcher still rejects this real provider.

Before HTTP submission, an exclusive 0600 journal file is written and fsynced,
including its containing 0700 directory. It binds the operation, payload and
mailbox. Existing, incomplete or ambiguous claims never cause another POST to
send. Restart recovery searches the provider for the original sent copy. Missing
evidence remains uncertain; deleting a journal to retry is unsafe. Keep journal
state in private retained storage and include it in the eventual backup design.

The default HTTPS transport uses only `api.mail.hostinger.com`, follows no
redirects, performs no retries, limits responses and redacts connection errors.
Token values never enter journal files or receipts. Inbound message text is data;
the adapter never executes instructions found in it.

## Plan interface ruling

This is a bounded part of Task 3 in the
[real advertiser integration plan](superpowers/plans/2026-11-05-real-advertiser-integration.md).
Task 1's internal-test grant authorizes media only. It does not authorize mail.
The separate reviewed controlled-test entry point uses the existing approval,
record and event tables. Its durable operation claim precedes submission; an
already-claimed operation cannot send again, even with another approval. Neither
the controlled send nor its reply intake creates a prospect, opportunity, order,
payment or marketing outbox item. Daily reports show controlled tests separately.
No schema migration or broad commercial-send activation is required.

## Manual operator path

Set `NIXVERT_MAIL_TOKEN_FILE` to the private 0600 token file, plus independent
`NIXVERT_CONTROLLED_MAIL_SENDER`, `NIXVERT_CONTROLLED_MAIL_RECIPIENT`, and a retained
private `NIXVERT_MAIL_STATE_DIR`. Supply the existing founder authentication via
the operator's private environment. Use an isolated validation database/schema
for the first smoke; do not count it as a deployed VPS round trip.

The typed packet contains purpose `controlled_mail_test`, provider `hostinger-mail`,
mailbox ID, sender, recipient, subject, body, operation key, owner and aware expiry.
Its body already includes `reference(operation_key)`; the operator path never adds
or changes approved content. No credential belongs in this packet.

```sh
nixvert request-approval controlled_mail_test packet.json --expires-at <aware-expiry>
# Founder reviews the full packet, then approves its returned ID and digest.
nixvert approve <approval-id> <digest> approved
# Explicit live mode applies to this manual operator process only.
nixvert send-controlled-mail <approval-id>
nixvert reconcile-controlled-mail <record-id>
nixvert record-controlled-mail-reply <record-id> <inbox-uid>
```

Reconciliation can record the original outcome after approval expiry or revocation;
it cannot resubmit. Reply inspection requires the saved outgoing Message-ID and
the exact controlled thread. A reply may name the original message or an inbound
reply already verified and saved on that same test; unrelated parents and other
senders remain rejected. Explicit opt-outs suppress globally before the test
record is updated. Late sender timeouts cannot downgrade a concurrently confirmed
or replied state. A Sent copy or verified incoming reply does not attest the
recipient-side authentication headers; those remain a separate check.

## Verification and remaining acceptance

Baseline: 81 PostgreSQL tests passed before this work. The new tests exercise
exact content, recipient and token scope; uncertain/delayed submissions and
restart/concurrency and Unicode journal sizes; unique Sent-copy binding; actual provider receipt shape;
credential redaction; reply cancellation and suppression in real disposable
PostgreSQL; and rejection by the existing worker sandbox guard. API responses in
these tests are fixtures, not live delivery evidence.

The initial provider slice passed 114 PostgreSQL tests, including 33 mail-provider
cases. The manual operator adds approval, independent scope, expiry, suppression,
replay, recovery, separate reporting and exact outgoing-identity regressions.
Independent review cleared both slices after corrections. Final test output and
CI are recorded on the draft PR. Fixtures do not prove account-backed delivery.

The independent review found mutable-input, late-reply opportunity-binding,
Unicode-journal and opt-out write-order gaps. Regression cases now cover all four.
The worker's `record_reply` accepts an optional exact opportunity ID; legacy calls
retain their behavior. Recognized opt-outs commit global suppression before reply
recording, so a later failure cannot reopen marketing eligibility.

Pending: exact message approval and actual send/receive/header/reply/opt-out
verification, plus verified bounce ingestion. The provider/worker receipt
distinction is preserved: `sent_copy_confirmed` is not `delivery_verified`.
User-assisted private token saving resolved the prior browser-capture blocker.
