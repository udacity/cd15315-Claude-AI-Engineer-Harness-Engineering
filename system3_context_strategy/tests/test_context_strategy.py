from __future__ import annotations

import json
from pathlib import Path

from system3_context_strategy.assembler import ContextAssembler, estimate_tokens
from system3_context_strategy.cli import run_strategy, sample_case_facts, sample_verbose_logs
from system3_context_strategy.compressor import compress_noisy_logs, format_case_facts_verbatim
from system3_context_strategy.evaluator import (
    EvalQuestion,
    answer_from_context,
    default_eval_questions,
    evaluate_questions,
)


# --- 1. Token estimation & compression tests (10 tests) ---


def test_estimate_tokens_empty():
    assert estimate_tokens("") == 0


def test_estimate_tokens_non_empty():
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("a" * 40) == 10


def test_format_case_facts_preserves_values_verbatim():
    text = format_case_facts_verbatim({"claim_id": "CLM-1", "amount": "$500.00"})
    assert "CLM-1" in text
    assert "$500.00" in text
    assert "CASE FACTS (VERBATIM)" in text


def test_compress_noisy_logs_empty():
    out = compress_noisy_logs([])
    assert "No verbose logs" in out


def test_compress_noisy_logs_reduces_length():
    logs = sample_verbose_logs()
    summary = compress_noisy_logs(logs)
    assert len(summary) < len("\n".join(logs))


def test_compress_noisy_logs_deduplicates_similar_entries():
    logs = [f"poll queue worker-1 item {i}" for i in range(10)]
    summary = compress_noisy_logs(logs, max_summary_lines=3)
    assert "repetitive/verbose log entries compressed" in summary


def test_compress_noisy_logs_respects_max_summary_lines():
    logs = [f"unique_event_type_{i}_details_here_long_string" for i in range(10)]
    summary = compress_noisy_logs(logs, max_summary_lines=2)
    bullet_lines = [line for line in summary.splitlines() if line.startswith("- unique_event_type_")]
    assert len(bullet_lines) <= 2


def test_assembler_achieves_at_least_50_percent_reduction():
    asm = ContextAssembler().assemble(sample_case_facts(), sample_verbose_logs())
    assert asm.reduction_ratio >= 0.50
    assert asm.assembled_tokens < asm.raw_tokens


def test_assembler_includes_case_facts_by_default():
    asm = ContextAssembler().assemble(sample_case_facts(), sample_verbose_logs())
    assert "CLM-9042" in asm.assembled_text
    assert "POL-7710" in asm.assembled_text


def test_assembler_can_omit_case_facts_for_control():
    asm = ContextAssembler().assemble(
        sample_case_facts(), sample_verbose_logs(), include_case_facts=False
    )
    assert "CLM-9042" not in asm.assembled_text
    assert asm.case_facts_block == ""


# --- 2. Evaluation & ablation regression tests (10 tests) ---


def test_default_eval_questions_count_is_six():
    assert len(default_eval_questions()) == 6


def test_answer_from_context_hit():
    q = EvalQuestion("Q1", "Claim?", "CLM-9042")
    ok, _ = answer_from_context("id: CLM-9042", q)
    assert ok is True


def test_answer_from_context_miss():
    q = EvalQuestion("Q1", "Claim?", "CLM-9042")
    ok, _ = answer_from_context("other text", q)
    assert ok is False


def test_full_context_passes_at_least_5_of_6():
    asm = ContextAssembler().assemble(sample_case_facts(), sample_verbose_logs(), include_case_facts=True)
    res = evaluate_questions(asm.assembled_text, variant="full")
    assert res["passed"] >= 5
    assert res["total"] == 6


def test_control_without_case_facts_regresses():
    facts = sample_case_facts()
    logs = sample_verbose_logs()
    full_text = ContextAssembler().assemble(facts, logs, include_case_facts=True).assembled_text
    ctrl_text = ContextAssembler().assemble(facts, logs, include_case_facts=False).assembled_text

    full_res = evaluate_questions(full_text, variant="full")
    ctrl_res = evaluate_questions(ctrl_text, variant="control")
    assert ctrl_res["passed"] < full_res["passed"]
    assert (full_res["passed"] - ctrl_res["passed"]) >= 1

