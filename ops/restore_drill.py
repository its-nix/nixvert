#!/usr/bin/env python3
"""Local encrypted backup/restore drill against an existing sandbox container."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from nixvert.db import Database


def call(argv, **kwargs):
    return subprocess.run(argv, check=True, capture_output=True, text=True, **kwargs)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--container", required=True)
    p.add_argument("--database", default="nixvert")
    p.add_argument("--media", default="state/media")
    args = p.parse_args()
    source = Database()
    if source.schema != "public":
        raise ValueError("drill expects the local sandbox public schema")
    runid = uuid.uuid4().hex[:12]
    root = Path("state/restore-drills") / runid
    root.mkdir(parents=True, mode=0o700)
    key = root / "identity.key"
    call(["age-keygen", "-o", str(key)])
    recipient = call(["age-keygen", "-y", str(key)]).stdout.strip()
    archive = root / "snapshot.tar.age"
    tool = str(Path(__file__).with_name("backup_restore.py"))
    backup = json.loads(
        call(
            [
                sys.executable,
                tool,
                "backup",
                "--container",
                args.container,
                "--database",
                args.database,
                "--media",
                args.media,
                "--recipient",
                recipient,
                "--output",
                str(archive),
            ]
        ).stdout
    )
    target = "restore_" + runid
    call(["docker", "exec", args.container, "createdb", "-U", "nixvert", target])
    restored = root / "media"
    restore = json.loads(
        call(
            [
                sys.executable,
                tool,
                "restore",
                "--container",
                args.container,
                "--database",
                target,
                "--confirm-target",
                target,
                "--media",
                str(restored),
                "--identity",
                str(key),
                "--input",
                str(archive),
            ]
        ).stdout
    )
    parsed = urlsplit(source.dsn)
    restored_dsn = urlunsplit(parsed._replace(path="/" + target))
    targetdb = Database(restored_dsn)
    events_before = source.one("SELECT count(*) n FROM events")["n"]
    events_after = targetdb.one("SELECT count(*) n FROM events")["n"]
    assert events_before == events_after

    def hashes(path):
        return {
            str(f.relative_to(path)): hashlib.sha256(f.read_bytes()).hexdigest()
            for f in path.rglob("*")
            if f.is_file()
        }

    assert hashes(Path(args.media)) == hashes(restored)
    assert source.all("SELECT * FROM suppressions ORDER BY contact") == targetdb.all(
        "SELECT * FROM suppressions ORDER BY contact"
    )
    for sql in (
        "SELECT sum(actual_cents) n FROM jobs",
        "SELECT count(*) n FROM outbox",
        "SELECT count(*) n FROM orders",
    ):
        assert source.one(sql) == targetdb.one(sql)
    # Separate CLI processes prove a worker restart/readback and fresh full seam.
    env = {**os.environ, "NIXVERT_DATABASE_URL": restored_dsn, "NIXVERT_MEDIA_DIR": str(restored)}
    health = json.loads(call([sys.executable, "-m", "nixvert.cli", "health"], env=env).stdout)
    smoke = json.loads(
        call(
            [
                sys.executable,
                "-m",
                "nixvert.cli",
                "sandbox-smoke",
                "--suffix",
                "restore-" + runid,
                "--at",
                "2026-11-05T10:00:00+00:00",
            ],
            env=env,
        ).stdout
    )
    assert health["database"] == "ready" and smoke["real_video_smoke"] is False
    # Refuse destructive restore into the now populated target.
    refusal = subprocess.run(
        [
            sys.executable,
            tool,
            "restore",
            "--container",
            args.container,
            "--database",
            target,
            "--confirm-target",
            target,
            "--media",
            str(root / "second-media"),
            "--identity",
            str(key),
            "--input",
            str(archive),
        ],
        capture_output=True,
        text=True,
    )
    assert refusal.returncode != 0
    print(
        json.dumps(
            {
                "mode": "sandbox",
                "encrypted_backup": True,
                "manifest_verified": restore["manifest_verified"],
                "database_events_restored": events_after,
                "media_hashes_match": True,
                "media_files": backup["file_count"] - 1,
                "suppression_and_budget_match": True,
                "worker_restart_health": health,
                "post_restore_full_seam": smoke["order_id"],
                "nonempty_target_restore_refused": True,
                "restored_database": target,
                "real_provider_spend_cents": 0,
                "backup_keys": "private local state, excluded from Git",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
