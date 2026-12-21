from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class EvalQuestion:
    qid: str
    question: str
    expected_needle: str


def default_eval_questions() -> list[EvalQuestion]:
    return [
        EvalQuestion("Q1", "What is the claim ID?", "CLM-9042"),
        EvalQuestion("Q2", "What is the policy number?", "POL-7710"),
        EvalQuestion("Q3", "What is the exact claim amount?", "$4,250.00"),
        EvalQuestion("Q4", "What is the incident date?", "2026-12-18"),
        EvalQuestion("Q5", "How many prior claims exist?", "prior_claims: 1"),
        EvalQuestion("Q6", "What is the required escalation threshold?", "$5,000.00"),
    ]


def answer_from_context(context_text: str, question: EvalQuestion) -> tuple[bool, str]:
    """Deterministic evaluator checking whether the required case fact needle is present."""
    present = question.expected_needle in context_text
    if present:
        return True, f"Answered '{question.expected_needle}' from context."
    return False, f"Missing required fact '{question.expected_needle}' in context."


def evaluate_questions(
    context_text: str,
    questions: list[EvalQuestion] | None = None,
    variant: str = "full",
) -> dict[str, Any]:
    qs = questions if questions is not None else default_eval_questions()
    results = []
    passed_count = 0
    for q in qs:
        ok, answer = answer_from_context(context_text, q)
        if ok:
            passed_count += 1
        results.append(
            {
                "qid": q.qid,
                "question": q.question,
                "expected_needle": q.expected_needle,
                "passed": ok,
                "answer": answer,
            }
        )

    total = len(qs)
    score = (passed_count / total) if total > 0 else 0.0
    return {
        "variant": variant,
        "passed": passed_count,
        "total": total,
        "score": round(score, 4),
        "results": results,
    }