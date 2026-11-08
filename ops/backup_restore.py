#!/usr/bin/env python3
"""Encrypted PostgreSQL+private-media snapshots. age keys remain outside archives."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path


def run(argv, **kwargs):
    return subprocess.run(argv, check=True, **kwargs)


def pg(container, database, user, program, *args, **kwargs):
    for value in (container, database, user):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", value):
            raise ValueError("invalid Docker/database/user identifier")
    return run(
        ["docker", "exec", "-i", container, program, "-U", user, "-d", database, *args], **kwargs
    )


def backup(args):
    media = Path(args.media).resolve(strict=True)
    output = Path(args.output)
    if not media.is_dir() or output.exists():
        raise ValueError("media must be a directory; output must not exist")
    with tempfile.TemporaryDirectory(prefix="nixvert-backup-") as tmp:
        root = Path(tmp)
        os.chmod(root, 0o700)
        with (root / "database.dump").open("wb") as target:
            pg(
                args.container,
                args.database,
                args.user,
                "pg_dump",
                "--format=custom",
                stdout=target,
            )
        shutil.copytree(media, root / "media", symlinks=True)
        files = {}
        for file in root.rglob("*"):
            if file.is_symlink():
                raise ValueError("media symlinks are not allowed")
            if file.is_file():
                files[str(file.relative_to(root))] = hashlib.sha256(file.read_bytes()).hexdigest()
        (root / "manifest.json").write_text(json.dumps(files, sort_keys=True))
        bundle = root / "snapshot.tar"
        with tarfile.open(bundle, "w") as archive:
            for name in ("database.dump", "media", "manifest.json"):
                archive.add(root / name, arcname=name)
        output.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive creation prevents a previous known-good snapshot being overwritten.
        try:
            with output.open("xb") as encrypted:
                os.chmod(output, 0o600)
                run(["age", "--recipient", args.recipient, str(bundle)], stdout=encrypted)
        except Exception:
            output.unlink(missing_ok=True)
            raise
    print(json.dumps({"encrypted_snapshot": str(output), "file_count": len(files)}))


def restore(args):
    if args.confirm_target != args.database:
        raise ValueError("--confirm-target must equal the verified empty restore database")
    media = Path(args.media)
    if media.exists() and any(media.iterdir()):
        raise ValueError("restore media directory must be empty or absent")
    check = pg(
        args.container,
        args.database,
        args.user,
        "psql",
        "-Atc",
        "SELECT count(*) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog','information_schema')",
        capture_output=True,
        text=True,
    )
    if check.stdout.strip() != "0":
        raise ValueError("refusing restore into a nonempty database")
    with tempfile.TemporaryDirectory(prefix="nixvert-restore-") as tmp:
        root = Path(tmp)
        bundle = root / "snapshot.tar"
        with bundle.open("wb") as clear:
            run(["age", "--decrypt", "--identity", args.identity, args.input], stdout=clear)
        with tarfile.open(bundle) as archive:
            for member in archive.getmembers():
                p = Path(member.name)
                if (
                    p.is_absolute()
                    or ".." in p.parts
                    or (not member.isfile() and not member.isdir())
                ):
                    raise ValueError("unsafe backup member")
                if p.parts[0] not in {"database.dump", "manifest.json", "media"}:
                    raise ValueError("unexpected backup member")
            archive.extractall(root, filter="data")
        manifest = json.loads((root / "manifest.json").read_text())
        for name, expected in manifest.items():
            p = Path(name)
            if p.is_absolute() or ".." in p.parts or p.parts[0] not in {"database.dump", "media"}:
                raise ValueError("unsafe manifest path")
            if hashlib.sha256((root / p).read_bytes()).hexdigest() != expected:
                raise ValueError("backup integrity check failed")
        with (root / "database.dump").open("rb") as source:
            pg(
                args.container,
                args.database,
                args.user,
                "pg_restore",
                "--no-owner",
                "--exit-on-error",
                stdin=source,
            )
        media.mkdir(parents=True, exist_ok=True, mode=0o700)
        shutil.copytree(root / "media", media, dirs_exist_ok=True)
    print(
        json.dumps(
            {"restored_database": args.database, "media": str(media), "manifest_verified": True}
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("backup", "restore"):
        p = sub.add_parser(name)
        p.add_argument("--container", required=True)
        p.add_argument("--database", required=True)
        p.add_argument("--user", default="nixvert")
        p.add_argument("--media", required=True)
        if name == "backup":
            p.add_argument("--recipient", required=True)
            p.add_argument("--output", required=True)
        else:
            p.add_argument("--identity", required=True)
            p.add_argument("--input", required=True)
            p.add_argument("--confirm-target", required=True)
    args = parser.parse_args()
    {"backup": backup, "restore": restore}[args.command](args)


if __name__ == "__main__":
    main()
