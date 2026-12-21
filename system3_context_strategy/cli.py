from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .assembler import ContextAssembler
from .evaluator import default_eval_questions, evaluate_questions


def sample_case_facts() -> dict[str, Any]:
    return {
        "claim_id": "CLM-9042",
        "policy_number": "POL-7710",
        "claim_amount": "$4,250.00",
        "incident_date": "2026-12-18",
        "prior_claims": "prior_claims: 1",
        "escalation_threshold": "$5,000.00",
    }


def sample_verbose_logs() -> list[str]:
    logs = []
    for i in range(1, 26):
        logs.append(
            f"[2026-12-18T09:{i:02d}:00Z] DEBUG worker-0{i % 4 + 1}: polling intake queue partition "
            f"p-{i % 3} with verbose payload diagnostic blob "
            f"{'trace_padding_' * 8} step={i}"
        )
    return logs


def run_strategy(artifacts_dir: Path | None = None) -> dict[str, Any]:
    base_dir = artifacts_dir or (Path(__file__).resolve().parent / "artifacts")
    base_dir.mkdir(parents=True, exist_ok=True)

    facts = sample_case_facts()
    logs = sample_verbose_logs()
    questions = default_eval_questions()

    assembler = ContextAssembler()
    full_ctx = assembler.assemble(case_facts=facts, raw_logs=logs, include_case_facts=True)
    control_ctx = assembler.assemble(case_facts=facts, raw_logs=logs, include_case_facts=False)

    budget_data = full_ctx.to_budget_dict(run_id="run_s3_context_strategy")
    eval_full = evaluate_questions(full_ctx.assembled_text, questions=questions, variant="full")
    eval_control = evaluate_questions(
        control_ctx.assembled_text, questions=questions, variant="no_case_facts_control"
    )

    (base_dir / "budget.json").write_text(json.dumps(budget_data, indent=2), encoding="utf-8")
    (base_dir / "eval_full.json").write_text(json.dumps(eval_full, indent=2), encoding="utf-8")
    (base_dir / "eval_no_case_facts.json").write_text(
        json.dumps(eval_control, indent=2), encoding="utf-8"
    )

    return {
        "budget": budget_data,
        "eval_full": eval_full,
        "eval_no_case_facts": eval_control,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run System 3 context strategy evaluation.")
    _ = parser.parse_args()
    out = run_strategy()
    print(
        json.dumps(
            {
                "raw_tokens": out["budget"]["raw_baseline_tokens"],
                "assembled_tokens": out["budget"]["assembled_tokens"],
                "reduction_percent": out["budget"]["reduction_percent"],
                "full_passed": f"{out['eval_full']['passed']}/{out['eval_full']['total']}",
                "control_passed": f"{out['eval_no_case_facts']['passed']}/{out['eval_no_case_facts']['total']}",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()