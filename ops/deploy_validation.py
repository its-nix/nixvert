#!/usr/bin/env python3
"""Restricted receiver for the existing private validation worker; no general SSH shell."""

import fcntl
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

STACK = Path("/opt/nixvert-validation")
STATE = Path("/var/lib/nixvert-releases")
WORKER = "nixvert-validation-worker-1"
POSTGRES = "nixvert-validation-postgres-1"


def copy_limited(source, target, limit):
    total = 0
    while chunk := source.read(65536):
        total += len(chunk)
        if total > limit:
            raise ValueError("release archive exceeds size limit")
        target.write(chunk)


def validate_image_archive(path, commit):
    if not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("invalid commit")
    tag = "nixvert-worker:ci-" + commit
    with tarfile.open(path, "r:") as archive:
        names = set()
        for count, member in enumerate(archive):
            name = PurePosixPath(member.name)
            if (
                count > 2048
                or name.is_absolute()
                or ".." in name.parts
                or not (member.isfile() or member.isdir())
                or name.as_posix() in names
            ):
                raise ValueError("unsafe or duplicate archive member")
            names.add(name.as_posix())
        for name in ("manifest.json",):
            if archive.getmember(name).size > 1024 * 1024:
                raise ValueError("oversized image metadata")
        manifest = json.load(archive.extractfile("manifest.json"))
        if len(manifest) != 1 or manifest[0].get("RepoTags") != [tag]:
            raise ValueError("archive must contain exactly the expected worker tag")
        if archive.getmember(manifest[0]["Config"]).size > 1024 * 1024:
            raise ValueError("oversized image metadata")
        config = archive.extractfile(manifest[0]["Config"]).read()
        metadata = json.loads(config)
        labels = metadata.get("config", {}).get("Labels", {})
        if (
            metadata.get("os") != "linux"
            or metadata.get("architecture") != "amd64"
            or metadata.get("config", {}).get("User") not in {"worker", "10001"}
            or labels.get("org.opencontainers.image.revision") != commit
            or labels.get("org.nixvert.release-scope") != "private-validation"
        ):
            raise ValueError("image provenance does not match private validation release")
    return {
        "tag": tag,
        "image_id": "sha256:" + hashlib.sha256(config).hexdigest(),
        "metadata": metadata,
    }


def verify_loaded_image(expected, loaded, schema_digest):
    metadata = expected["metadata"]
    original, actual = metadata["config"], loaded["Config"]
    fields = ("User", "Entrypoint", "Cmd", "WorkingDir", "StopSignal", "Shell")
    same = all(original.get(k) == actual.get(k) for k in fields)
    same &= all(
        (original.get(k) or {}) == (actual.get(k) or {})
        for k in ("Labels", "Volumes", "ExposedPorts")
    )
    same &= (original.get("Env") or []) == (actual.get("Env") or [])
    for k in ("Test", "Interval", "Timeout", "StartPeriod", "StartInterval", "Retries"):
        default = [] if k == "Test" else 0
        same &= (original.get("Healthcheck") or {}).get(k, default) == (
            actual.get("Healthcheck") or {}
        ).get(k, default)
    same &= metadata.get("rootfs", {}).get("diff_ids", []) == loaded["RootFS"]["Layers"]
    same &= loaded["Os"] == "linux" and loaded["Architecture"] == "amd64"
    same &= actual.get("Labels", {}).get("org.nixvert.schema-sha256") == schema_digest
    if not same:
        raise ValueError("loaded runtime configuration/layer/schema identity mismatch")


def canonical_image_archive(source, destination, commit):
    image = validate_image_archive(source, commit)
    # Docker/containerd can prioritize OCI indexes over the checked legacy manifest.
    with tarfile.open(source, "r:") as incoming, tarfile.open(destination, "w") as outgoing:
        manifest = json.load(incoming.extractfile("manifest.json"))[0]
        names = ["manifest.json", manifest["Config"], *manifest["Layers"]]
        if len(names) != len(set(names)):
            raise ValueError("duplicate referenced image member")
        for name in names:
            member = incoming.getmember(name)
            if not member.isfile():
                raise ValueError("image references a non-file member")
            outgoing.addfile(member, incoming.extractfile(member))
    return image


