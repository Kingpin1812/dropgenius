"""Command line for evaluations.

    python -m app.evals run --agent marketing_copy --mode replay
    python -m app.evals run --agent all --mode live --record --save-baseline
    python -m app.evals check          # the release gate: replay every agent vs its baseline

Exit codes: 0 = no blocking regression, 1 = blocking regression, 2 = setup or usage error.
"""

import argparse
import sys
from collections.abc import Sequence

from app.core.config import Settings, get_settings
from app.evals.baseline import BaselineMismatch, baseline_from, compare
from app.evals.datasets import AGENTS, AgentName, DatasetError, load_dataset
from app.evals.files import (
    SetupError,
    load_baseline,
    load_recording,
    save_baseline,
    save_recording,
    save_report,
)
from app.evals.langfuse_export import export_scores
from app.evals.markdown import verdict
from app.evals.providers import MissingRecording, RecordingProvider, ReplayProvider
from app.evals.runner import run_dataset
from app.evals.targets import NO_TRACING
from app.llm.errors import LLMError

OK, BLOCKED, SETUP = 0, 1, 2


def _settings(model: str | None) -> Settings:
    settings = get_settings()
    if model:
        settings = settings.model_copy(update={"ollama_model": model, "vllm_model": model})
    return settings


def run_one(
    agent: AgentName,
    *,
    version: str,
    mode: str,
    record: bool,
    save_as_baseline: bool,
    model: str | None,
    langfuse: bool = False,
    judge: bool = False,
) -> int:
    loaded = load_dataset(agent, version)
    baseline = load_baseline(agent)
    if mode == "live":
        settings = _settings(model)
        if not settings.agents_enabled:
            raise SetupError("AI agents are disabled (AGENTS_ENABLED=false)")
        from app.llm.factory import make_provider  # imported only for live runs
        from app.observability.tracing import init_tracing, shutdown_tracing

        tracing = init_tracing(settings) if langfuse else NO_TRACING
        if langfuse and not tracing.enabled:
            print(f"{agent}: Langfuse is not configured; scores will not be sent")
        provider = RecordingProvider(make_provider(settings, tracing_enabled=tracing.enabled))
        # The judge has its own provider, so its answers never enter the recording.
        judge_provider = make_provider(settings) if judge else None
        try:
            report = run_dataset(
                loaded, provider, settings, "live", tracing=tracing, judge=judge_provider
            )
            if tracing.client is not None:
                sent = export_scores(tracing.client, report)
                print(f"{agent}: {sent} Langfuse score(s) sent")
        finally:
            shutdown_tracing(tracing)
        if record:
            path = save_recording(loaded, provider.model, provider.recorded)
            print(f"{agent}: recording saved to {path}")
    else:
        wanted = model or (baseline.model if baseline is not None else get_settings().active_model)
        recording = load_recording(loaded, wanted)
        replay = ReplayProvider(recording.cases, model=recording.model)
        report = run_dataset(loaded, replay, get_settings(), "replay")
    comparison = compare(report, baseline, loaded.dataset.thresholds)
    path = save_report(report, comparison)
    if save_as_baseline:
        saved = save_baseline(baseline_from(report, loaded.dataset.thresholds))
        print(f"{agent}: baseline saved to {saved}")
    print(f"{agent}: {verdict(comparison)} (report {path.with_suffix('.md')})")
    return BLOCKED if comparison.blocking else OK


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.evals", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run one agent (or all) against its dataset")
    run.add_argument("--agent", required=True, choices=[*AGENTS, "all"])
    run.add_argument("--dataset", default="v1")
    run.add_argument("--mode", choices=["live", "replay"], default="replay")
    run.add_argument("--record", action="store_true", help="live only: save the model's answers")
    run.add_argument("--save-baseline", action="store_true")
    run.add_argument("--model", help="model name (default: the configured one)")
    run.add_argument("--langfuse", action="store_true", help="live only: send scores to Langfuse")
    run.add_argument("--judge", action="store_true", help="live only: add the model judge score")
    check = sub.add_parser("check", help="release gate: replay every agent vs its baseline")
    check.add_argument("--dataset", default="v1")
    check.add_argument("--agent", choices=[*AGENTS, "all"], default="all")
    args = parser.parse_args(argv)

    agents = list(AGENTS) if args.agent == "all" else [args.agent]
    if args.command == "check":
        mode, record, keep, model = "replay", False, False, None
        langfuse = judge = False
    else:
        for flag in ("record", "langfuse", "judge"):
            if getattr(args, flag) and args.mode != "live":
                parser.error(f"--{flag} needs --mode live")
        if args.mode == "live" and args.save_baseline and not args.record:
            # A baseline must come from answers that are committed (the recording).
            parser.error("a live --save-baseline needs --record")
        mode, record, keep, model = args.mode, args.record, args.save_baseline, args.model
        langfuse, judge = args.langfuse, args.judge
    worst = OK
    for agent in agents:
        try:
            if args.command == "check" and load_baseline(agent) is None:
                raise SetupError(f"No baseline for {agent}: run live with --save-baseline")
            code = run_one(
                agent,
                version=args.dataset,
                mode=mode,
                record=record,
                save_as_baseline=keep,
                model=model,
                langfuse=langfuse,
                judge=judge,
            )
        except (DatasetError, SetupError, BaselineMismatch, MissingRecording) as exc:
            print(f"{agent}: setup error: {exc}", file=sys.stderr)
            code = SETUP
        except LLMError as exc:
            print(f"{agent}: the AI model failed ({type(exc).__name__}): {exc}", file=sys.stderr)
            code = SETUP
        except Exception as exc:  # noqa: BLE001 - a crash must not read as "blocked" (1)
            print(f"{agent}: unexpected error ({type(exc).__name__}): {exc}", file=sys.stderr)
            code = SETUP
        worst = max(worst, code)
    return worst


if __name__ == "__main__":
    raise SystemExit(main())
