import hashlib
import importlib.util
import io
import json
import tarfile
from pathlib import Path

import pytest

COMMIT = "a" * 40


def receiver():
    path = Path(__file__).parents[1] / "ops" / "deploy_validation.py"
    spec = importlib.util.spec_from_file_location("deploy_validation", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def image_archive(
    path, *, tags=None, revision=COMMIT, architecture="amd64", extra=None, user="worker"
):
    config = json.dumps(
        {
            "os": "linux",
            "architecture": architecture,
            "config": {
                "User": user,
                "Labels": {
                    "org.opencontainers.image.revision": revision,
                    "org.nixvert.release-scope": "private-validation",
                    "org.nixvert.schema-sha256": "c" * 64,
                },
            },
        }
    ).encode()
    config_name = hashlib.sha256(config).hexdigest() + ".json"
    files = {
        config_name: config,
        "manifest.json": json.dumps(
            [
                {
                    "Config": config_name,
                    "RepoTags": tags or ["nixvert-worker:ci-" + COMMIT],
                    "Layers": [],
                }
            ]
        ).encode(),
    }
    if extra:
        files.update(extra)
    with tarfile.open(path, "w") as archive:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return path


def test_receiver_rejects_foreign_image_tag_before_docker_load(tmp_path):
    module = receiver()
    path = image_archive(tmp_path / "image.tar", tags=["postgres:latest"])
    with pytest.raises(ValueError, match="tag"):
        module.validate_image_archive(path, COMMIT)


@pytest.mark.parametrize("member", ["../escape", "/etc/anything"])
def test_receiver_rejects_archive_traversal(tmp_path, member):
    module = receiver()
    path = image_archive(tmp_path / "image.tar", extra={member: b"bad"})
    with pytest.raises(ValueError, match="member"):
        module.validate_image_archive(path, COMMIT)


@pytest.mark.parametrize(
    "change", [{"revision": "b" * 40}, {"architecture": "arm64"}, {"user": "root"}]
)
def test_receiver_rejects_image_with_wrong_provenance(tmp_path, change):
    module = receiver()
    path = image_archive(tmp_path / "image.tar", **change)
    with pytest.raises(ValueError, match="provenance"):
        module.validate_image_archive(path, COMMIT)


def test_receiver_verifies_expected_config_hash(tmp_path):
    module = receiver()
    path = image_archive(tmp_path / "image.tar")
    result = module.validate_image_archive(path, COMMIT)
    with tarfile.open(path) as archive:
        manifest = json.load(archive.extractfile("manifest.json"))[0]
    assert result["tag"] == "nixvert-worker:ci-" + COMMIT
    assert result["image_id"] == "sha256:" + manifest["Config"].removesuffix(".json")
    assert result["metadata"]["config"]["User"] == "worker"


def test_receiver_bounds_compressed_and_expanded_input(tmp_path):
    module = receiver()
    with pytest.raises(ValueError, match="limit"):
        module.copy_limited(io.BytesIO(b"x" * 11), io.BytesIO(), 10)


def test_receiver_rejects_link_members(tmp_path):
    module = receiver()
    path = image_archive(tmp_path / "image.tar")
    with tarfile.open(path, "a") as archive:
        info = tarfile.TarInfo("link")
        info.type = tarfile.SYMTYPE
        info.linkname = "/etc/passwd"
        archive.addfile(info)
    with pytest.raises(ValueError, match="member"):
        module.validate_image_archive(path, COMMIT)


def test_receiver_rejects_normalized_manifest_alias(tmp_path):
    module = receiver()
    path = image_archive(tmp_path / "image.tar", extra={"./manifest.json": b"[]"})
    with pytest.raises(ValueError, match="member"):
        module.validate_image_archive(path, COMMIT)


def test_canonical_release_excludes_oci_tag_index(tmp_path):
    module = receiver()
    path = image_archive(
        tmp_path / "image.tar",
        extra={"index.json": b'{"other":"algua:latest"}', "oci-layout": b"{}"},
    )
    canonical = tmp_path / "canonical.tar"
    module.canonical_image_archive(path, canonical, COMMIT)
    with tarfile.open(canonical) as archive:
        names = archive.getnames()
        assert "index.json" not in names and "oci-layout" not in names
        assert len(names) == 2
        assert json.load(archive.extractfile("manifest.json"))[0]["RepoTags"] == [
            "nixvert-worker:ci-" + COMMIT
        ]


def test_final_health_failure_restores_previous_image_config(tmp_path, monkeypatch):
    module = receiver()
    previous = "NIXVERT_WORKER_IMAGE=nixvert-worker:validation-123abc\n"
    updated = "NIXVERT_WORKER_IMAGE=nixvert-worker:ci-" + COMMIT + "\n"
    (tmp_path / "compose.env").write_text(previous)
    monkeypatch.setattr(module, "STACK", tmp_path)
    restarts = []
    monkeypatch.setattr(module, "restart_worker", lambda: restarts.append(True))
    monkeypatch.setattr(module, "ledger", lambda: {"candidates": 12})

    def failed_probe():
        raise RuntimeError("late health failure")

    monkeypatch.setattr(module, "health", failed_probe)
    with pytest.raises(RuntimeError, match="late health failure"):
        module.activate_image(updated, previous, {"candidates": 12}, COMMIT, "backup.age")
    assert (tmp_path / "compose.env").read_text() == previous
    assert len(restarts) == 2


def test_cross_engine_image_identity_checks_runtime_config_and_layers(tmp_path):
    module = receiver()
    path = image_archive(tmp_path / "image.tar")
    with tarfile.open(path) as archive:
        manifest = json.load(archive.extractfile("manifest.json"))[0]
        original = json.load(archive.extractfile(manifest["Config"]))
    expected = {"metadata": original, "image_id": "sha256:" + "1" * 64}
    loaded = {
        "Id": "sha256:" + "2" * 64,
        "Os": "linux",
        "Architecture": "amd64",
        "Config": original["config"],
        "RootFS": {"Type": "layers", "Layers": []},
    }
    # Docker's legacy-to-containerd conversion can reserialize metadata and change Id.
    module.verify_loaded_image(expected, loaded, "c" * 64)
    loaded["RootFS"]["Layers"] = ["sha256:" + "3" * 64]
    with pytest.raises(ValueError, match="identity"):
        module.verify_loaded_image(expected, loaded, "c" * 64)
    loaded["RootFS"]["Layers"] = []
    loaded["Config"] = dict(original["config"], User="root")
    with pytest.raises(ValueError, match="identity"):
        module.verify_loaded_image(expected, loaded, "c" * 64)


def test_receiver_requires_exact_schema3_sandbox_health(monkeypatch):
    module = receiver()
    healthy = {
        "database": "ready",
        "schema_version": 3,
        "mode": "sandbox",
        "live_effects": "blocked",
    }
    monkeypatch.setattr(module, "run", lambda *args, **kwargs: json.dumps(healthy))
    assert module.health() == healthy
    for change in (
        {"schema_version": 2},
        {"schema_version": 4},
        {"mode": "live"},
        {"live_effects": "enabled"},
    ):
        monkeypatch.setattr(
            module, "run", lambda *args, **kwargs: json.dumps({**healthy, **change})
        )
        with pytest.raises(RuntimeError, match="health/schema"):
            module.health()
