from __future__ import annotations

from typing import Any


def format_case_facts_verbatim(case_facts: dict[str, Any]) -> str:
    """Preserve exact Case Facts (IDs, policy numbers, dollar amounts, dates, rules) verbatim."""
    lines = ["=== CASE FACTS (VERBATIM) ==="]
    for key, value in case_facts.items():
        lines.append(f"{key}: {value}")
    return "\n".join(lines)


def compress_noisy_logs(raw_logs: list[str], max_summary_lines: int = 4) -> str:
    """Summarize verbose/repetitive operational logs into a compact summary."""
    if not raw_logs:
        return "=== LOG SUMMARY ===\nNo verbose logs."

    deduped: list[str] = []
    seen_prefixes: set[str] = set()
    for entry in raw_logs:
        cleaned = " ".join(entry.strip().split())
        prefix = cleaned[:45]
        if prefix not in seen_prefixes:
            seen_prefixes.add(prefix)
            deduped.append(cleaned)

    kept = deduped[:max_summary_lines]
    omitted = max(0, len(raw_logs) - len(kept))
    lines = ["=== LOG SUMMARY ==="]
    for item in kept:
        lines.append(f"- {item[:110]}")
    if omitted > 0:
        lines.append(f"- ({omitted} repetitive/verbose log entries compressed)")
    return "\n".join(lines)