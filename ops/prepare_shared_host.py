#!/usr/bin/env python3
"""Prepare a private sandbox release bundle; never print its generated credentials."""

import argparse
import json
import os
import re
import secrets
import shutil
from pathlib import Path


def private_file(path, content):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as file:
        file.write(content)


def prepare(output, worker_image, postgres_image):
    if not re.fullmatch(r"nixvert-worker:validation-[a-f0-9]{12,64}", worker_image):
        raise ValueError("worker must use a source-fingerprinted validation image")
    if not re.fullmatch(r"postgres@sha256:[a-f0-9]{64}", postgres_image):
        raise ValueError("PostgreSQL must be pinned by digest")
    output = Path(output)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    app_password = secrets.token_hex(32)
    private_file(
        output / "worker.env",
        f"NIXVERT_DATABASE_URL=postgresql://nixvert_app:{app_password}@postgres:5432/nixvert\n"
        "NIXVERT_DB_SCHEMA=nixvert\nNIXVERT_MODE=sandbox\nNIXVERT_MEDIA_DIR=/private-media\n"
        f"NIXVERT_FOUNDER_TOKEN={secrets.token_hex(32)}\n"
        f"NIXVERT_SANDBOX_PAYMENT_SECRET={secrets.token_hex(32)}\n",
    )
    private_file(
        output / "postgres.env",
        "POSTGRES_USER=nixvert_owner\nPOSTGRES_DB=nixvert\n"
        f"POSTGRES_PASSWORD={secrets.token_hex(32)}\nNIXVERT_APP_PASSWORD={app_password}\n",
    )
    private_file(
        output / "compose.env",
        f"NIXVERT_WORKER_IMAGE={worker_image}\nNIXVERT_POSTGRES_IMAGE={postgres_image}\n",
    )
    source = Path(__file__).resolve().parents[1] / "deploy"
    shutil.copyfile(source / "shared-host.compose.yaml", output / "compose.yaml")
    shutil.copyfile(source / "init-db.sh", output / "init-db.sh")
    # PostgreSQL's entrypoint drops to its own UID before running init scripts.
    # This script contains no secrets; it must be readable/executable by that UID.
    (output / "init-db.sh").chmod(0o755)
    return {
        "bundle": str(output),
        "mode": "sandbox",
        "live_effects": "blocked",
        "worker_image": worker_image,
        "postgres_image": postgres_image,
        "public_ports": [],
        "network": "internal",
        "total_cpu_limit": 0.5,
        "total_memory_limit_mib": 640,
        "warning": "contains private generated credentials; do not commit or publish this bundle",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--worker-image", required=True)
    parser.add_argument("--postgres-image", required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.output, args.worker_image, args.postgres_image), indent=2))


if __name__ == "__main__":
    main()
