from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

OutcomeStatus = Literal["routed", "escalated"]


@dataclass
class Claim:
    claim_id: str
    policy_number: str
    amount: float
    description: str
    prior_claims_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolCall:
    call_id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class ToolResult:
    call_id: str
    name: str
    output: dict[str, Any] | None = None
    error: str | None = None

    @property
    def is_error(self) -> bool:
        return self.error is not None


@dataclass
class TurnTrace:
    turn: int
    stop_reason: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tool_results: list[dict[str, Any]] = field(default_factory=list)
    assistant_text: str = ""


@dataclass
class ClaimOutcome:
    claim_id: str
    status: OutcomeStatus
    destination: str
    reason: str
    turns_used: int
    model: str
    trace: list[TurnTrace] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)