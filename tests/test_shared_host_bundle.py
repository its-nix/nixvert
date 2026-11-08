import importlib.util
import stat
from pathlib import Path

import pytest


def prepare():
    path = Path(__file__).parents[1] / "ops/prepare_shared_host.py"
    spec = importlib.util.spec_from_file_location("prepare_shared_host", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.prepare


def test_unique_private_credentials_and_no_secret_in_receipt(tmp_path):
    build = prepare()
    image = "nixvert-worker:validation-123456789abc"
    postgres = "postgres@sha256:" + "a" * 64
    first = build(tmp_path / "one", image, postgres)
    build(tmp_path / "two", image, postgres)
    one = (tmp_path / "one/worker.env").read_text()
    two = (tmp_path / "two/worker.env").read_text()
    assert one != two
    assert "NIXVERT_MODE=sandbox\n" in one
    assert "NIXVERT_DB_SCHEMA=nixvert\n" in one
    assert "sandbox-founder-token-change-me" not in one
    for file in (tmp_path / "one").glob("*.env"):
        assert stat.S_IMODE(file.stat().st_mode) == 0o600
    for line in one.splitlines():
        if "TOKEN=" in line or "SECRET=" in line:
            assert line.split("=", 1)[1] not in str(first)


def test_existing_bundle_is_never_overwritten(tmp_path):
    target = tmp_path / "existing"
    target.mkdir()
    (target / "worker.env").write_text("retain-existing-credentials")
    with pytest.raises(FileExistsError):
        prepare()(target, "nixvert-worker:validation-123456789abc", "postgres@sha256:" + "a" * 64)
    assert (target / "worker.env").read_text() == "retain-existing-credentials"


def test_unpinned_database_and_arbitrary_worker_images_are_rejected(tmp_path):
    for worker, database in [
        ("nixvert-worker:validation-123456789abc", "postgres:latest"),
        ("unreviewed:latest", "postgres@sha256:" + "a" * 64),
    ]:
        with pytest.raises(ValueError):
            prepare()(tmp_path / "invalid", worker, database)
        assert not (tmp_path / "invalid").exists()
