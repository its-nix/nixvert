# Provider verification and adapter handoff

Checked official sources on 2026-11-05. This is engineering readiness evidence, not seller/provider approval or legal advice.

- [Hermes Workflows](https://hermes-agent.nousresearch.com/marketplace/hermes-workflows): graph runs are proposal/review state. The documented argv probes/callbacks can bypass normal tool approval and inherit runtime environment. Restrict graph admission and never supply worker secrets to Hermes. Native plugin validation and VPS deployment remain unperformed.
- [Higgsfield API](https://docs.higgsfield.ai/docs): asynchronous requests use `Authorization: Key <id>:<secret>`, returning a request ID and polling links. Account rights, an appropriate video model, bounded price, quotas and MP4 export need an account-specific real smoke. Generated outputs must be copied to private retained storage. No API call has been made and no charge is claimed.
- [Polar AUP](https://polar.sh/legal/acceptable-use-policy), [Paddle AUP guide](https://www.paddle.com/help/start/intro-to-paddle/what-am-i-not-allowed-to-sell-on-paddle), [Dodo merchant acceptance](https://docs.dodopayments.com/miscellaneous/merchant-acceptance): eligibility must be confirmed for the actual customized service and seller. Public policy pages do not establish approval for Nixvert. No provider is configured or declared approved.
- [FTC commercial-email guide](https://www.ftc.gov/business-guidance/resources/can-spam-act-compliance-guide-business): includes B2B, truthful sender/subject, advertisement disclosure, valid postal address and opt-out handling. Domain authentication and recipient/provider legal checks are separate launch gates.

## Adapter contract

Implement vendor APIs only against verified official docs and actual authorized account capabilities. Do not infer a payment webhook signature scheme from the sandbox HMAC scheme. A fake provider receipt is never live evidence.

Every external-effect adapter needs `lookup/reconcile` by stable operation ID, explicit bounded maximum charge, timeout behavior and provider evidence. Persist the attempted operation before the call. A timeout after submission means uncertain; keep reservations and quarantine rather than blind resubmit. If a vendor has neither idempotent submit nor authoritative lookup, require founder/manual reconciliation. Store provider transaction IDs uniquely; verify amount, currency, intended customer/order and settled status independently of agent text. Reject conflicting repeats.

Media adapters must retain the original request hash, model/version, authorized input provenance, quote, request ID and verified export metadata. No silent image substitution. A live adapter is not releasable until its sandbox/replay/uncertainty and real permitted smoke tests pass. Manual adapters require an authenticated founder approval bound to the actual independently checked provider evidence, not an unchecked JSON receipt.
