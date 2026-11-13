# Hostinger controlled-mail integration

Status, 13 November 2026: the controlled-mail provider and its automated tests exist.
It is **not wired into the worker or CLI, enabled on the VPS, or live-verified**.
Existing sandbox guards, approval requirements and commercial sending gates are
unchanged. No mailbox token or external send was created by this change.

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
on 13 November, confirmed `lior3226@gmail.com` as the controlled test inbox. The
proposed display identity is `Lior at Nixvert`. Do not store credentials in this doc.

## Exact-message and uncertainty boundaries

`HostingerControlledMail` implements the provider's `execute`/`lookup` seam for
one configured operation and controlled recipient. Its four-field plain-text
payload contains `sender`, `recipient`, `subject` and `body`. The caller supplies
the digest of the approved payload; the body must already contain the unique
`reference(operation_key)` line. The adapter never adds tracking text or changes
an approved footer after hashing. It snapshots the caller's dictionary before
preflight so concurrent mutation cannot alter the submitted content.

**The supplied hash is a comparison value, not founder approval evidence.** A
future operator/worker entry point must authenticate and check exact unexpired
approval before invoking this library. It must not accept an agent's claim of
approval. The current worker deliberately rejects this real provider.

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
The existing worker accepts simulated effects and simulated receipts only. Keep
those boundaries until a separately reviewed controlled-email entry point binds
the actual account, exact message, recipient, CRM target when applicable, expiry
and founder approval. Do not
enable commercial sending globally to run this smoke. No schema migration is
required for this library slice.

## Verification and remaining acceptance

Baseline: 81 PostgreSQL tests passed before this work. The new tests exercise
exact content, recipient and token scope; uncertain/delayed submissions and
restart/concurrency and Unicode journal sizes; unique Sent-copy binding; actual provider receipt shape;
credential redaction; reply cancellation and suppression in real disposable
PostgreSQL; and rejection by the existing worker sandbox guard. API responses in
these tests are fixtures, not live delivery evidence.

Reviewed local verification: **114 PostgreSQL tests pass**, including 33 new
controlled-mail cases; Ruff and `git diff --check` pass. The independent reviewer
found no remaining important issues after the corrections below. This verifies
the code slice, not an account-backed round trip.

The independent review found mutable-input, late-reply opportunity-binding,
Unicode-journal and opt-out write-order gaps. Regression cases now cover all four.
The worker's `record_reply` accepts an optional exact opportunity ID; legacy calls
retain their behavior. Recognized opt-outs commit global suppression before reply
recording, so a later failure cannot reopen marketing eligibility.

Pending: access to the Hostinger browser window, creation/private storage of the
approved token, read-only account preflight, exact controlled-message approval
through a reviewed worker entry point, actual send/receive/header/reply/opt-out
verification, and bounce handling. The initial provider/worker receipt distinction
must be preserved: `sent_copy_confirmed` is not `delivery_verified`.

Current computer-use failure is `cgWindowNotFound` for Brave; the browser access
host also reports unavailable. No browser credential store or cookie export is
an alternative. Open/unlock an accessible Brave window on the existing Hostinger
session to resume the authorized UI step.
