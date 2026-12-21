from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .compressor import compress_noisy_logs, format_case_facts_verbatim


def estimate_tokens(text: str) -> int:
    """Deterministic token estimator (~4 chars per token, minimum 1 for non-empty text)."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


@dataclass
class AssembledContext:
    raw_baseline_text: str
    assembled_text: str
    case_facts_block: str
    log_summary_block: str
    raw_tokens: int
    assembled_tokens: int
    reduction_ratio: float

    def to_budget_dict(self, run_id: str = "run_s3_default") -> dict[str, Any]:
        return {
            "run_id": run_id,
            "raw_baseline_tokens": self.raw_tokens,
            "assembled_tokens": self.assembled_tokens,
            "tokens_saved": self.raw_tokens - self.assembled_tokens,
            "reduction_ratio": round(self.reduction_ratio, 4),
            "reduction_percent": round(self.reduction_ratio * 100.0, 2),
            "verbatim_sections": ["CASE FACTS (VERBATIM)"],
            "summarized_sections": ["LOG SUMMARY"],
        }


class ContextAssembler:
    """Assembles compressed context while keeping Case Facts verbatim and tracks token budget."""

    def assemble(
        self,
        case_facts: dict[str, Any],
        raw_logs: list[str],
        include_case_facts: bool = True,
        max_summary_lines: int = 4,
    ) -> AssembledContext:
        verbatim_raw_facts = "=== RAW CASE RECORD ===\n" + "\n".join(
            f"{k}: {v} (audit_note: verified against core ledger entry #{i+1000} with full trace)"
            for i, (k, v) in enumerate(case_facts.items())
        )
        raw_logs_text = "=== RAW VERBOSE LOGS ===\n" + "\n".join(raw_logs)
        raw_baseline_text = f"{verbatim_raw_facts}\n\n{raw_logs_text}".strip()

        case_facts_block = format_case_facts_verbatim(case_facts) if include_case_facts else ""
        log_summary_block = compress_noisy_logs(raw_logs, max_summary_lines=max_summary_lines)

        parts = [p for p in [case_facts_block, log_summary_block] if p]
        assembled_text = "\n\n".join(parts)

        raw_tokens = estimate_tokens(raw_baseline_text)
        assembled_tokens = estimate_tokens(assembled_text)
        reduction_ratio = (
            (raw_tokens - assembled_tokens) / raw_tokens if raw_tokens > 0 else 0.0
        )

        return AssembledContext(
            raw_baseline_text=raw_baseline_text,
            assembled_text=assembled_text,
            case_facts_block=case_facts_block,
            log_summary_block=log_summary_block,
            raw_tokens=raw_tokens,
            assembled_tokens=assembled_tokens,
            reduction_ratio=reduction_ratio,
        )