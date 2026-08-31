from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import tarfile
from pathlib import Path

import pytest


MODULE_PATH = (
    Path(__file__).resolve().parents[2]
    / "deploy"
    / "webhook"
    / "datapipeline_artifact.py"
)
SPEC = importlib.util.spec_from_file_location("datapipeline_artifact", MODULE_PATH)
assert SPEC and SPEC.loader
ARTIFACT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ARTIFACT)


def _release_tree(root: Path, sha: str) -> None:
    for relative in ARTIFACT.REQUIRED_PATHS:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# fixture\n", encoding="utf-8")
    wheels = root / "wheels"
    wheels.mkdir()
    wheel = wheels / "fixture-1.0-py3-none-any.whl"
    wheel.write_bytes(b"wheel fixture")
    (root / ".datapipeline-release-sha").write_text(sha + "\n", encoding="utf-8")
    (root / "release-manifest.json").write_text(
        json.dumps(
            {
                "repository": ARTIFACT.REPOSITORY,
                "commit": sha,
                "artifact_format": ARTIFACT.ARTIFACT_FORMAT,
                "wheels": [
                    {
                        "name": wheel.name,
                        "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest(),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )


def test_valid_release_extracts_and_validates(tmp_path: Path) -> None:
    sha = "a" * 40
    source = tmp_path / "source"
    source.mkdir()
    _release_tree(source, sha)
    archive = tmp_path / "release.tar.gz"
    with tarfile.open(archive, "w:gz") as handle:
        for path in sorted(source.rglob("*")):
            handle.add(path, arcname=path.relative_to(source), recursive=False)
    destination = tmp_path / "destination"
    destination.mkdir()

    ARTIFACT.safe_extract(archive, destination)
    manifest = ARTIFACT.validate_release(destination, sha)

    assert manifest["commit"] == sha


def test_path_traversal_is_rejected_before_extraction(tmp_path: Path) -> None:
    archive = tmp_path / "unsafe.tar.gz"
    with tarfile.open(archive, "w:gz") as handle:
        info = tarfile.TarInfo("../escape")
        info.size = 4
        handle.addfile(info, io.BytesIO(b"nope"))
    destination = tmp_path / "destination"
    destination.mkdir()

    with pytest.raises(ValueError, match="unsafe release path"):
        ARTIFACT.safe_extract(archive, destination)

    assert not (tmp_path / "escape").exists()


def test_wrong_release_sha_and_extra_wheel_are_rejected(tmp_path: Path) -> None:
    root = tmp_path / "release"
    root.mkdir()
    _release_tree(root, "a" * 40)
    with pytest.raises(ValueError, match="release marker"):
        ARTIFACT.validate_release(root, "b" * 40)

    (root / "wheels" / "undeclared-1.0-py3-none-any.whl").write_bytes(b"extra")
    with pytest.raises(ValueError, match="wheelhouse does not match"):
        ARTIFACT.validate_release(root, "a" * 40)
