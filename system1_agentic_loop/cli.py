from __future__ import annotations
from dataclasses import asdict, dataclass

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .loop import AgenticLoop
from .schemas import Claim, ToolCall


@dataclass
class _StubResponse:
    stop_reason: str
    text: str = ""
    tool_calls: list[ToolCall] | None = None

    def __post_init__(self) -> None:
        if self.tool_calls is None:
            self.tool_calls = []


class DeterministicClaimsClient:
    """Deterministic local client that emits structured tool_use turns followed by end_turn."""

    def step(self, claim: Claim, messages: list[dict[str, Any]], model: str) -> _StubResponse:
        tool_results_seen = [m for m in messages if m.get("role") == "tool_result"]
        completed_names = {
            r.get("content", {}).get("name")
            for r in tool_results_seen
            if not r.get("content", {}).get("error")
        }

        if "lookup_policy" not in completed_names:
            return _StubResponse(
                stop_reason="tool_use",
                text="Checking policy details.",
                tool_calls=[
                    ToolCall(
                        call_id=f"{claim.claim_id}_t1",
                        name="lookup_policy",
                        arguments={"policy_number": claim.policy_number},
                    )
                ],
            )

        if "check_claim_history" not in completed_names:
            return _StubResponse(
                stop_reason="tool_use",
                text="Checking claim history.",
                tool_calls=[
                    ToolCall(
                        call_id=f"{claim.claim_id}_t2",
                        name="check_claim_history",
                        arguments={
                            "claim_id": claim.claim_id,
                            "prior_claims_count": claim.prior_claims_count,
                        },
                    )
                ],
            )

        if claim.amount <= 5000.0 and claim.prior_claims_count < 3:
            return _StubResponse(
                stop_reason="tool_use",
                text="Routing standard claim.",
                tool_calls=[
                    ToolCall(
                        call_id=f"{claim.claim_id}_t3",
                        name="submit_routing",
                        arguments={
                            "queue": "standard_auto_claims",
                            "reason": f"Amount ${claim.amount:.2f} within limit and clean history.",
                        },
                    )
                ],
            )

        return _StubResponse(
            stop_reason="tool_use",
            text="Escalating high-value or repeat claim.",
            tool_calls=[
                ToolCall(
                    call_id=f"{claim.claim_id}_t3",
                    name="escalate_claim",
                    arguments={
                        "target": "senior_adjuster_siu",
                        "reason": (
                            f"Amount ${claim.amount:.2f} or prior_claims={claim.prior_claims_count} "
                            "requires specialist review."
                        ),
                    },
                )
            ],
        )


class FinalizingClient(DeterministicClaimsClient):
    """Wraps DeterministicClaimsClient and emits end_turn once a routing or escalation tool ran."""

    def step(self, claim: Claim, messages: list[dict[str, Any]], model: str) -> _StubResponse:
        completed_names = {
            m.get("content", {}).get("name")
            for m in messages
            if m.get("role") == "tool_result" and not m.get("content", {}).get("error")
        }
        if "submit_routing" in completed_names or "escalate_claim" in completed_names:
            return _StubResponse(
                stop_reason="end_turn",
                text=f"Completed processing for {claim.claim_id} on {model}.",
            )
        return super().step(claim, messages, model)


def sample_claims() -> list[Claim]:
    return [
        Claim(
            claim_id="CLM-101",
            policy_number="POL-8801",
            amount=1450.00,
            description="Minor rear bumper dent in parking lot.",
            prior_claims_count=0,
        ),
        Claim(
            claim_id="CLM-102",
            policy_number="POL-8802",
            amount=18500.00,
            description="Severe water damage to kitchen and living room.",
            prior_claims_count=1,
        ),
        Claim(
            claim_id="CLM-103",
            policy_number="POL-8803",
            amount=2200.00,
            description="Third windshields/glass claim within six months.",
            prior_claims_count=3,
        ),
    ]


def run_batch(
    claims: list[Claim],
    model: str = "claude-haiku-4-5",
    artifacts_dir: Path | None = None,
) -> dict[str, Any]:
    base_dir = artifacts_dir or (Path(__file__).resolve().parent / "artifacts")
    base_dir.mkdir(parents=True, exist_ok=True)

    loop = AgenticLoop(client=FinalizingClient(), model=model)
    outcomes = [loop.run_claim(c, model_override=model) for c in claims]

    claims_payload = {
        "run_id": f"run_s1_{model.replace('-', '_')}",
        "model": model,
        "total_claims": len(outcomes),
        "outcomes": [o.to_dict() for o in outcomes],
    }
    claims_path = base_dir / "claims_run.json"
    claims_path.write_text(json.dumps(claims_payload, indent=2), encoding="utf-8")

    trace_payload = {
        "run_id": claims_payload["run_id"],
        "model": model,
        "claim_id": outcomes[0].claim_id if outcomes else None,
        "stop_reason_sequence": [t.stop_reason for t in outcomes[0].trace] if outcomes else [],
        "turns": [asdict(t) for t in outcomes[0].trace] if outcomes else [],
    }
    trace_path = base_dir / "trace_sample.json"
    trace_path.write_text(json.dumps(trace_payload, indent=2), encoding="utf-8")

    return claims_payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Run System 1 claims agentic loop.")
    parser.add_argument("--model", default="claude-haiku-4-5", help="Model identifier to record.")
    args = parser.parse_args()
    result = run_batch(sample_claims(), model=args.model)
    print(json.dumps({"run_id": result["run_id"], "total_claims": result["total_claims"]}, indent=2))


if __name__ == "__main__":
    main()