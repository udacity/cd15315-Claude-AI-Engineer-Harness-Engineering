from __future__ import annotations

import importlib
import json
import re
from dataclasses import dataclass, is_dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from . import invocation


def _resolve_attr(names: tuple[str, ...], submodules: tuple[str, ...]) -> Any:
    """Find a class/symbol across shift_monitor submodules."""
    for mod_name in submodules:
        try:
            mod = importlib.import_module(f".{mod_name}", package=__package__)
        except ModuleNotFoundError:
            continue
        for attr_name in names:
            if hasattr(mod, attr_name):
                return getattr(mod, attr_name)
    raise ImportError(f"Could not find any of {names} in submodules {submodules}")


HotState = _resolve_attr(("HotState",), ("state", "models", "types", "hot"))
Message = _resolve_attr(("Message",), ("models", "types", "client", "messages", "state"))
ScratchpadEntry = _resolve_attr(("ScratchpadEntry",), ("scratchpad", "models", "types", "state"))
Scratchpad = _resolve_attr(("Scratchpad",), ("scratchpad", "state", "models"))

@dataclass
class ShiftResult:
    shift_id: str
    summary: str
    response_text: str
    parsed: dict[str, Any]
    hot_state: Any
    new_defect_count: int

def gather_new_defects(warm: Any, since_ts: Any, limit: int = 50) -> list[Any]:
    return warm.defects_since(since_ts, limit=limit)


def build_rich_prompt(role: str, hot_state: Any, new_defects: Iterable[Any]) -> str:
    """Build and return the rendered rich prompt string."""
    return invocation.rich(role=role, hot_state=hot_state, new_defects=new_defects).prompt


def _extract_json_payload(text: str) -> dict[str, Any]:
    """Parse JSON from a ```json ... ``` fence if present, else return {}."""
    fence_match = re.search(r"```json\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    raw_json = fence_match.group(1) if fence_match else None
    if raw_json is None:
        brace_match = re.search(r"(\{.*\})", text, flags=re.DOTALL)
        raw_json = brace_match.group(1) if brace_match else None
    if not raw_json:
        return {}
    try:
        parsed = json.loads(raw_json)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        return {}


def _update_hot_state(prior_state: Any, parsed: dict[str, Any], response_text: str) -> Any:
    """Update hot state fields from parsed JSON or fallback response summary."""
    updates: dict[str, Any] = {}

    if "current_shift_summary" in parsed and parsed["current_shift_summary"]:
        updates["current_shift_summary"] = parsed["current_shift_summary"]
    elif "summary" in parsed and parsed["summary"]:
        updates["current_shift_summary"] = parsed["summary"]
    else:
        first_line = next((line.strip() for line in response_text.splitlines() if line.strip()), "")
        if first_line and first_line != getattr(prior_state, "current_shift_summary", None):
            updates["current_shift_summary"] = first_line

    if "active_alerts" in parsed and hasattr(prior_state, "active_alerts"):
        updates["active_alerts"] = parsed["active_alerts"]

    if "threshold_statuses" in parsed and hasattr(prior_state, "threshold_statuses"):
        updates["threshold_statuses"] = parsed["threshold_statuses"]

    valid_updates = {k: v for k, v in updates.items() if hasattr(prior_state, k)}
    if not valid_updates:
        return prior_state

    if hasattr(prior_state, "model_copy"):
        return prior_state.model_copy(update=valid_updates)
    if hasattr(prior_state, "_replace"):
        return prior_state._replace(**valid_updates)
    if is_dataclass(prior_state) and not isinstance(prior_state, type):
        return replace(prior_state, **valid_updates)

    for k, v in valid_updates.items():
        setattr(prior_state, k, v)
    return prior_state


def _build_scratchpad_entry(
    shift_id: str,
    summary_text: str,
    new_defects: list[Any],
    parsed: dict[str, Any],
) -> Any:
    """Build a ScratchpadEntry compatible with ScratchpadEntry's Pydantic fields."""
    model_fields = (
        getattr(ScratchpadEntry, "model_fields", None)
        or getattr(ScratchpadEntry, "__fields__", {})
        or {}
    )
    now_iso = datetime.now(timezone.utc).isoformat()
    evidence_items = [
        f"defect_count={len(new_defects)}",
        f"active_alerts={len(parsed.get('active_alerts', []))}",
    ]

    kwargs: dict[str, Any] = {}
    if "hypothesis_id" in model_fields:
        kwargs["hypothesis_id"] = f"shift-{shift_id}"
    if "evidence" in model_fields:
        field_info = model_fields["evidence"]
        ann = getattr(field_info, "annotation", None)
        if ann is str:
            kwargs["evidence"] = "; ".join(evidence_items)
        else:
            kwargs["evidence"] = evidence_items
    if "conclusion" in model_fields:
        kwargs["conclusion"] = summary_text
    if "ts" in model_fields:
        field_info = model_fields["ts"]
        ann = getattr(field_info, "annotation", None)
        if ann is datetime:
            kwargs["ts"] = datetime.now(timezone.utc)
        else:
            kwargs["ts"] = now_iso

    if "shift_id" in model_fields:
        kwargs["shift_id"] = shift_id
    if "summary" in model_fields:
        kwargs["summary"] = summary_text
    if "defect_count" in model_fields:
        kwargs["defect_count"] = len(new_defects)
    if "status" in model_fields:
        kwargs["status"] = "recorded"

    return ScratchpadEntry(**kwargs)


def run_shift(
    *,
    shift_id: str,
    client: Any,
    warm: Any,
    hot_state_path: str | Path,
    scratchpad_path: str | Path,
    since_ts: Any,
    role: str = "quality engineer",
    limit: int = 50,
) -> ShiftResult:
    """Execute a single-call shift evaluation and persist updated state."""
    hot_path = Path(hot_state_path)
    sp_path = Path(scratchpad_path)

    prior_state = HotState.from_path(hot_path)
    new_defects = gather_new_defects(warm, since_ts, limit=limit)
    prompt = build_rich_prompt(role=role, hot_state=prior_state, new_defects=new_defects)

    # Strictly one model call per shift
    response = client.complete([Message(role="user", content=prompt)])
    response_text = response.content if hasattr(response, "content") else str(response)

    parsed = _extract_json_payload(response_text)
    updated_state = _update_hot_state(prior_state, parsed, response_text)
    updated_state.write_atomic(hot_path)

    summary_text = (
        parsed.get("current_shift_summary")
        or parsed.get("summary")
        or getattr(updated_state, "current_shift_summary", None)
        or f"Shift {shift_id} completed."
    )

    scratchpad = Scratchpad(sp_path)
    entry = _build_scratchpad_entry(
        shift_id=shift_id,
        summary_text=summary_text,
        new_defects=new_defects,
        parsed=parsed,
    )
    scratchpad.append(entry)

    return ShiftResult(
        shift_id=shift_id,
        summary=summary_text,
        response_text=response_text,
        parsed=parsed,
        hot_state=updated_state,
        new_defect_count=len(new_defects),
    )