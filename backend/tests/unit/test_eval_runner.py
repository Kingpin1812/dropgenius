"""The eval runner calls the real agent functions with replayed (or recorded) model answers."""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from app.core.config import Settings
from app.evals.datasets import load_dataset
from app.evals.prompts import prompt_version_of
from app.evals.providers import MissingRecording, RecordingProvider, ReplayProvider
from app.evals.runner import run_dataset
from app.llm.errors import InvalidModelOutput
from tests.fakes import FakeProvider

SETTINGS = Settings(_env_file=None)
GOOD = {
    "name": "USB Neck Fan",
    "category": "Fans",
    "features": [{"feature": "3 speeds", "quote": "3 speed settings"}],
    "missing_information": [],
}
DATASET = {
    "name": "tiny",
    "agent": "product_extraction",
    "version": "v1",
    "description": "test",
    "thresholds": {"schema_valid": {"min_rate": 1.0, "critical": True}},
    "cases": [
        {
            "id": "fan_ok",
            "input": {"text": "USB Neck Fan with 3 speed settings."},
            "expect": {"name_contains": "neck fan", "forbidden": ["diabetes"]},
        },
        {
            "id": "fan_bad_output",
            "critical": True,
            "input": {"text": "USB Neck Fan with 3 speed settings."},
            "expect": {"name_contains": "neck fan"},
        },
    ],
}


@pytest.fixture
def tiny(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("EVALS_DIR", str(tmp_path))
    path = tmp_path / "datasets" / "product_extraction" / "v1.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(DATASET), encoding="utf-8")
    return load_dataset("product_extraction")


def test_run_dataset_scores_every_case(tiny: Any) -> None:
    replay = ReplayProvider({"fan_ok": [GOOD], "fan_bad_output": [GOOD]}, model="llama3.2:latest")
    report = run_dataset(tiny, replay, SETTINGS, "replay")
    assert [c.case_id for c in report.cases] == ["fan_ok", "fan_bad_output"]
    assert report.metrics["schema_valid"].total == 2
    assert report.metrics["schema_valid"].passed == 2
    assert report.metrics["forbidden_absent"].total == 1
    assert all(c.passed for c in report.cases)


def test_invalid_output_counts_as_failed_case(tiny: Any) -> None:
    missing_field = {"name": "Fan"}  # no features / category: fails the agent's schema
    replay = ReplayProvider({"fan_ok": [GOOD], "fan_bad_output": [missing_field]}, model="m")
    report = run_dataset(tiny, replay, SETTINGS, "replay")
    bad = report.cases[1]
    assert bad.passed is False and bad.critical is True
    assert bad.error == "invalid model output"
    assert report.metrics["schema_valid"].passed == 1


def test_recorded_invalid_output_replays_as_invalid(tiny: Any) -> None:
    replay = ReplayProvider(
        {"fan_ok": [GOOD], "fan_bad_output": [{"__error__": "invalid_output"}]}, model="m"
    )
    report = run_dataset(tiny, replay, SETTINGS, "replay")
    assert report.cases[1].error == "invalid model output"


def test_missing_recording_names_the_case(tiny: Any) -> None:
    with pytest.raises(MissingRecording, match="fan_bad_output"):
        run_dataset(tiny, ReplayProvider({"fan_ok": [GOOD]}, model="m"), SETTINGS, "replay")


def test_recording_provider_records_per_case(tiny: Any) -> None:
    recorder = RecordingProvider(FakeProvider(GOOD))
    report = run_dataset(tiny, recorder, SETTINGS, "live")
    assert set(recorder.recorded) == {"fan_ok", "fan_bad_output"}
    assert recorder.recorded["fan_ok"] == [GOOD]
    assert report.mode == "live" and report.model == "llama3.2:latest"


def test_recording_provider_records_invalid_output(tiny: Any) -> None:
    recorder = RecordingProvider(FakeProvider(error=InvalidModelOutput(3)))
    run_dataset(tiny, recorder, SETTINGS, "live")
    assert recorder.recorded["fan_ok"] == [{"__error__": "invalid_output"}]


def test_replay_returns_outputs_in_order() -> None:
    class Out(BaseModel):
        n: int

    replay = ReplayProvider({"c": [{"n": 1}, {"n": 2}]}, model="m")
    replay.start_case("c")
    got = [replay.generate_structured(messages=[], output_model=Out, generation_name="g").data.n]
    got.append(
        replay.generate_structured(messages=[], output_model=Out, generation_name="g").data.n
    )
    assert got == [1, 2]
    with pytest.raises(MissingRecording):
        replay.generate_structured(messages=[], output_model=Out, generation_name="g")


def test_report_has_versions_and_sha(tiny: Any) -> None:
    replay = ReplayProvider({"fan_ok": [GOOD], "fan_bad_output": [GOOD]}, model="m")
    report = run_dataset(tiny, replay, SETTINGS, "replay")
    assert report.dataset_sha256 == tiny.sha256
    assert (report.agent, report.dataset_version) == ("product_extraction", "v1")
    assert report.prompt_version == prompt_version_of("product_extraction") == "1"
    assert report.rules_version == "marketing-rules-v2"
    assert report.finished_at >= report.started_at


def test_latency_percentiles(tiny: Any) -> None:
    replay = ReplayProvider({"fan_ok": [GOOD], "fan_bad_output": [GOOD]}, model="m")
    report = run_dataset(tiny, replay, SETTINGS, "replay")
    assert 0 <= report.latency_p50_ms <= report.latency_p95_ms


def test_output_excerpt_is_short(tiny: Any) -> None:
    long = {**GOOD, "missing_information": ["x" * 100] * 10}
    replay = ReplayProvider({"fan_ok": [long], "fan_bad_output": [GOOD]}, model="m")
    report = run_dataset(tiny, replay, SETTINGS, "replay")
    assert len(report.cases[0].output_excerpt) <= 500


def test_all_agents_have_prompt_versions() -> None:
    for agent in ("product_extraction", "trend_candidates", "marketing_copy"):
        assert prompt_version_of(agent)  # type: ignore[arg-type]
