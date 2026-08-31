from __future__ import annotations

import sys
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[2]
QA_ROOT = PROJECT_ROOT / "QA_Pipeline"
for path in (PROJECT_ROOT, QA_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Werkzeuge import check_task_device_reference as checker
from scripts.pipeline import task_device_reference


def test_catalog_preflight_reports_available_multi_category_catalog(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshot = task_device_reference.TaskReferenceSnapshot(
        mapping={
            "pack_dental_instruments": {
                "categories": ["dual_arm", "umi"],
                "source": "postgres:test/tasks",
            }
        },
        source="postgres:test/tasks",
        available=True,
    )
    monkeypatch.setattr(task_device_reference, "_task_reference_snapshot", lambda: snapshot)

    result = checker.catalog_summary(QA_ROOT)

    assert result["task_count"] == 1
    assert result["multi_category_task_count"] == 1


def test_catalog_preflight_fails_closed_when_reference_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshot = task_device_reference.TaskReferenceSnapshot(
        mapping={}, source="postgres:test/tasks", available=False, error="connection refused"
    )
    monkeypatch.setattr(task_device_reference, "_task_reference_snapshot", lambda: snapshot)

    with pytest.raises(RuntimeError, match="connection refused"):
        checker.catalog_summary(QA_ROOT)
