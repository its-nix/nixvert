# Deployment and rollback

Status, 9 November 2026: a private validation worker/PostgreSQL stack is deployed at `/opt/nixvert-validation` on the existing Hostinger VPS. It is sandbox-only, has no public ports and no external network route. No customer outreach, collection, real rendering or Hermes runtime is enabled. The production checklist below remains pending; no production launch is claimed.

## Local validation

Install with `uv sync --extra dev` (or use a virtualenv and install `.[dev]`). Use a dedicated disposable PostgreSQL database, never a production database, for `TEST_DATABASE_URL`. Run the integration suite and full sandbox smoke; keep sandbox receipts separate from live reporting. The tests reset their test schema. Consult README for the worker's current CLI.

## Dedicated-host release checklist

1. Provision the separately approved Ubuntu VPS. Restrict SSH to Tailscale/operator IPs. Apply security updates. No public database port. Configure disk encryption, private media permissions, retention/deletion policy and encrypted off-host backups with separately held key.
2. Build/pin the tested worker image from a reviewed commit and lockfile. Pin PostgreSQL's tested image digest. Configure a nonsuperuser application DB role and a separate migration/backup role. Give no DB credentials to Hermes. PostgreSQL failure must prevent all effects.
3. Supply secrets through a root-owned secret manager/file with restrictive permissions. Set an unpredictable founder token distinct from agent/runtime/provider credentials. Never use sandbox example credentials for a live release.
4. Stop effects using both kill switches. Take an encrypted DB/media snapshot. Apply schema migrations and verify health. Review exact diff, acceptance report and readiness status.
5. Configure the dedicated Hermes image and reviewed workflows commit, restricted tools/network and proposal-only graph. Validate with that exact plugin. No Docker socket, DB URL, privileged callbacks, shared Nix home directory or worker secrets. Confirm Discord identity and reporting before use.
6. Verify account-specific provider contracts and real-service smoke receipts. Explicitly sign off each operational gate with actor/date/source. Sandbox fakes remain selected until separately tested live adapters exist. A ready code build cannot enable checkout or outbound.
7. Restart the worker, run the authorized sandbox seam and restore test, inspect durable events/outbox/status, then review staged exact outbound/delivery payloads. Enable only the approved effects/caps. Retain rollback image and pre-migration snapshot.

## Encrypted backup and restore

`ops/backup_restore.py` needs Docker CLI and `age` locally. The PostgreSQL container supplies compatible `pg_dump/pg_restore`. Example commands contain only sandbox identifiers:

```sh
age-keygen -o /secure/separate/backup.key
python ops/backup_restore.py backup --container nixvert-postgres --database nixvert --media /private/media --recipient age1YOUR_PUBLIC_RECIPIENT --output /secure/backups/nixvert-YYYYMMDD.tar.age
python ops/backup_restore.py restore --container nixvert-restore-postgres --database nixvert_restore --confirm-target nixvert_restore --media /private/restored-media --identity /secure/separate/backup.key --input /secure/backups/nixvert-YYYYMMDD.tar.age
```

Use separate empty restore targets. The tool refuses nonempty DB/media targets, unsafe archive members, symlinks and manifest mismatches. A successful decrypt is insufficient: verify DB events/budget/suppression and asset hash equality, restart the restored worker and complete the sandbox smoke. Keep cleartext temp directories on encrypted disk. Set backup rotation and a restore drill owner/deadline before production.

## Rollback

Pause both effects first; do not erase outbox uncertainty or release unconfirmed reservations. Preserve incident evidence and take a snapshot. Roll back to the previous tested worker image only if schema compatibility is established. Otherwise restore the pre-migration snapshot into a separate isolated DB/media location and verify before switching. Reconcile all provider operations after the snapshot timestamp before re-enabling effects: restoring a database is not permission to repeat external sends/charges/renders/deliveries. Never blindly retry uncertain calls. Report incident owner, impact and recovery deadline.

## Temporary shared-host validation

The founder prioritizes advertiser discovery. `deploy/shared-host.compose.yaml` runs the existing worker and PostgreSQL on an internal network, with combined limits of 0.5 CPU and 640 MiB RAM, bounded logs and no published ports. The worker is nonroot with a read-only root filesystem; the application database role cannot administer roles or create databases. `deploy/init-db.sh` creates that role without printing credentials.

