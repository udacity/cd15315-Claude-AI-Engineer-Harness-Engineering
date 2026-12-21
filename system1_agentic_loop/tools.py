from __future__ import annotations

from typing import Any, Callable

from .schemas import ToolResult

ToolHandler = Callable[[dict[str, Any]], dict[str, Any]]


def _lookup_policy(args: dict[str, Any]) -> dict[str, Any]:
    policy_number = args.get("policy_number")
    if not policy_number or not isinstance(policy_number, str):
        raise ValueError("Missing or invalid 'policy_number'")
    return {
        "policy_number": policy_number,
        "status": "active",
        "auto_route_limit": 5000.0,
        "requires_review_if_prior_claims": 3,
    }


def _check_claim_history(args: dict[str, Any]) -> dict[str, Any]:
    claim_id = args.get("claim_id")
    if not claim_id or not isinstance(claim_id, str):
        raise ValueError("Missing or invalid 'claim_id'")
    prior_count = int(args.get("prior_claims_count", 0))
    return {
        "claim_id": claim_id,
        "prior_claims_count": prior_count,
        "fraud_flag": prior_count >= 3,
    }


def _submit_routing(args: dict[str, Any]) -> dict[str, Any]:
    queue = args.get("queue")
    reason = args.get("reason")
    if not queue or not isinstance(queue, str):
        raise ValueError("Missing or invalid 'queue'")
    if not reason or not isinstance(reason, str):
        raise ValueError("Missing or invalid 'reason'")
    return {"status": "routed", "queue": queue, "reason": reason}


def _escalate_claim(args: dict[str, Any]) -> dict[str, Any]:
    target = args.get("target")
    reason = args.get("reason")
    if not target or not isinstance(target, str):
        raise ValueError("Missing or invalid 'target'")
    if not reason or not isinstance(reason, str):
        raise ValueError("Missing or invalid 'reason'")
    return {"status": "escalated", "target": target, "reason": reason}


DEFAULT_TOOLS: dict[str, ToolHandler] = {
    "lookup_policy": _lookup_policy,
    "check_claim_history": _check_claim_history,
    "submit_routing": _submit_routing,
    "escalate_claim": _escalate_claim,
}


def execute_tool(
    name: str,
    arguments: dict[str, Any],
    call_id: str = "call_0",
    registry: dict[str, ToolHandler] | None = None,
) -> ToolResult:
    """Execute a registered tool and return a structured ToolResult (never swallowing errors silently)."""
    tools = registry if registry is not None else DEFAULT_TOOLS
    handler = tools.get(name)
    if handler is None:
        return ToolResult(
            call_id=call_id,
            name=name,
            error=f"Unknown tool: '{name}'",
        )
    try:
        output = handler(arguments)
        return ToolResult(call_id=call_id, name=name, output=output)
    except Exception as exc:
        return ToolResult(
            call_id=call_id,
            name=name,
            error=f"Tool '{name}' failed: {exc}",
        )