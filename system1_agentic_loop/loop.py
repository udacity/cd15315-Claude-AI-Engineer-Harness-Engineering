from __future__ import annotations

from dataclasses import asdict
from typing import Any, Protocol

from .schemas import Claim, ClaimOutcome, ToolCall, TurnTrace
from .tools import DEFAULT_TOOLS, ToolHandler, execute_tool


class ModelResponse(Protocol):
    stop_reason: str
    text: str
    tool_calls: list[ToolCall]


class ModelClient(Protocol):
    def step(
        self,
        claim: Claim,
        messages: list[dict[str, Any]],
        model: str,
    ) -> ModelResponse: ...


def should_terminate(stop_reason: str) -> bool:
    """Decide whether the agentic loop should terminate based on model stop_reason.

    - 'tool_use': continue loop so tools can execute and results return to the model.
    - 'end_turn': terminate loop and finalize claim outcome.
    - Any other stop_reason: raise ValueError explicitly rather than guessing or silently truncating.
    """
    if stop_reason == "tool_use":
        return False
    if stop_reason == "end_turn":
        return True
    raise ValueError(f"Unsupported stop_reason: '{stop_reason}'")


class AgenticLoop:
    """Stop-reason-driven loop for processing claims into a routing decision or escalation."""

    def __init__(
        self,
        client: ModelClient,
        model: str = "claude-haiku-4-5",
        tools: dict[str, ToolHandler] | None = None,
    ) -> None:
        self.client = client
        self.model = model
        self.tools = tools if tools is not None else DEFAULT_TOOLS

    def run_claim(self, claim: Claim, model_override: str | None = None) -> ClaimOutcome:
        active_model = model_override or self.model
        messages: list[dict[str, Any]] = [
            {
                "role": "user",
                "content": (
                    f"Process claim {claim.claim_id} on policy {claim.policy_number} "
                    f"for amount ${claim.amount:.2f} (prior_claims={claim.prior_claims_count}): "
                    f"{claim.description}"
                ),
            }
        ]
        traces: list[TurnTrace] = []
        decision_payload: dict[str, str] | None = None
        turn = 0

        while True:
            turn += 1
            response = self.client.step(claim=claim, messages=messages, model=active_model)

            recorded_calls: list[dict[str, Any]] = []
            recorded_results: list[dict[str, Any]] = []

            if response.stop_reason == "tool_use":
                for call in response.tool_calls:
                    recorded_calls.append(asdict(call))
                    result = execute_tool(
                        name=call.name,
                        arguments=call.arguments,
                        call_id=call.call_id,
                        registry=self.tools,
                    )
                    recorded_results.append(asdict(result))

                    if not result.is_error and result.output:
                        if call.name == "submit_routing":
                            decision_payload = {
                                "status": "routed",
                                "destination": str(result.output["queue"]),
                                "reason": str(result.output["reason"]),
                            }
                        elif call.name == "escalate_claim":
                            decision_payload = {
                                "status": "escalated",
                                "destination": str(result.output["target"]),
                                "reason": str(result.output["reason"]),
                            }

                    messages.append(
                        {
                            "role": "tool_result",
                            "tool_call_id": call.call_id,
                            "content": asdict(result),
                        }
                    )

            traces.append(
                TurnTrace(
                    turn=turn,
                    stop_reason=response.stop_reason,
                    tool_calls=recorded_calls,
                    tool_results=recorded_results,
                    assistant_text=response.text,
                )
            )

            if should_terminate(response.stop_reason):
                break

        if decision_payload is None:
            # Every claim must end in a routing decision or an escalation.
            decision_payload = {
                "status": "escalated",
                "destination": "manual_triage_queue",
                "reason": response.text.strip()
                or "Model ended turn without explicit routing or escalation tool call.",
            }

        return ClaimOutcome(
            claim_id=claim.claim_id,
            status=decision_payload["status"],  # type: ignore[arg-type]
            destination=decision_payload["destination"],
            reason=decision_payload["reason"],
            turns_used=turn,
            model=active_model,
            trace=traces,
        )