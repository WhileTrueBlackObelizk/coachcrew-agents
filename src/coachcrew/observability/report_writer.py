"""Writes the plan and the run report of one run to a JSON file in the runs/ directory."""

import json
import re
from datetime import UTC, datetime
from pathlib import Path

from coachcrew.graph.run import PipelineResult


def write_run_report(result: PipelineResult, runs_dir: str | Path) -> Path:
    """Save `runs/<UTC timestamp>_<run_id>.json` and return its path.

    The file holds the plan and the report. It never holds the client profile, so profile notes
    cannot end up on disk through this function.
    """
    directory = Path(runs_dir)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    safe_run_id = re.sub(r"[^A-Za-z0-9_-]", "_", result.report.run_id)
    path = directory / f"{stamp}_{safe_run_id}.json"
    payload = result.model_dump(mode="json")
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
