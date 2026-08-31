from __future__ import annotations

import hashlib
import hmac
import importlib.util
from pathlib import Path


SERVER_PATH = (
    Path(__file__).resolve().parents[2]
    / "deploy"
    / "webhook"
    / "datapipeline_webhook_server.py"
)
SPEC = importlib.util.spec_from_file_location("datapipeline_webhook_server", SERVER_PATH)
assert SPEC and SPEC.loader
SERVER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SERVER)


def test_signature_accepts_gitea_and_github_forms() -> None:
    body = b'{"after":"abc"}'
    secret = b"test-secret"
    signature = hmac.new(secret, body, hashlib.sha256).hexdigest()
    assert SERVER.signature_matches(body, signature, secret)
    assert SERVER.signature_matches(body, f"sha256={signature}", secret)
    assert not SERVER.signature_matches(body, "invalid", secret)


def test_only_exact_master_push_is_accepted() -> None:
    headers = {"X-Gitea-Event": "push"}
    sha = "a" * 40
    payload = {
        "repository": {"full_name": "yangtianyu/DataPipeline"},
        "ref": "refs/heads/master",
        "after": sha,
    }
    assert SERVER.accepted_sha(headers, payload) == ("accepted", sha)

    payload["ref"] = "refs/heads/feature/test"
    assert SERVER.accepted_sha(headers, payload) == ("ignored", "scope")
    payload["ref"] = "refs/heads/master"
    payload["repository"] = {"full_name": "outside/DataPipeline"}
    assert SERVER.accepted_sha(headers, payload) == ("ignored", "scope")


def test_invalid_or_deleted_sha_is_not_started() -> None:
    headers = {"X-Gitea-Event": "push"}
    payload = {
        "repository": {"full_name": "yangtianyu/DataPipeline"},
        "ref": "refs/heads/master",
        "after": "bad",
    }
    assert SERVER.accepted_sha(headers, payload) == ("error", "invalid commit SHA")
    payload["after"] = "0" * 40
    assert SERVER.accepted_sha(headers, payload) == ("ignored", "branch deletion")
