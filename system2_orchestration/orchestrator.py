from __future__ import annotations

from typing import Any

from .fork import ForkManager
from .recovery import DEFAULT_STALENESS_THRESHOLD_SECONDS, RecoveryDecision, decide_recovery
from .state_store import HOT_STATE_MAX_BYTES, TieredStateStore


class ShiftOrchestrator:
    """Orchestrates shift defect processing over a SQL-filtered slice with tiered hot state."""

    def __init__(
        self,
        store: TieredStateStore,
        fork_manager: ForkManager | None = None,
        staleness_threshold_seconds: float = DEFAULT_STALENESS_THRESHOLD_SECONDS,
    ) -> None:
        self.store = store
        self.fork_manager = fork_manager if fork_manager is not None else ForkManager()
        self.staleness_threshold_seconds = staleness_threshold_seconds

    def run_shift(
        self,
        run_id: str,
        shift_id: str,
        now_epoch: float,
        severities: list[str] | None = None,
        limit: int = 50,
        simulate_crash_after: int | None = None,
    ) -> dict[str, Any]:
        existing_hot = self.store.read_hot_state()
        decision: RecoveryDecision = decide_recovery(
            hot_state=existing_hot,
            now_epoch=now_epoch,
            staleness_threshold_seconds=self.staleness_threshold_seconds,
        )

        defect_slice = self.store.query_defects_slice(
            shift_id=shift_id,
            severities=severities,
            limit=limit,
        )

        if decision.mode == "resume" and existing_hot and existing_hot.get("shift_id") == shift_id:
            already_processed = list(existing_hot.get("processed_ids", []))
            seen_set = set(already_processed)
            critical_count = int(existing_hot.get("counts", {}).get("critical", 0))
            processed_ids = already_processed
        else:
            seen_set = set()
            critical_count = 0
            processed_ids = []

        last_defect_id = existing_hot.get("last_defect_id") if decision.mode == "resume" and existing_hot else None
        crashed = False

        for idx, defect in enumerate(defect_slice, start=1):
            did = defect["defect_id"]
            if did in seen_set:
                continue

            processed_ids.append(did)
            seen_set.add(did)
            last_defect_id = did
            if defect["severity"].upper() in {"CRITICAL", "HIGH"}:
                critical_count += 1

            hot_payload = {
                "run_id": run_id,
                "shift_id": shift_id,
                "phase": "running",
                "last_defect_id": last_defect_id,
                "processed_ids": processed_ids,
                "counts": {"total": len(processed_ids), "critical": critical_count},
                "heartbeat_epoch": now_epoch,
            }
            self.store.write_hot_state(hot_payload)

            if simulate_crash_after is not None and idx >= simulate_crash_after:
                crashed = True
                self.store.record_shift_run(
                    run_id=run_id,
                    shift_id=shift_id,
                    status="crashed",
                    processed_count=len(processed_ids),
                    updated_at_epoch=now_epoch,
                )
                break

        final_phase = "crashed" if crashed else "completed"
        final_hot = {
            "run_id": run_id,
            "shift_id": shift_id,
            "phase": final_phase,
            "last_defect_id": last_defect_id,
            "processed_ids": processed_ids,
            "counts": {"total": len(processed_ids), "critical": critical_count},
            "heartbeat_epoch": now_epoch,
        }
        hot_size = self.store.write_hot_state(final_hot)
        self.store.record_shift_run(
            run_id=run_id,
            shift_id=shift_id,
            status=final_phase,
            processed_count=len(processed_ids),
            updated_at_epoch=now_epoch,
        )

        total_db_defects = self.store.count_all_defects()
        return {
            "run_id": run_id,
            "shift_id": shift_id,
            "recovery_mode": decision.mode,
            "recovery_reason": decision.reason,
            "staleness_threshold_seconds": self.staleness_threshold_seconds,
            "sql_filter": {"shift_id": shift_id, "severities": severities, "limit": limit},
            "sliced_defects_count": len(defect_slice),
            "total_historical_defects_in_db": total_db_defects,
            "processed_defect_ids": processed_ids,
            "hot_state_path": str(self.store.hot_state_path),
            "hot_state_bytes": hot_size,
            "hot_state_budget_bytes": HOT_STATE_MAX_BYTES,
            "status": final_phase,
        }