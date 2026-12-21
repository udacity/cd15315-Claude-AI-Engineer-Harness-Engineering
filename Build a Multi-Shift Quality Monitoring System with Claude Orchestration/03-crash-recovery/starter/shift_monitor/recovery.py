from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterable, Literal

from . import invocation
from .manifest import ManifestState, Step

# 30 minutes aligns with half of a standard 1-hour shift check-in / heartbeat window:
# recent partial work within 30 minutes can be resumed safely without stale context drift,
# while older or completed/empty manifests start a fresh shift analysis.
STALE_RESUME_THRESHOLD_MINUTES = 30

ResumeDecision = Literal["resume", "fresh"]


def _normalize_dt(dt: datetime, reference: datetime) -> datetime:
    """Align naive/aware datetimes consistently for delta comparison."""
    if dt.tzinfo is None and reference.tzinfo is not None:
        return dt.replace(tzinfo=timezone.utc)
    if dt.tzinfo is not None and reference.tzinfo is None:
        return dt.replace(tzinfo=None)
    return dt


def decide(state: ManifestState, now: datetime) -> ResumeDecision:
    """Decide whether to resume an in-flight manifest or start a fresh run."""
    if not state.steps:
        return "fresh"
    if state.complete:
        return "fresh"

    last_ts = _normalize_dt(state.steps[-1].ts, now)
    age = now - last_ts
    if age <= timedelta(minutes=STALE_RESUME_THRESHOLD_MINUTES):
        return "resume"
    return "fresh"


def _step_one_line_summary(step: Step) -> str:
    """Produce a concise one-line summary for a prior manifest step."""
    payload = step.payload or {}
    for key in ("summary", "finding", "conclusion", "message", "detail"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return " ".join(val.strip().splitlines())
    if payload:
        compact = ", ".join(f"{k}={v}" for k, v in payload.items())
        return " ".join(compact.splitlines())
    return f"step_id={step.step_id}"


def _extract_defect_ts(defect: Any) -> Any:
    """Extract timestamp field from a defect mapping or object."""
    if isinstance(defect, dict):
        for key in ("ts", "timestamp", "created_at", "detected_at"):
            if key in defect and defect[key] is not None:
                return defect[key]
        return None
    for attr in ("ts", "timestamp", "created_at", "detected_at"):
        val = getattr(defect, attr, None)
        if val is not None:
            return val
    return None


def _parse_ts(value: Any, reference: datetime) -> datetime | None:
    """Parse ISO string or datetime into a comparable datetime."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return _normalize_dt(value, reference)
    if isinstance(value, str):
        normalized = value.replace("Z", "+00:00") if value.endswith("Z") else value
        try:
            parsed = datetime.fromisoformat(normalized)
            return _normalize_dt(parsed, reference)
        except ValueError:
            return None
    return None


def build_resumed_invocation(
    *,
    session_id: str,
    state: ManifestState,
    defects: Iterable[Any],
    latest_message: str = "Continue shift analysis from last durable step.",
    summary: str | None = None,
) -> invocation.Invocation:
    """Build a resumed invocation from manifest steps and defects newer than last step."""
    last_step = state.steps[-1]
    last_step_dt = _normalize_dt(last_step.ts, datetime.now(timezone.utc))

    prior_steps_formatted = [
        f"{s.name}: {_step_one_line_summary(s)}" for s in state.steps
    ]

    new_since_last: list[Any] = []
    for row in defects:
        row_dt = _parse_ts(_extract_defect_ts(row), last_step_dt)
        if row_dt is not None and row_dt > last_step_dt:
            new_since_last.append(row)

    prior_summary = summary or (
        f"Resuming session '{session_id}' after {len(state.steps)} durable step(s) "
        f"(last step '{last_step.name}' at {last_step.ts.isoformat()})."
    )

    return invocation.resumed(
        session_id=session_id,
        summary=prior_summary,
        latest_message=latest_message,
        prior_steps=prior_steps_formatted,
        new_defects=new_since_last,
    )


def replay(
    state: ManifestState,
    run_shift_fn: Callable[[invocation.Invocation], Any],
    *,
    session_id: str = "resumed-session",
    defects: Iterable[Any] = (),
    latest_message: str = "Continue analysis.",
    summary: str | None = None,
) -> Any:
    """Invoke run_shift_fn with an invocation.resumed(...) prompt built from state."""
    inv = build_resumed_invocation(
        session_id=session_id,
        state=state,
        defects=defects,
        latest_message=latest_message,
        summary=summary,
    )
    return run_shift_fn(inv)