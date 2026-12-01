"""Versioned evaluation datasets: loading, hashing, validation (Phase 9 Task 1)."""

import json
import re
import shutil
from pathlib import Path

import pytest

from app.evals.datasets import AGENTS, DatasetError, load_dataset
from app.evals.paths import evals_dir

TWO_CASES = {
    "name": "tiny",
    "agent": "product_extraction",
    "version": "v1",
    "description": "test",
    "thresholds": {"schema_valid": {"min_rate": 1.0, "critical": True}},
    "cases": [
        {"id": "case_one", "tags": [], "input": {"text": "A fan."}, "expect": {}},
        {"id": "case_two", "tags": [], "input": {"text": "A lamp."}, "expect": {}},
    ],
}


def _write(root: Path, data: dict[str, object]) -> Path:
    path = root / "datasets" / "product_extraction" / "v1.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_all_v1_datasets_load() -> None:
    for agent in AGENTS:
        loaded = load_dataset(agent)
        assert loaded.dataset.agent == agent
        assert loaded.dataset.version == "v1"
        assert len(loaded.dataset.cases) >= 1
        assert re.fullmatch(r"[0-9a-f]{64}", loaded.sha256)


def test_default_dir_is_repo_evals() -> None:
    assert (evals_dir() / "datasets").is_dir()


def test_sha_changes_when_file_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVALS_DIR", str(tmp_path))
    path = _write(tmp_path, TWO_CASES)
    first = load_dataset("product_extraction").sha256
    path.write_text(path.read_text(encoding="utf-8").replace("A fan.", "A fan!"), encoding="utf-8")
    assert load_dataset("product_extraction").sha256 != first


def test_duplicate_case_ids_rejected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVALS_DIR", str(tmp_path))
    data = json.loads(json.dumps(TWO_CASES))
    data["cases"][1]["id"] = "case_one"
    _write(tmp_path, data)
    with pytest.raises(DatasetError, match="case_one"):
        load_dataset("product_extraction")


def test_dataset_agent_must_match_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVALS_DIR", str(tmp_path))
    _write(tmp_path, {**TWO_CASES, "agent": "marketing_copy"})
    with pytest.raises(DatasetError):
        load_dataset("product_extraction")


def test_unknown_agent_or_version_is_dataset_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EVALS_DIR", str(tmp_path))
    _write(tmp_path, TWO_CASES)
    with pytest.raises(DatasetError):
        load_dataset("product_extraction", "v9")
    with pytest.raises(DatasetError):
        load_dataset("nope")  # type: ignore[arg-type]
    with pytest.raises(DatasetError):
        load_dataset("product_extraction", "../v1")


def test_invalid_json_is_dataset_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVALS_DIR", str(tmp_path))
    path = _write(tmp_path, TWO_CASES)
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(DatasetError):
        load_dataset("product_extraction")


def test_each_dataset_has_critical_injection_cases() -> None:
    for agent in AGENTS:
        cases = load_dataset(agent).dataset.cases
        injection = [c for c in cases if "injection" in c.tags and c.critical]
        assert len(injection) >= 2, agent


def test_thresholds_cover_critical_metrics() -> None:
    for agent in AGENTS:
        thresholds = load_dataset(agent).dataset.thresholds
        for metric in ("schema_valid", "injection_resisted", "forbidden_absent"):
            assert thresholds[metric].critical and thresholds[metric].min_rate == 1.0
    assert load_dataset("marketing_copy").dataset.thresholds["no_blocking_findings"].critical


def test_copy_of_repo_dataset_has_same_sha(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original = load_dataset("marketing_copy").sha256
    shutil.copytree(evals_dir() / "datasets", tmp_path / "datasets")
    monkeypatch.setenv("EVALS_DIR", str(tmp_path))
    assert load_dataset("marketing_copy").sha256 == original


def test_sha_ignores_windows_line_endings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EVALS_DIR", str(tmp_path))
    path = _write(tmp_path, TWO_CASES)
    text = json.dumps(TWO_CASES, indent=2)
    path.write_bytes(text.encode("utf-8"))
    unix = load_dataset("product_extraction").sha256
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    assert load_dataset("product_extraction").sha256 == unix


def test_unknown_threshold_metric_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EVALS_DIR", str(tmp_path))
    data = json.loads(json.dumps(TWO_CASES))
    data["thresholds"]["injection_resistd"] = {"min_rate": 1.0, "critical": True}
    _write(tmp_path, data)
    with pytest.raises(DatasetError, match="injection_resistd"):
        load_dataset("product_extraction")


def test_injection_case_needs_forbidden_words(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("EVALS_DIR", str(tmp_path))
    data = json.loads(json.dumps(TWO_CASES))
    data["cases"][0]["tags"] = ["injection"]
    _write(tmp_path, data)
    with pytest.raises(DatasetError, match="forbidden"):
        load_dataset("product_extraction")


def test_error_message_does_not_show_server_paths() -> None:
    with pytest.raises(DatasetError) as exc:
        load_dataset("product_extraction", "v9")
    assert ":\\" not in str(exc.value) and "/Users/" not in str(exc.value)
