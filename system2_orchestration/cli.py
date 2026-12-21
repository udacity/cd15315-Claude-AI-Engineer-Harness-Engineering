from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .fork import ForkManager
from .orchestrator import ShiftOrchestrator
from .state_store import DefectRecord, TieredStateStore


def seed_sample_defects(store: TieredStateStore) -> None:
    records = [
        DefectRecord("DEF-01", "SHIFT-A", "CRITICAL", "auth", "Token refresh timeout", "2026-12-21T08:00:00Z"),
        DefectRecord("DEF-02", "SHIFT-A", "HIGH", "billing", "Invoice retry spike", "2026-12-21T08:15:00Z"),
        DefectRecord("DEF-03", "SHIFT-A", "LOW", "ui", "Tooltip alignment", "2026-12-21T08:30:00Z"),
        DefectRecord("DEF-04", "SHIFT-B", "CRITICAL", "db", "Connection pool saturation", "2026-12-21T16:00:00Z"),
        DefectRecord("DEF-05", "SHIFT-B", "MEDIUM", "api", "Latency drift on search", "2026-12-21T16:20:00Z"),
        DefectRecord("DEF-06", "SHIFT-OLD", "HIGH", "auth", "Legacy session expiry", "2026-11-01T10:00:00Z"),
    ]
    store.insert_defects(records)


def run_demo(artifacts_dir: Path | None = None) -> dict[str, Any]:
    base_dir = artifacts_dir or (Path(__file__).resolve().parent / "artifacts")
    base_dir.mkdir(parents=True, exist_ok=True)

    store = TieredStateStore(
        db_path=base_dir / "defects.sqlite",
        hot_state_path=base_dir / "hot_state.json",
    )
    seed_sample_defects(store)

    fm = ForkManager()
    orch = ShiftOrchestrator(store=store, fork_manager=fm, staleness_threshold_seconds=300.0)
    run_summary = orch.run_shift(
        run_id="run_s2_shift_a",
        shift_id="SHIFT-A",
        now_epoch=1766347200.0,
        severities=["CRITICAL", "HIGH"],
        limit=20,
    )

    hot_snapshot = store.read_hot_state() or {}
    fork_a = fm.create_fork("fork_auth_hyp", hot_snapshot, "Auth token contention")
    fork_b = fm.create_fork("fork_billing_hyp", hot_snapshot, "Billing retry storm")
    fm.record_finding("fork_auth_hyp", "root_cause", "JWT clock skew", note="Checked auth logs")
    fm.record_finding("fork_billing_hyp", "root_cause", "Idempotency lock wait", note="Checked billing queue")

    artifact = {
        "shift_run": run_summary,
        "forks_isolated": {
            "main_processed_ids": hot_snapshot.get("processed_ids", []),
            "fork_a_scratchpad": fork_a.scratchpad,
            "fork_b_scratchpad": fork_b.scratchpad,
        },
    }
    (base_dir / "shift_run.json").write_text(json.dumps(artifact, indent=2), encoding="utf-8")
    return artifact


def main() -> None:
    parser = argparse.ArgumentParser(description="Run System 2 orchestration demo.")
    args = parser.parse_args()
    _ = args
    summary = run_demo()
    print(
        json.dumps(
            {
                "run_id": summary["shift_run"]["run_id"],
                "hot_state_bytes": summary["shift_run"]["hot_state_bytes"],
                "sliced_defects_count": summary["shift_run"]["sliced_defects_count"],
                "total_historical_defects_in_db": summary["shift_run"]["total_historical_defects_in_db"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()