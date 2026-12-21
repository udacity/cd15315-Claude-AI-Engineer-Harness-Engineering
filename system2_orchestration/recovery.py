from __future__ import annotations

from dataclasses import dataclass
from typing import Any

DEFAULT_STALENESS_THRESHOLD_SECONDS = 300.0


@dataclass
class RecoveryDecision:
    mode: str  # "resume" or "fresh"
    reason: str
    age_seconds: float | None
    staleness_threshold_seconds: float
    resume_from_defect_id: str | None = None


def decide_recovery(
    hot_state: dict[str, Any] | None,
    now_epoch: float,
    staleness_threshold_seconds: float = DEFAULT_STALENESS_THRESHOLD_SECONDS,
) -> RecoveryDecision:
    """Decide whether to resume from hot_state or start fresh based on staleness threshold."""
    if not hot_state:
        return RecoveryDecision(
            mode="fresh",
            reason="No existing hot state checkpoint found.",
            age_seconds=None,
            staleness_threshold_seconds=staleness_threshold_seconds,
        )

    if hot_state.get("phase") == "completed":
        return RecoveryDecision(
            mode="fresh",
            reason="Prior shift run already completed; starting fresh run.",
            age_seconds=max(0.0, now_epoch - float(hot_state.get("heartbeat_epoch", now_epoch))),
            staleness_threshold_seconds=staleness_threshold_seconds,
        )

    last_hb = hot_state.get("heartbeat_epoch")
    if last_hb is None:
        return RecoveryDecision(
            mode="fresh",
            reason="Hot state missing heartbeat timestamp; starting fresh.",
            age_seconds=None,
            staleness_threshold_seconds=staleness_threshold_seconds,
        )

    age_seconds = max(0.0, float(now_epoch) - float(last_hb))
    if age_seconds <= staleness_threshold_seconds:
        return RecoveryDecision(
            mode="resume",
            reason=(
                f"Checkpoint age {age_seconds:.1f}s is within staleness threshold "
                f"{staleness_threshold_seconds:.1f}s; resuming."
            ),
            age_seconds=age_seconds,
            staleness_threshold_seconds=staleness_threshold_seconds,
            resume_from_defect_id=hot_state.get("last_defect_id"),
        )

    return RecoveryDecision(
        mode="fresh",
        reason=(
            f"Checkpoint age {age_seconds:.1f}s exceeds staleness threshold "
            f"{staleness_threshold_seconds:.1f}s; starting fresh."
        ),
        age_seconds=age_seconds,
        staleness_threshold_seconds=staleness_threshold_seconds,
    )