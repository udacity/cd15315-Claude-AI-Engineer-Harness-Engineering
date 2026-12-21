from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from system1_agentic_loop.cli import FinalizingClient, run_batch, sample_claims
from system1_agentic_loop.loop import AgenticLoop, should_terminate
from system1_agentic_loop.schemas import Claim, ToolCall
from system1_agentic_loop.tools import execute_tool


@dataclass
class _FakeResp:
    stop_reason: str
    text: str = ""
    tool_calls: list[ToolCall] | None = None

    def __post_init__(self) -> None:
        if self.tool_calls is None:
            self.tool_calls = []


class _ScriptedClient:
    def __init__(self, steps: list[_FakeResp]) -> None:
        self._steps = list(steps)
        self.calls = 0

    def step(self, claim: Claim, messages: list[dict[str, Any]], model: str) -> _FakeResp:
        idx = min(self.calls, len(self._steps) - 1)
        self.calls += 1
        return self._steps[idx]


def _make_claim(
    claim_id: str = "C-1",
    amount: float = 1000.0,
    prior_claims_count: int = 0,
) -> Claim:
    return Claim(
        claim_id=claim_id,
        policy_number="POL-100",
        amount=amount,
        description="Standard test claim",
        prior_claims_count=prior_claims_count,
    )


# --- 1. should_terminate unit tests (6 tests) ---


def test_should_terminate_false_on_tool_use():
    assert should_terminate("tool_use") is False


def test_should_terminate_true_on_end_turn():
    assert should_terminate("end_turn") is True


def test_should_terminate_raises_on_max_tokens():
    with pytest.raises(ValueError, match="Unsupported stop_reason"):
        should_terminate("max_tokens")


def test_should_terminate_raises_on_empty_string():
    with pytest.raises(ValueError):
        should_terminate("")


def test_should_terminate_case_sensitive():
    with pytest.raises(ValueError):
        should_terminate("END_TURN")


def test_should_terminate_case_sensitive_tool_use():
    with pytest.raises(ValueError):
        should_terminate("TOOL_USE")


# --- 2. Tool execution tests (7 tests) ---


def test_lookup_policy_valid():
    res = execute_tool("lookup_policy", {"policy_number": "P-50"}, call_id="1")
    assert not res.is_error
    assert res.output["policy_number"] == "P-50"


def test_lookup_policy_missing_number_returns_error():
    res = execute_tool("lookup_policy", {}, call_id="2")
    assert res.is_error
    assert "policy_number" in (res.error or "")


def test_check_claim_history_fraud_flag():
    res = execute_tool("check_claim_history", {"claim_id": "C-9", "prior_claims_count": 3})
    assert not res.is_error
    assert res.output["fraud_flag"] is True


def test_submit_routing_valid():
    res = execute_tool(
        "submit_routing",
        {"queue": "fast_track", "reason": "Under threshold"},
        call_id="3",
    )
    assert not res.is_error
    assert res.output["status"] == "routed"


def test_escalate_claim_valid():
    res = execute_tool(
        "escalate_claim",
        {"target": "fraud_unit", "reason": "High amount"},
        call_id="4",
    )
    assert not res.is_error
    assert res.output["status"] == "escalated"


def test_unknown_tool_returns_error_not_exception():
    res = execute_tool("nonexistent_tool", {}, call_id="5")
    assert res.is_error
    assert "Unknown tool" in (res.error or "")


def test_tool_handler_exception_captured_in_result():
    res = execute_tool("submit_routing", {"queue": "q1"}, call_id="6")  # missing reason
    assert res.is_error
    assert "failed" in (res.error or "")


# --- 3. Loop execution & stop_reason trace tests (10 tests) ---


def test_immediate_end_turn_escalates_safely():
    client = _ScriptedClient([_FakeResp(stop_reason="end_turn", text="Escalating immediately.")])
    loop = AgenticLoop(client=client)
    outcome = loop.run_claim(_make_claim("C-END"))
    assert outcome.status == "escalated"
    assert outcome.turns_used == 1
    assert [t.stop_reason for t in outcome.trace] == ["end_turn"]


