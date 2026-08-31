from __future__ import annotations

import importlib.util
import json
from pathlib import Path


SERVER_PATH = (
    Path(__file__).resolve().parents[2]
    / "deploy"
    / "webhook"
    / "datapipeline_deploy_status_server.py"
)
SPEC = importlib.util.spec_from_file_location("datapipeline_deploy_status_server", SERVER_PATH)
assert SPEC and SPEC.loader
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)


def test_client_allowlist() -> None:
    assert SERVER.client_is_allowed("127.0.0.1")
    assert SERVER.client_is_allowed("192.168.50.42")
    assert not SERVER.client_is_allowed("192.168.51.42")
    assert not SERVER.client_is_allowed("not-an-address")


def test_sanitize_log_redacts_common_credentials() -> None:
    source = (
        "Authorization: token abc.def-123\n"
        "PASSWORD=hunter2\n"
        "api_token: token-value\n"
        "clone http://user:password@example.invalid/repo\n"
    )
    result = SERVER.sanitize_log(source)
    assert "abc.def-123" not in result
    assert "hunter2" not in result
    assert "token-value" not in result
    assert ":password@" not in result
    assert result.count("[REDACTED]") == 4


def test_state_and_log_are_regular_files_only(tmp_path: Path) -> None:
    sha = "a" * 40
    state_root = tmp_path / "status"
    log_root = tmp_path / "logs"
    state_root.mkdir()
    log_root.mkdir()
    old_state_root = SERVER.STATUS_ROOT
    old_log_root = SERVER.LOG_ROOT
    SERVER.STATUS_ROOT = state_root
    SERVER.LOG_ROOT = log_root
    try:
        (state_root / f"{sha}.json").write_text(
            json.dumps({"state": "running", "stage": "verification-build"}),
            encoding="utf-8",
        )
        (log_root / f"{sha}.log").write_text(
            "PASSWORD=do-not-show\nlast line\n", encoding="utf-8"
        )
        assert SERVER.read_state(sha)["state"] == "running"
        assert SERVER.read_log_tail(sha) == "PASSWORD=[REDACTED]\nlast line"

        outside = tmp_path / "outside.json"
        outside.write_text('{"state":"success"}\n', encoding="utf-8")
        (state_root / f"{'c' * 40}.json").symlink_to(outside)
        assert SERVER.read_state("c" * 40)["state"] == "unknown"
    finally:
        SERVER.STATUS_ROOT = old_state_root
        SERVER.LOG_ROOT = old_log_root


def test_status_path_is_exact() -> None:
    sha = "b" * 40
    assert SERVER.STATUS_PATH_RE.fullmatch(f"/deploy-status/{sha}")
    assert SERVER.STATUS_PATH_RE.fullmatch(f"/deploy-status/{sha}.json")
    assert not SERVER.STATUS_PATH_RE.fullmatch("/deploy-status/../../etc/passwd")
    assert not SERVER.STATUS_PATH_RE.fullmatch(f"/deploy-status/{sha}/extra")
