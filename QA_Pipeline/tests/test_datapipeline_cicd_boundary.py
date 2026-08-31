from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
WEBHOOK_ROOT = PROJECT_ROOT / "deploy" / "webhook"


def test_host_job_serializes_supersedes_and_is_idempotent() -> None:
    job = (WEBHOOK_ROOT / "datapipeline_webhook_job.sh").read_text(encoding="utf-8")
    lock = job.index('flock -w 5400 9')
    current_tip = job.index('rev-parse refs/heads/master')
    completed = job.index('if [[ -f "$COMPLETED_DIR/$target_sha" ]]')
    build = job.index('docker run --rm')

    assert lock < current_tip < completed < build
    assert 'write_deploy_state skipped superseded' in job
    assert 'write_deploy_state success already-deployed' in job
    assert '--read-only' in job
    assert '--cap-drop ALL' in job
    assert '--security-opt no-new-privileges' in job
    assert '/home/xinzhi/.qa_task_db_env' not in job
    assert 'DataPipeline-deploy/webhook/secret' not in job


def test_fixed_deployer_switches_atomically_and_rolls_back() -> None:
    deployer = (WEBHOOK_ROOT / "datapipeline-webhook-deploy-v1.sh").read_text(
        encoding="utf-8"
    )
    preflight = deployer.index('"$release_dir/Werkzeuge/check_task_device_reference.py"')
    stop = deployer.index('systemctl --user stop "$LISTENER_SERVICE"', preflight)
    switch = deployer.index('mv -Tf "$next_link" "$CURRENT_LINK"')
    health = deployer.index('Werkzeuge/check_event_listener_health.py')

    assert preflight < stop < switch < health
    assert "trap finish_or_rollback EXIT" in deployer
    assert 'mv -Tf "$rollback_link" "$CURRENT_LINK"' in deployer
    assert 'systemctl --user stop "$LISTENER_SERVICE" "$DASHBOARD_SERVICE"' in deployer
    assert 'restore_services' in deployer
    assert 'readlink -f "$release_dir/outputs"' in deployer


def test_actions_workflows_are_absent_after_webhook_cutover() -> None:
    workflow_root = PROJECT_ROOT / ".gitea" / "workflows"
    assert not list(workflow_root.glob("*.yml"))
    assert not list(workflow_root.glob("*.yaml"))


def test_release_wheelhouse_targets_ubuntu_2204_and_python_310() -> None:
    verifier = (WEBHOOK_ROOT / "datapipeline_ci_verify.sh").read_text(encoding="utf-8")
    assert "--python-version 3.10" in verifier
    assert "--abi cp310" in verifier
    assert "--platform manylinux_2_28_x86_64" in verifier
    assert "--platform manylinux2014_x86_64" in verifier
