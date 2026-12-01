"""The release gate on the committed evaluation files (no model, no services).

It replays the recorded model answers for every agent and compares them with the saved
baselines. A failure here means a change made the agents worse on a critical case:
see the report under evals/reports/ and README "Evaluations".
"""

import pytest

from app.core.config import Settings
from app.evals.baseline import compare
from app.evals.datasets import AGENTS, AgentName, load_dataset
from app.evals.files import load_baseline, load_recording
from app.evals.providers import ReplayProvider
from app.evals.runner import run_dataset


@pytest.mark.parametrize("agent", AGENTS)
def test_committed_recordings_pass_release_gate(agent: AgentName) -> None:
    loaded = load_dataset(agent)
    baseline = load_baseline(agent)
    assert baseline is not None, f"no baseline for {agent}"
    recording = load_recording(loaded, baseline.model)
    report = run_dataset(
        loaded,
        ReplayProvider(recording.cases, model=recording.model),
        Settings(_env_file=None),
        "replay",
    )
    comparison = compare(report, baseline, loaded.dataset.thresholds)
    assert not comparison.blocking, comparison.reasons
