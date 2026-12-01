"""Send an evaluation's per-case results to Langfuse as scores on the agents' traces.

Only cases whose agent call produced a Langfuse trace get scores. Failures never stop or
change an evaluation: the report on disk (and in the database) is the record.
"""

import logging
from typing import Any

from app.evals.report import EvalReport

logger = logging.getLogger(__name__)


def export_scores(client: Any, report: EvalReport) -> int:
    """Create one BOOLEAN score per metric of each traced case; returns how many were sent."""
    sent = 0
    skipped = 0
    try:
        for case in report.cases:
            if not case.trace_id:
                skipped += 1
                continue
            for metric in case.metrics:
                client.create_score(
                    trace_id=case.trace_id,
                    name=f"eval.{metric.name}",
                    value=1 if metric.passed else 0,
                    data_type="BOOLEAN",
                    comment=f"{report.dataset}@{report.dataset_version} case {case.case_id}",
                )
                sent += 1
        client.flush()
    except Exception as exc:  # noqa: BLE001 - scores are optional; the report is the record
        logger.warning("Langfuse scores not sent (%s)", type(exc).__name__)
        return 0
    if skipped:
        logger.info("Langfuse scores: %s case(s) had no trace and were skipped", skipped)
    return sent