def run(*args, timeout=120):
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise RuntimeError(f"{args[0]} failed ({result.returncode}): {result.stderr[-1500:]}")
    return result.stdout.strip()


def health(container=WORKER):
    result = json.loads(run("docker", "exec", container, "nixvert", "health"))
    if result != {
        "database": "ready",
        "schema_version": 2,
        "mode": "sandbox",
        "live_effects": "blocked",
    }:
        raise RuntimeError("private sandbox health/schema boundary failed")
    return result


def ledger():
    code = """import json
from nixvert.db import Database
print(json.dumps(Database().one("SELECT md5(coalesce(string_agg(id || state || data::text || sources::text || coalesce(assessment::text,''),'' ORDER BY id),'')) AS discovery_hash, count(*) AS candidates, (SELECT count(*) FROM prospects) AS prospects, (SELECT count(*) FROM orders) AS orders, (SELECT count(*) FROM outbox WHERE kind <> 'report') AS marketing_effects FROM discovery_candidates")))"""
    return json.loads(run("docker", "exec", WORKER, "python", "-c", code))


def replace_private(path, content):
    temporary = path.with_suffix(".next")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def restart_worker():
    run(
        "docker",
        "compose",
        "--project-directory",
        str(STACK),
        "--env-file",
        str(STACK / "compose.env"),
        "-f",
        str(STACK / "compose.yaml"),
        "up",
        "-d",
        "--no-deps",
        "--pull",
        "never",
        "worker",
    )
    for _ in range(20):
        state = json.loads(run("docker", "inspect", "--format", "{{json .State}}", WORKER))
        if state["Status"] != "running":
            raise RuntimeError("replacement worker stopped")
        if state.get("Health", {}).get("Status") == "healthy":
            return health()
        time.sleep(2)
    raise RuntimeError("replacement worker health timed out")


def encrypted_backup(commit):
    recipient = Path("/etc/nixvert-validation.age-recipient").read_text().strip()
    if not re.fullmatch(r"age1[0-9a-z]+", recipient):
        raise ValueError("invalid backup recipient")
    name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + commit[:12] + ".dump.age"
    path = STATE / name
    with path.open("xb") as output, tempfile.TemporaryFile() as errors:
        dump = subprocess.Popen(
            ["docker", "exec", POSTGRES, "pg_dump", "-U", "nixvert_owner", "-d", "nixvert", "-Fc"],
            stdout=subprocess.PIPE,
            stderr=errors,
        )
        try:
            encrypted = subprocess.run(
                ["age", "-r", recipient],
                stdin=dump.stdout,
                stdout=output,
                stderr=errors,
                timeout=120,
            )
            dump.stdout.close()
            dump_code = dump.wait(timeout=30)
            if encrypted.returncode or dump_code or path.stat().st_size < 100:
                raise RuntimeError("encrypted database backup failed")
        except BaseException:
            dump.kill()
            dump.wait()
            path.unlink(missing_ok=True)
            raise
    return str(path)