def test_multi_tool_use_then_end_turn_routes():
    client = _ScriptedClient(
        [
            _FakeResp(
                stop_reason="tool_use",
                tool_calls=[ToolCall("1", "lookup_policy", {"policy_number": "POL-100"})],
            ),
            _FakeResp(
                stop_reason="tool_use",
                tool_calls=[
                    ToolCall(
                        "2",
                        "submit_routing",
                        {"queue": "auto_queue", "reason": "Eligible"},
                    )
                ],
            ),
            _FakeResp(stop_reason="end_turn", text="Routed."),
        ]
    )
    loop = AgenticLoop(client=client)
    outcome = loop.run_claim(_make_claim("C-ROUTE"))
    assert outcome.status == "routed"
    assert outcome.destination == "auto_queue"
    assert outcome.turns_used == 3
    assert [t.stop_reason for t in outcome.trace] == ["tool_use", "tool_use", "end_turn"]


def test_multi_tool_use_then_end_turn_escalates():
    client = _ScriptedClient(
        [
            _FakeResp(
                stop_reason="tool_use",
                tool_calls=[
                    ToolCall(
                        "1",
                        "escalate_claim",
                        {"target": "complex_claims", "reason": "Exceeds limit"},
                    )
                ],
            ),
            _FakeResp(stop_reason="end_turn", text="Escalated."),
        ]
    )
    loop = AgenticLoop(client=client)
    outcome = loop.run_claim(_make_claim("C-ESC", amount=25000.0))
    assert outcome.status == "escalated"
    assert outcome.destination == "complex_claims"
    assert outcome.turns_used == 2


def test_no_arbitrary_turn_cap_allows_six_turns():
    steps = [
        _FakeResp(
            stop_reason="tool_use",
            tool_calls=[ToolCall(f"t{i}", "lookup_policy", {"policy_number": "POL-100"})],
        )
        for i in range(1, 6)
    ]
    steps.append(
        _FakeResp(
            stop_reason="tool_use",
            tool_calls=[
                ToolCall("t6", "submit_routing", {"queue": "q_ok", "reason": "Done after 5 lookups"})
            ],
        )
    )
    steps.append(_FakeResp(stop_reason="end_turn", text="Finished"))
    outcome = AgenticLoop(client=_ScriptedClient(steps)).run_claim(_make_claim("C-SIX"))
    assert outcome.turns_used == 7
    assert outcome.status == "routed"


def test_tool_error_fed_back_and_loop_recovers():
    client = _ScriptedClient(
        [
            _FakeResp(
                stop_reason="tool_use",
                tool_calls=[ToolCall("bad1", "lookup_policy", {})],  # fails
            ),
            _FakeResp(
                stop_reason="tool_use",
                tool_calls=[ToolCall("good2", "lookup_policy", {"policy_number": "POL-100"})],
            ),
            _FakeResp(
                stop_reason="tool_use",
                tool_calls=[
                    ToolCall("r3", "submit_routing", {"queue": "q_rec", "reason": "Recovered"})
                ],
            ),
            _FakeResp(stop_reason="end_turn", text="Recovered cleanly."),
        ]
    )
    outcome = AgenticLoop(client=client).run_claim(_make_claim("C-REC"))
    assert outcome.status == "routed"
    assert outcome.trace[0].tool_results[0]["error"] is not None
    assert outcome.trace[1].tool_results[0]["error"] is None


def test_unsupported_stop_reason_raises():
    client = _ScriptedClient([_FakeResp(stop_reason="stop_sequence")])
    with pytest.raises(ValueError, match="Unsupported stop_reason"):
        AgenticLoop(client=client).run_claim(_make_claim("C-BAD-STOP"))