`ops/prepare_shared_host.py` creates a fresh private release directory with random credentials and refuses to overwrite an existing bundle. It requires a digest-pinned PostgreSQL image and a source-fingerprinted worker tag. Keep its generated `.env` files and image archive out of Git and Drive. Build linux/amd64 locally for this VPS, load the reviewed image and validate the actual runtime limits after starting it. The current operator copies and starts the bundle over existing SSH access; there is no generic unattended deploy agent.

The deployed release is recorded in `evidence/discovery-launch.json`. Run commands through the private operator path:

```sh
ssh vps 'docker compose --project-directory /opt/nixvert-validation --env-file /opt/nixvert-validation/compose.env -f /opt/nixvert-validation/compose.yaml exec -T worker nixvert discovery-queue'
```

Retired PDM, Hatch and Nix OS volumes remain separate and stopped. Algua remains active. This server expires in January 2027; confirm the exact day and migrate the mother-VPS foundation before then.

A consistent encrypted database/media archive was copied off-host and uploaded to the existing Nix Drive backups folder. The encryption identity is held locally under ignored `private/keys/`, separately from the archive; it is not uploaded. A one-off backup is not a scheduled backup service. Direct VPS-to-Drive recurring authentication, rotation and alerting still need configuration. Retired-product data is not included in this new Nixvert snapshot.

## GitHub validation releases

The private upstream is `its-nix/nixvert`. The `acceptance` workflow runs lint, the real-PostgreSQL suite, workflow validation, the sandbox seam and encrypted restore, then builds one linux/amd64 image labeled with its commit and schema hash. Image artifacts expire after seven days. The `deploy-validation` job consumes that same artifact only for a successful current `main` commit, using the `validation` environment's main-only branch policy. PR/feature-branch builds receive no deployment credentials.

The host receiver, `ops/deploy_validation.py`, is installed root-owned at `/usr/local/sbin/nixvert-release`; changes to that receiver require an operator installation rather than self-updating through application releases. The password-locked `nixvert-deploy` account has a restricted forced SSH command and sudo access to that receiver only. Its dedicated key is stored in the repository's validation environment; no root key or application credential is uploaded to GitHub.

The receiver accepts only a bounded, digest-checked archive with one expected worker tag, matching commit/architecture/scope and the host-pinned schema hash. It encrypts a PostgreSQL snapshot using the existing off-host public age recipient, tests the candidate image on the private network, updates only the worker's image entry in `compose.env`, and waits for container/application health. Discovery data and business-effect counts must be unchanged. Failure restores the previous image/configuration and verifies health. The old image remains loaded. Schema migrations, Compose/secret/resource changes, PostgreSQL replacement, media deletion and other products are outside this path. Coordinate ledger edits outside the short deployment window to avoid a conservative fingerprint mismatch.

Release receipts and encrypted DB snapshots are root-only under `/var/lib/nixvert-releases`; receipt copies are GitHub artifacts retained 30 days. These host snapshots cover the database, not a fresh off-host media backup. Existing encrypted database/media backups and their separately held decryption key remain required for disaster recovery; recurring off-host backup scheduling is still pending. Monitor disk usage and archive/rotate retained releases before January migration; this workflow does not prune Docker or other products' files.

Operators can rerun the workflow for `main` after reconciling a failure. Repeating the same immutable image is safe; it must not generate marketing effects. Image rollback preserves the current database and is permitted only under the pinned schema boundary. Never restore a database automatically or replay uncertain provider operations.

The receiver records both the artifact's config-byte digest and Docker's loaded image ID. Legacy Docker-to-containerd imports can reserialize non-runtime metadata and change that ID. Acceptance therefore compares the loaded image's execution configuration, exact filesystem layer diff IDs, platform and pinned schema against the checked artifact, while retaining the compressed artifact digest and single-tag canonicalization. An ID rewrite alone cannot admit different layers or runtime configuration.

GitHub rejected required branch protection for this private repository under the current plan. The workflow's successful test dependency and validation environment's main-only policy are active; server-side required-check enforcement is not available without an external plan change. No public-repository or billing workaround was applied.

Schema 3 and the matching strict receiver health/schema hash were installed by a scoped operator migration on 9 November after two restored-snapshot rehearsals. Release `70020e60843dc908b1c6fc33adae294722eba0b3` then deployed through CI/CD with 81 tests passing. The prior image was verified compatible with the additive table. See `evidence/internal-test-authority.json` for the release receipt, preserved ledger and final restored snapshot; the schema-3 migration is not a precedent for automatic future migrations.