def deploy(archive, commit):
    image = validate_image_archive(archive, commit)
    health()
    before = ledger()
    previous = (STACK / "compose.env").read_text()
    if not re.search(
        r"^NIXVERT_WORKER_IMAGE=nixvert-worker:(?:validation|ci)-[a-f0-9]+$", previous, re.MULTILINE
    ):
        raise ValueError("unexpected existing worker configuration")
    worker_env = (STACK / "worker.env").read_text().splitlines()
    if "NIXVERT_MODE=sandbox" not in worker_env or "NIXVERT_DB_SCHEMA=nixvert" not in worker_env:
        raise ValueError("host is not the expected private validation environment")
    backup = encrypted_backup(commit)
    run("docker", "load", "--input", str(archive))
    loaded = json.loads(run("docker", "image", "inspect", image["tag"]))[0]
    # Legacy Docker to containerd imports may reserialize non-runtime config fields.
    verify_loaded_image(
        image, loaded, Path("/etc/nixvert-validation.schema-sha256").read_text().strip()
    )
    actual_id = loaded["Id"]
    preflight = json.loads(
        run(
            "docker",
            "run",
            "--rm",
            "--network",
            "nixvert-validation_private",
            "--env-file",
            str(STACK / "worker.env"),
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=32m",
            "--tmpfs",
            "/private-media:rw,noexec,nosuid,size=32m,uid=10001,gid=10001,mode=0700",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges:true",
            "--pids-limit",
            "64",
            "--memory",
            "256m",
            "--cpus",
            "0.25",
            image["tag"],
            "health",
        )
    )
    if preflight != health() or ledger() != before:
        raise RuntimeError("preflight health or ledger check failed")
    updated = re.sub(
        r"^NIXVERT_WORKER_IMAGE=.*$",
        "NIXVERT_WORKER_IMAGE=" + image["tag"],
        previous,
        flags=re.MULTILINE,
    )
    final_health = activate_image(updated, previous, before, commit, backup)
    return {
        "status": "deployed",
        "commit": commit,
        "image": image["tag"],
        "image_id": actual_id,
        "artifact_config_id": image["image_id"],
        "previous_image": re.search(r"^NIXVERT_WORKER_IMAGE=(.*)$", previous, re.MULTILINE).group(
            1
        ),
        "backup": backup,
        "health": final_health,
        "ledger": before,
    }


def activate_image(updated, previous, before, commit, backup):
    try:
        replace_private(STACK / "compose.env", updated)
        restart_worker()
        if ledger() != before:
            raise RuntimeError("ledger changed during worker-only deployment")
        final_health = health()
    except BaseException:
        replace_private(STACK / "compose.env", previous)
        restart_worker()
        if ledger() != before:
            raise RuntimeError(
                "worker rolled back; ledger changed and requires investigation"
            ) from None
        print(json.dumps({"status": "rolled_back", "commit": commit, "backup": backup}), flush=True)
        raise
    return final_health


def main():
    os.umask(0o077)
    if os.geteuid() != 0 or len(sys.argv) != 2:
        raise ValueError("restricted release command required")
    command = re.fullmatch(r"deploy ([a-f0-9]{40}) ([a-f0-9]{64})", sys.argv[1])
    if not command:
        raise ValueError("only a commit-addressed deploy is permitted")
    commit, digest = command.groups()
    STATE.mkdir(mode=0o700, exist_ok=True)
    with (STATE / "release.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if shutil.disk_usage(STATE).free < 4 * 1024**3:
            raise RuntimeError("not enough release/backup disk space")
        with tempfile.TemporaryDirectory(dir=STATE) as temporary:
            compressed = Path(temporary) / "image.tar.gz"
            with compressed.open("xb") as target:
                copy_limited(sys.stdin.buffer, target, 256 * 1024**2)
            with compressed.open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != digest:
                    raise ValueError("release archive digest mismatch")
            archive = Path(temporary) / "image.tar"
            with gzip.open(compressed, "rb") as source, archive.open("xb") as target:
                copy_limited(source, target, 768 * 1024**2)
            canonical = Path(temporary) / "canonical.tar"
            canonical_image_archive(archive, canonical, commit)
            receipt = deploy(canonical, commit)
            with (STATE / "receipts.jsonl").open("a") as file:
                file.write(json.dumps(receipt) + "\n")
            print(json.dumps(receipt), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(json.dumps({"status": "failed", "error": str(error)}), file=sys.stderr)
        raise SystemExit(1) from None
