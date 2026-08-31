from __future__ import annotations

import os
import subprocess
import textwrap
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DISCOVERY_SCRIPT = PROJECT_ROOT / "deploy" / "discover_legacy_dashboard.sh"


def test_runner_registration_file_is_portable_across_host_and_sandbox() -> None:
    config = (PROJECT_ROOT / "deploy" / "gitea-runner-prod-config.yaml").read_text(
        encoding="utf-8"
    )
    assert "file: .runner" in config
    assert "file: /runner/.runner" not in config


def test_fixed_webhook_deployer_uses_reviewed_user_systemd_units() -> None:
    deploy_script = (
        PROJECT_ROOT / "deploy" / "webhook" / "datapipeline-webhook-deploy-v1.sh"
    ).read_text(encoding="utf-8")
    installer = (
        PROJECT_ROOT / "deploy" / "install_datapipeline_webhook_cicd.sh"
    ).read_text(encoding="utf-8")
    dashboard_unit = (PROJECT_ROOT / "deploy" / "datapipeline-dashboard.service").read_text(
        encoding="utf-8"
    )
    assert not (PROJECT_ROOT / ".gitea" / "workflows" / "deploy.yml").exists()
    assert "datapipeline-dashboard.service" in installer
    assert "datapipeline-event-listener.service" in installer
    assert 'verify_file_hash "$SYSTEMD_USER_DIR/$DASHBOARD_SERVICE"' in deploy_script
    assert 'verify_file_hash "$SYSTEMD_USER_DIR/$LISTENER_SERVICE"' in deploy_script
    assert "Environment=DASHBOARD_RUN_BACKEND=systemd" in dashboard_unit
    assert '"http://127.0.0.1:4131/api/status", timeout=3' in deploy_script
    assert 'launcher.get("configured_backend") != "systemd"' in deploy_script
    assert 'not launcher.get("systemd_available")' in deploy_script


def test_production_dcs_and_task_catalog_are_checked_before_service_stop() -> None:
    deploy_script = (
        PROJECT_ROOT / "deploy" / "webhook" / "datapipeline-webhook-deploy-v1.sh"
    ).read_text(encoding="utf-8")
    control_script = (
        PROJECT_ROOT / "QA_Pipeline" / "scripts" / "event_listener_control.sh"
    ).read_text(encoding="utf-8")
    dcs_check = deploy_script.index('"$release_dir/Werkzeuge/check_dcs_config.py"')
    task_check = deploy_script.index(
        '"$release_dir/Werkzeuge/check_task_device_reference.py"'
    )
    service_stop = deploy_script.index(
        'systemctl --user stop "$LISTENER_SERVICE"', task_check
    )
    assert 'readonly DCS_CONFIG_FILE="$PERSISTENT_ROOT/dcp-sdk/dcs_config.json"' in deploy_script
    assert 'readonly LISTENER_PHASES="1,2,3,7"' in deploy_script
    assert 'Werkzeuge/check_dcs_config.py' in deploy_script
    assert 'Werkzeuge/check_task_device_reference.py' in deploy_script
    assert 'source "$TASK_DB_ENV_FILE"' in deploy_script
    assert '--phases "$LISTENER_PHASES"' in deploy_script
    assert dcs_check < service_stop
    assert task_check < service_stop
    assert 'DCS_CONFIG_FILE="$EXPLICIT_DCS_CONFIG_FILE"' in control_script


def test_discovers_dashboard_user_service_safely(tmp_path: Path) -> None:
    proc_root = tmp_path / "proc"
    process_dir = proc_root / "4242"
    process_dir.mkdir(parents=True)
    (process_dir / "cmdline").write_bytes(
        b"python3\x00QA_Pipeline/scripts/qa_control_dashboard.py\x00--port\x004131\x00"
    )
    (process_dir / "cgroup").write_text(
        "0::/user.slice/user-1001.slice/user@1001.service/app.slice/qualitycheck.service\n",
        encoding="utf-8",
    )
    (process_dir / "status").write_text("Name:\tpython3\nPPid:\t1\n", encoding="utf-8")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "ss").write_text(
        "#!/usr/bin/env bash\nprintf '%s\\n' 'LISTEN 0 5 0.0.0.0:4131 0.0.0.0:* users:((\"python3\",pid=4242,fd=3))'\n",
        encoding="utf-8",
    )
    (bin_dir / "systemctl").write_text(
        textwrap.dedent(
            """\
            #!/usr/bin/env bash
            case "$*" in
              "--user show qualitycheck.service -p ActiveState --value") echo active ;;
              "--user show qualitycheck.service -p MainPID --value") echo 4242 ;;
              *) exit 2 ;;
            esac
            """
        ),
        encoding="utf-8",
    )
    (bin_dir / "ss").chmod(0o755)
    (bin_dir / "systemctl").chmod(0o755)

    env = os.environ.copy()
    env.update({"PATH": f"{bin_dir}:{env['PATH']}", "PROC_ROOT": str(proc_root)})
    completed = subprocess.run(
        [str(DISCOVERY_SCRIPT)],
        cwd=PROJECT_ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=10,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "qualitycheck.service"
    assert "已确认旧 Dashboard" in completed.stderr


def test_rejects_non_dashboard_process(tmp_path: Path) -> None:
    proc_root = tmp_path / "proc"
    process_dir = proc_root / "5151"
    process_dir.mkdir(parents=True)
    (process_dir / "cmdline").write_bytes(b"python3\0unrelated_server.py\0")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "ss").write_text(
        "#!/usr/bin/env bash\nprintf '%s\\n' 'LISTEN 0 5 0.0.0.0:4131 0.0.0.0:* users:((\"python3\",pid=5151,fd=3))'\n",
        encoding="utf-8",
    )
    (bin_dir / "ss").chmod(0o755)
    env = os.environ.copy()
    env.update({"PATH": f"{bin_dir}:{env['PATH']}", "PROC_ROOT": str(proc_root)})
    completed = subprocess.run(
        [str(DISCOVERY_SCRIPT)],
        cwd=PROJECT_ROOT,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=10,
        check=False,
    )
    assert completed.returncode != 0
    assert "不是 DataPipeline QA Dashboard" in completed.stderr
