"""Tool schemas and dispatcher.

Seven tools, registered with Anthropic tool-use shape. The dispatcher returns
serialized JSON strings to be wrapped as `tool_result` content. Errors follow
the "Graceful Tool Failure" shape:

    {"is_error": true,
     "error_category": "transient"|"permanent",
     "is_retryable": bool,
     "message": "..."}

Errors are never raised to the loop.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from claims_intake.session import ClaimSession

CLAIM_TYPES = ["property_damage", "theft", "liability", "auto"]
SEVERITIES = ["low", "medium", "high"]

# ----------------------------------------------------------------------------
# Schemas — passed verbatim to the Anthropic Messages API as the `tools` arg.
# ----------------------------------------------------------------------------

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "lookup_policy",
        "description": (
            "Look up a policy record by policy_id from the session's policy store. "
            "Call this early in the conversation once a policy identifier is available "
            "to verify coverage, policy holder details, deductible, and status."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "policy_id": {
                    "type": "string",
                    "description": "The policy identifier to look up (for example, 'POL-1').",
                }
            },
            "required": ["policy_id"],
        },
    },
    {
        "name": "record_claim_fact",
        "description": (
            "Record one normalized claim fact into the case file. "
            "Call this whenever a concrete detail such as incident_date, location, "
            "or items_lost is established during intake."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "field": {
                    "type": "string",
                    "description": "The fact field name (for example, 'incident_date' or 'location').",
                },
                "value": {
                    "type": "string",
                    "description": "The normalized string value for the fact.",
                },
            },
            "required": ["field", "value"],
        },
    },
    {
        "name": "classify_claim",
        "description": (
            "Commit to a claim classification from CLAIM_TYPES along with a confidence "
            "score in [0, 1] and a rationale. Call this once sufficient claim facts "
            "have been gathered to determine the claim type."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "claim_type": {
                    "type": "string",
                    "enum": CLAIM_TYPES,
                    "description": "The claim category selected from CLAIM_TYPES.",
                },
                "confidence": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "Confidence score between 0 and 1 inclusive.",
                },
                "rationale": {
                    "type": "string",
                    "description": "Explanation supporting the chosen claim_type and confidence score.",
                },
            },
            "required": ["claim_type", "confidence", "rationale"],
        },
    },
    {
        "name": "assess_severity",
        "description": (
            "Commit to a claim severity bucket from SEVERITIES along with a rationale. "
            "Call this once damage, loss, or risk details are clear enough to assign "
            "low, medium, or high severity."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "severity": {
                    "type": "string",
                    "enum": SEVERITIES,
                    "description": "Severity bucket selected from SEVERITIES.",
                },
                "rationale": {
                    "type": "string",
                    "description": "Explanation supporting the assigned severity level.",
                },
            },
            "required": ["severity", "rationale"],
        },
    },
]

# ----------------------------------------------------------------------------
# Errors — Graceful Tool Failure shape
# ----------------------------------------------------------------------------


def _err(category: str, retryable: bool, message: str) -> str:
    return json.dumps({
        "is_error": True,
        "error_category": category,
        "is_retryable": retryable,
        "message": message,
    })


def _ok(payload: dict[str, Any]) -> str:
    return json.dumps(payload)


# ----------------------------------------------------------------------------
# Tool implementations
# ----------------------------------------------------------------------------


def _t_lookup_policy(session: ClaimSession, inp: dict[str, Any]) -> str:
    policy_id = inp.get("policy_id")
    if not isinstance(policy_id, str) or not policy_id.strip():
        return _err("permanent", False, "policy_id must be a non-empty string")

    policies = getattr(session, "policies", None)
    record: dict[str, Any] | None = None

    if isinstance(policies, dict):
        candidate = policies.get(policy_id)
        if isinstance(candidate, dict):
            record = candidate
    elif isinstance(policies, list):
        for item in policies:
            if isinstance(item, dict) and item.get("policy_id") == policy_id:
                record = item
                break

    if record is None:
        return _err("permanent", False, f"policy_id {policy_id!r} not found")

    return _ok(record)


def _t_record_claim_fact(session: ClaimSession, inp: dict[str, Any]) -> str:
    field = inp.get("field")
    value = inp.get("value")
    if not isinstance(field, str) or not field.strip():
        return _err("permanent", False, "field must be a non-empty string")
    if not isinstance(value, str):
        return _err("permanent", False, "value must be a string")

    session.case_facts[field] = value
    return _ok({
        "recorded": True,
        "field": field,
        "case_facts_count": len(session.case_facts),
    })


def _t_classify_claim(session: ClaimSession, inp: dict[str, Any]) -> str:
    claim_type = inp.get("claim_type")
    confidence = inp.get("confidence")
    rationale = inp.get("rationale")

    if not isinstance(claim_type, str) or claim_type not in CLAIM_TYPES:
        return _err(
            "permanent",
            False,
            f"invalid claim_type {claim_type!r}; expected one of {CLAIM_TYPES}",
        )
    if (
        isinstance(confidence, bool)
        or not isinstance(confidence, (int, float))
        or not (0.0 <= float(confidence) <= 1.0)
    ):
        return _err(
            "permanent",
            False,
            "confidence must be a number in [0, 1]",
        )
    if not isinstance(rationale, str) or not rationale.strip():
        return _err("permanent", False, "rationale must be a non-empty string")

    conf_val = float(confidence)
    session.classification = {
        "claim_type": claim_type,
        "confidence": conf_val,
        "rationale": rationale,
    }
    return _ok({
        "recorded": True,
        "claim_type": claim_type,
        "confidence": conf_val,
        "rationale": rationale,
    })


def _t_assess_severity(session: ClaimSession, inp: dict[str, Any]) -> str:
    severity = inp.get("severity")
    rationale = inp.get("rationale")

    if not isinstance(severity, str) or severity not in SEVERITIES:
        return _err(
            "permanent",
            False,
            f"invalid severity {severity!r}; expected one of {SEVERITIES}",
        )
    if not isinstance(rationale, str) or not rationale.strip():
        return _err("permanent", False, "rationale must be a non-empty string")

    session.severity = {
        "severity": severity,
        "rationale": rationale,
    }
    return _ok({
        "recorded": True,
        "severity": severity,
        "rationale": rationale,
    })


def _t_request_clarification(session: ClaimSession, inp: dict[str, Any]) -> str:
    # Exercise 3
    return _err("permanent", False, "  // TODO: _t_request_clarification not implemented yet")


def _t_route_to_adjuster(session: ClaimSession, inp: dict[str, Any]) -> str:
    # Exercise 3
    return _err("permanent", False, "  // TODO: _t_route_to_adjuster not implemented yet")


def _t_escalate_to_human(session: ClaimSession, inp: dict[str, Any]) -> str:
    # Exercise 3
    return _err("permanent", False, "  // TODO: _t_escalate_to_human not implemented yet")


# ----------------------------------------------------------------------------
# Dispatcher
# ----------------------------------------------------------------------------


_DISPATCH = {
    "lookup_policy": _t_lookup_policy,
    "record_claim_fact": _t_record_claim_fact,
    "classify_claim": _t_classify_claim,
    "assess_severity": _t_assess_severity,
    "request_clarification": _t_request_clarification,
    "route_to_adjuster": _t_route_to_adjuster,
    "escalate_to_human": _t_escalate_to_human,
}


def make_executor(session: ClaimSession) -> Executor:
    """Return a ToolExecutor callable bound to this session."""

    def execute(name: str, tool_input: dict[str, Any]) -> str:
        handler = _DISPATCH.get(name)
        if handler is None:
            return _err("permanent", False, f"unknown tool: {name}")
        try:
            return handler(session, tool_input)
        except Exception as exc:
            # Defensive: anything raised inside a handler becomes a graceful error,
            # never crashes the loop.
            return _err("transient", True, f"{type(exc).__name__}: {exc}")

    return execute


# Type alias for clarity; the loop only sees a Callable.
Executor = Any


def _append_jsonl(path: Path, record: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")