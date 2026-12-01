"""Read and write recordings, baselines and reports under the evals folder."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from app.evals.baseline import Baseline, Comparison
from app.evals.datasets import AgentName, LoadedDataset
from app.evals.markdown import to_markdown
from app.evals.paths import evals_dir
from app.evals.prompts import prompt_fingerprint, prompt_version_of
from app.evals.report import EvalReport


class SetupError(Exception):
    """A recording or baseline is missing or does not match: fix the setup (exit 2)."""


class Recording(BaseModel):
    agent: AgentName
    dataset_version: str
    dataset_sha256: str
    model: str
    prompt_version: str
    prompt_sha: str = ""
    created_at: datetime
    cases: dict[str, list[dict[str, Any]]]


def model_slug(model: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-") or "model"


def recording_path(agent: AgentName, version: str, model: str) -> Path:
    return evals_dir() / "recordings" / agent / version / f"{model_slug(model)}.json"


def baseline_path(agent: AgentName) -> Path:
    return evals_dir() / "baselines" / f"{agent}.json"


def _write_json(path: Path, data: BaseModel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def save_recording(
    loaded: LoadedDataset, model: str, cases: dict[str, list[dict[str, Any]]]
) -> Path:
    """Save the model's answers with the dataset and prompt they were made with."""
    agent = loaded.dataset.agent
    path = recording_path(loaded.dataset.agent, loaded.dataset.version, model)
    _write_json(
        path,
        Recording(
            agent=loaded.dataset.agent,
            dataset_version=loaded.dataset.version,
            dataset_sha256=loaded.sha256,
            model=model,
            prompt_version=prompt_version_of(agent),
            prompt_sha=prompt_fingerprint(agent),
            created_at=datetime.now(UTC),
            cases=cases,
        ),
    )
    return path


def load_recording(loaded: LoadedDataset, model: str) -> Recording:
    path = recording_path(loaded.dataset.agent, loaded.dataset.version, model)
    if not path.is_file():
        raise SetupError(
            f"No recording for {loaded.dataset.agent} with {model}: run live with --record"
        )
    try:
        recording = Recording.model_validate_json(path.read_bytes())
    except ValidationError:
        raise SetupError(f"The recording {path.name} is not valid") from None
    if recording.dataset_sha256 != loaded.sha256:
        raise SetupError(
            f"The recording {path.name} was made from another version of the dataset: "
            "run live with --record again"
        )
    agent = loaded.dataset.agent
    if recording.prompt_version != prompt_version_of(agent) or (
        recording.prompt_sha and recording.prompt_sha != prompt_fingerprint(agent)
    ):
        raise SetupError(
            f"The recording {path.name} was made with another prompt "
            f"(version {recording.prompt_version}, now {prompt_version_of(agent)}): "
            "run live with --record again"
        )
    return recording


def save_baseline(baseline: Baseline) -> Path:
    path = baseline_path(baseline.agent)
    _write_json(path, baseline)
    return path


def load_baseline(agent: AgentName) -> Baseline | None:
    path = baseline_path(agent)
    if not path.is_file():
        return None
    try:
        return Baseline.model_validate_json(path.read_bytes())
    except ValidationError:
        raise SetupError(f"The baseline {path.name} is not valid") from None


def save_report(report: EvalReport, comparison: Comparison, out_dir: Path | None = None) -> Path:
    """Write <agent>-<UTC stamp>-<mode>.json and .md; returns the .json path."""
    folder = out_dir or evals_dir() / "reports"
    stamp = report.started_at.strftime("%Y%m%dT%H%M%SZ")
    base = folder / f"{report.agent}-{stamp}-{report.mode}-{str(report.run_id)[:8]}"
    _write_json(base.with_suffix(".json"), report)
    base.with_suffix(".md").write_text(
        to_markdown(report, comparison), encoding="utf-8", newline="\n"
    )
    return base.with_suffix(".json")
