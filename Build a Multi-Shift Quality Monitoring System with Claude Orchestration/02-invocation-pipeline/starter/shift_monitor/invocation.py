from __future__ import annotations

from dataclasses import dataclass, fields, is_dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class Invocation:
    """Value object representing a shaped prompt invocation."""

    shape: str
    prompt: str


def _format_hot_state(hot_state: Any) -> str:
    """Render hot-state fields cleanly for the rich prompt."""
    if hot_state is None:
        return "- (none)"
    if isinstance(hot_state, dict):
        items = list(hot_state.items())
    elif is_dataclass(hot_state) and not isinstance(hot_state, type):
        items = [(f.name, getattr(hot_state, f.name)) for f in fields(hot_state)]
    elif hasattr(hot_state, "model_dump"):
        items = list(hot_state.model_dump().items())
    else:
        items = [
            (k, v)
            for k, v in vars(hot_state).items()
            if not k.startswith("_")
        ]
    if not items:
        return "- (none)"
    return "\n".join(f"- {key}: {value}" for key, value in items)


def _format_defects(defects: Iterable[Any], empty_label: str = "(none)") -> str:
    """Enumerate defect rows/objects into a compact bulleted list."""
    rows = list(defects)
    if not rows:
        return empty_label
    lines: list[str] = []
    for idx, row in enumerate(rows, start=1):
        if isinstance(row, dict):
            summary = ", ".join(f"{k}={v}" for k, v in row.items())
        elif is_dataclass(row) and not isinstance(row, type):
            summary = ", ".join(
                f"{f.name}={getattr(row, f.name)}" for f in fields(row)
            )
        elif hasattr(row, "model_dump"):
            summary = ", ".join(f"{k}={v}" for k, v in row.model_dump().items())
        else:
            summary = str(row)
        lines.append(f"{idx}. {summary}")
    return "\n".join(lines)


def _format_prior_steps(prior_steps: Iterable[Any] | None) -> str:
    """Format prior partial steps without colliding with rich headers."""
    if not prior_steps:
        return "- (none)"
    steps = list(prior_steps)
    return "\n".join(f"- Step {i}: {step}" for i, step in enumerate(steps, start=1))


def thin(prompt: str) -> Invocation:
    """Return an unmodified thin invocation."""
    return Invocation(shape="thin", prompt=prompt)


def rich(role: str, hot_state: Any, new_defects: Iterable[Any]) -> Invocation:
    """Return a rich shift invocation with current hot state and new defects."""
    hot_state_block = _format_hot_state(hot_state)
    defects_block = _format_defects(new_defects, empty_label="(none)")

    prompt = (
        f"Role: {role}\n\n"
        "## Current hot state\n"
        f"{hot_state_block}\n\n"
        "## New defects since last shift\n"
        f"{defects_block}\n\n"
        "Produce a shift report containing: Summary, Findings, "
        "Recommended actions, and Updated hot state (including a JSON fence "
        "with current_shift_summary, active_alerts, and threshold_statuses)."
    )
    return Invocation(shape="rich", prompt=prompt)


def resumed(
    session_id: str,
    summary: str,
    latest_message: str,
    prior_steps: Iterable[Any] | None,
    new_defects: Iterable[Any],
) -> Invocation:
    """Return a resumed invocation with distinct section headers."""
    steps_block = _format_prior_steps(prior_steps)
    defects_block = _format_defects(new_defects, empty_label="(none)")

    prompt = (
        f"Session ID: {session_id}\n\n"
        "## Prior partial findings\n"
        f"{steps_block}\n\n"
        "## Prior summary\n"
        f"{summary}\n\n"
        "## New defects since last partial step\n"
        f"{defects_block}\n\n"
        "## Latest instruction\n"
        f"{latest_message}"
    )
    return Invocation(shape="resumed", prompt=prompt)