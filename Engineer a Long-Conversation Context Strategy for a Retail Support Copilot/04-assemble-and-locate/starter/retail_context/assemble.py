"""Position-aware context assembly.

Layout (top → bottom):
  # Case Facts                       — top boundary, structured (≤ 600 tokens)
  # Resolved: Refund inquiry         — middle, compressible zone (≤ 500 tokens)
  # Resolved: Subscription cancellation — middle, compressible zone (≤ 500 tokens)
  # Active issue: Payment-method update — bottom boundary, byte-exact verbatim

This places key findings at both context boundaries (Case Facts at top, the
active turn-by-turn at bottom against the new user turn) and lets the resolved
narrative occupy the lower-attention middle. Sections are exclusive — no
interleaving.
"""
from __future__ import annotations

from dataclasses import dataclass

from retail_context.case_facts import CaseFacts
from retail_context.compressor import Compressed
from retail_context.tokens import count

RESOLVED_TITLES: dict[str, str] = {
    "refund": "# Resolved: Refund inquiry",
    "subscription": "# Resolved: Subscription cancellation",
}

ACTIVE_TITLES: dict[str, str] = {
    "active": "# Active issue: Payment-method update",
}

CASE_FACTS_TITLE = "# Case Facts"
RESOLVED_ORDER = ("refund", "subscription")


@dataclass
class AssembledContext:
    markdown: str
    case_facts_block: str
    resolved_blocks: dict[str, str]
    active_block: str
    active_raw_text: str  # byte-exact verbatim source for the active segment

    def section_tokens(self) -> dict[str, int]:
        sections = {"case_facts": count(self.case_facts_block)}
        for issue_id, block in self.resolved_blocks.items():
            sections[f"resolved_{issue_id}"] = count(block)
        sections["active"] = count(self.active_block)
        return sections

    def total_tokens(self) -> int:
        return count(self.markdown)


def _ensure_single_trailing_newline(text: str) -> str:
    return text.rstrip("\n") + "\n"


def build(case_facts: CaseFacts, compressed: Compressed) -> AssembledContext:
    # 1. Top boundary — the case-facts block.
    raw_facts = case_facts.to_markdown().strip()
    case_facts_body = _ensure_single_trailing_newline(raw_facts)
    case_facts_block = f"{CASE_FACTS_TITLE}\n\n{case_facts_body}"

    # 2. Middle — the resolved-section blocks, in declaration order.
    resolved_blocks: dict[str, str] = {}
    for issue_id in RESOLVED_ORDER:
        if issue_id not in compressed.summaries:
            raise KeyError(f"Missing compressed summary for issue: {issue_id!r}")
        summary_text = compressed.summaries[issue_id].text.strip()
        resolved_blocks[issue_id] = f"{RESOLVED_TITLES[issue_id]}\n\n{summary_text}\n"

    # 3. Bottom boundary — the active block (byte-exact).
    active_title = ACTIVE_TITLES.get(
        compressed.active_issue_id,
        f"# Active issue: {compressed.active_issue_id}",
    )
    active_raw_text = compressed.active_text
    active_block = f"{active_title}\n\n{active_raw_text}"

    # 4. Concatenate top + blank line + refund block + blank line + subscription
    #    block + blank line + active block into the final `markdown` string.
    markdown = (
        f"{case_facts_block}\n"
        f"{resolved_blocks['refund']}\n"
        f"{resolved_blocks['subscription']}\n"
        f"{active_block}"
    )

    # 5. Return an AssembledContext with all five fields populated.
    return AssembledContext(
        markdown=markdown,
        case_facts_block=case_facts_block,
        resolved_blocks=resolved_blocks,
        active_block=active_block,
        active_raw_text=active_raw_text,
    )