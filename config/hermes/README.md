# Isolated proposal runtime

This is a proposal-only starter graph, not a deployed Hermes environment. Use a dedicated VPS/profile and dedicated model/Discord credentials. Never mount Nix OS credentials, the worker database URL, founder token, payment/provider keys, Docker socket, or the private media volume into Hermes. Profiles alone are not security isolation.

Before use, pin a verified Hermes version (marketplace currently requires >=0.21.4) and reviewed hermes-workflows release/commit. Native plugin validation must pass against that exact version. First run `python ops/validate_workflow.py config/hermes/proposal-workflow.json`; then use the plugin's `workflow` validate action. This repository's admission policy rejects callbacks, wait/argv probes, fanout prechecks, arbitrary keys, profile switching and unbounded nodes. Do not expose the general workflow authoring tool to operational agents: the plugin can execute argv outside Hermes tool approval. Load only this founder-reviewed graph through a restricted launcher. Tool allowlists and container egress restrictions must be verified on the dedicated host before enabling runtime.

Only Growth and Creative proposal roles are required. Worker state/approvals are authoritative. A workflow review gate cannot approve worker effects. The founder uses the separate authenticated CLI. Discord is reporting/oversight initially; messages cannot approve payment, send, refund or delivery. Signed Discord actions remain disabled until identity/digest/expiry verification is independently tested.

Stop all active workflow runs explicitly before disabling/upgrading the plugin; detached runners survive gateway restarts. Set operator run budgets and dedicated model API caps before paid agent use. Do not launch a graph simply to test local file syntax: real workflow execution may incur model charges.

Sources verified 2026-11-05:
- https://hermes-agent.nousresearch.com/marketplace/hermes-workflows
- https://docs.higgsfield.ai/docs (media provider credentials/rights are a separate gate)