def test_model_override_recorded_on_outcome():
    client = _ScriptedClient([_FakeResp(stop_reason="end_turn", text="Done")])
    outcome = AgenticLoop(client=client, model="base-model").run_claim(
        _make_claim("C-MOD"), model_override="override-model"
    )
    assert outcome.model == "override-model"


def test_trace_records_turn_numbers_sequentially():
    client = _ScriptedClient(
        [
            _FakeResp(
                stop_reason="tool_use",
                tool_calls=[ToolCall("1", "lookup_policy", {"policy_number": "POL-100"})],
            ),
            _FakeResp(stop_reason="end_turn", text="Done"),
        ]
    )
    outcome = AgenticLoop(client=client).run_claim(_make_claim("C-SEQ"))
    assert [t.turn for t in outcome.trace] == [1, 2]


def test_outcome_to_dict_serializable():
    client = _ScriptedClient([_FakeResp(stop_reason="end_turn", text="Done")])
    outcome = AgenticLoop(client=client).run_claim(_make_claim("C-SER"))
    dumped = json.dumps(outcome.to_dict())
    loaded = json.loads(dumped)
    assert loaded["claim_id"] == "C-SER"
    assert loaded["status"] in {"routed", "escalated"}


def test_multiple_tool_calls_in_single_turn():
    client = _ScriptedClient(
        [
            _FakeResp(
                stop_reason="tool_use",
                tool_calls=[
                    ToolCall("1", "lookup_policy", {"policy_number": "POL-100"}),
                    ToolCall("2", "check_claim_history", {"claim_id": "C-MULTI", "prior_claims_count": 0}),
                ],
            ),
            _FakeResp(
                stop_reason="tool_use",
                tool_calls=[
                    ToolCall("3", "submit_routing", {"queue": "q_multi", "reason": "All clear"})
                ],
            ),
            _FakeResp(stop_reason="end_turn", text="All done"),
        ]
    )
    outcome = AgenticLoop(client=client).run_claim(_make_claim("C-MULTI"))
    assert len(outcome.trace[0].tool_calls) == 2
    assert len(outcome.trace[0].tool_results) == 2
    assert outcome.status == "routed"


# --- 4. CLI & artifact tests (7 tests) ---


def test_sample_claims_non_empty():
    claims = sample_claims()
    assert len(claims) >= 3


def test_finalizing_client_produces_routed_and_escalated():
    loop = AgenticLoop(client=FinalizingClient())
    statuses = {loop.run_claim(c).status for c in sample_claims()}
    assert statuses == {"routed", "escalated"}


def test_run_batch_writes_claims_run_json(tmp_path: Path):
    run_batch(sample_claims(), artifacts_dir=tmp_path)
    out_file = tmp_path / "claims_run.json"
    assert out_file.exists()
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert data["total_claims"] == 3
    for item in data["outcomes"]:
        assert item["status"] in {"routed", "escalated"}


def test_run_batch_writes_trace_sample_json(tmp_path: Path):
    run_batch(sample_claims(), artifacts_dir=tmp_path)
    trace_file = tmp_path / "trace_sample.json"
    assert trace_file.exists()
    data = json.loads(trace_file.read_text(encoding="utf-8"))
    seq = data["stop_reason_sequence"]
    assert seq[-1] == "end_turn"
    assert "tool_use" in seq


def test_run_batch_custom_model_id(tmp_path: Path):
    data = run_batch(sample_claims(), model="custom-test-model", artifacts_dir=tmp_path)
    assert data["model"] == "custom-test-model"
    assert all(o["model"] == "custom-test-model" for o in data["outcomes"])


def test_run_batch_empty_claims(tmp_path: Path):
    data = run_batch([], artifacts_dir=tmp_path)
    assert data["total_claims"] == 0
    assert data["outcomes"] == []


def test_every_outcome_has_non_empty_reason():
    loop = AgenticLoop(client=FinalizingClient())
    for claim in sample_claims():
        outcome = loop.run_claim(claim)
        assert len(outcome.reason.strip()) > 0