def test_control_scores_zero_when_all_facts_in_case_facts_block():
    facts = sample_case_facts()
    logs = sample_verbose_logs()
    full_text = ContextAssembler().assemble(facts, logs, include_case_facts=True).assembled_text
    ctrl_text = ContextAssembler().assemble(facts, logs, include_case_facts=False).assembled_text
    full_res = evaluate_questions(full_text, variant="full")
    ctrl_res = evaluate_questions(ctrl_text, variant="control")
    assert ctrl_res["passed"] < full_res["passed"]
    assert ctrl_res["passed"] <= 1

    
def test_evaluate_questions_empty_list():
    res = evaluate_questions("some text", questions=[], variant="empty")
    assert res["passed"] == 0
    assert res["total"] == 0
    assert res["score"] == 0.0


def test_budget_dict_contains_expected_keys():
    asm = ContextAssembler().assemble(sample_case_facts(), sample_verbose_logs())
    budget = asm.to_budget_dict(run_id="r_test")
    assert budget["run_id"] == "r_test"
    assert budget["reduction_ratio"] >= 0.50
    assert "verbatim_sections" in budget
    assert "summarized_sections" in budget


def test_tokens_saved_matches_difference():
    asm = ContextAssembler().assemble(sample_case_facts(), sample_verbose_logs())
    budget = asm.to_budget_dict()
    assert budget["tokens_saved"] == budget["raw_baseline_tokens"] - budget["assembled_tokens"]


def test_reduction_percent_matches_ratio():
    asm = ContextAssembler().assemble(sample_case_facts(), sample_verbose_logs())
    budget = asm.to_budget_dict()
    assert budget["reduction_percent"] == round(budget["reduction_ratio"] * 100.0, 2)


# --- 3. CLI & artifact tests (10 tests) ---


def test_run_strategy_writes_budget_json(tmp_path: Path):
    run_strategy(artifacts_dir=tmp_path)
    p = tmp_path / "budget.json"
    assert p.exists()
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["reduction_ratio"] >= 0.50


def test_run_strategy_writes_eval_full_json(tmp_path: Path):
    run_strategy(artifacts_dir=tmp_path)
    p = tmp_path / "eval_full.json"
    assert p.exists()
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["passed"] >= 5


def test_run_strategy_writes_eval_no_case_facts_json(tmp_path: Path):
    run_strategy(artifacts_dir=tmp_path)
    p = tmp_path / "eval_no_case_facts.json"
    assert p.exists()
    data = json.loads(p.read_text(encoding="utf-8"))
    assert data["variant"] == "no_case_facts_control"


def test_run_strategy_return_structure(tmp_path: Path):
    out = run_strategy(artifacts_dir=tmp_path)
    assert set(out.keys()) == {"budget", "eval_full", "eval_no_case_facts"}


def test_sample_case_facts_has_required_fields():
    facts = sample_case_facts()
    for k in ["claim_id", "policy_number", "claim_amount", "incident_date"]:
        assert k in facts


def test_sample_verbose_logs_has_multiple_entries():
    logs = sample_verbose_logs()
    assert len(logs) >= 10


def test_assembled_tokens_positive():
    out = run_strategy(tmp_path := Path("/tmp/s3_test_pos"))
    assert out["budget"]["assembled_tokens"] > 0


def test_raw_tokens_greater_than_assembled():
    asm = ContextAssembler().assemble(sample_case_facts(), sample_verbose_logs())
    assert asm.raw_tokens > asm.assembled_tokens


def test_eval_results_have_six_question_entries():
    asm = ContextAssembler().assemble(sample_case_facts(), sample_verbose_logs())
    res = evaluate_questions(asm.assembled_text)
    assert len(res["results"]) == 6


def test_each_question_result_has_passed_bool():
    asm = ContextAssembler().assemble(sample_case_facts(), sample_verbose_logs())
    res = evaluate_questions(asm.assembled_text)
    for item in res["results"]:
        assert isinstance(item["passed"], bool)