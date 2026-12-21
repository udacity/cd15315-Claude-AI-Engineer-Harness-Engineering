from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    from shift_monitor.warm import WarmStore


class ColdStore:
    """Human-readable monthly Markdown rollups for archived defect data."""

    def __init__(
        self,
        cold_dir: str | Path | None = None,
        store: WarmStore | None = None,
        defects: list[dict[str, Any]] | None = None,
    ) -> None:
        if cold_dir is None:
            raise ValueError("cold_dir is required")
        self.cold_dir = Path(cold_dir)
        self.store = store
        self.defects: list[dict[str, Any]] = list(defects) if defects is not None else []

    def write_monthly_summary(
        self,
        year: int,
        month: int,
        defects: list[dict[str, Any]] | None = None,
    ) -> Path:
        """Write <cold_dir>/<YYYY-MM>.md for the given year and month."""
        prefix = f"{year:04d}-{month:02d}"
        if defects is not None:
            source = defects
        elif self.store is not None:
            source = self.store.all_defects()
        else:
            source = self.defects

        monthly = [
            row for row in source
            if str(row.get("ts", "")).startswith(prefix)
        ]

        total = len(monthly)
        counts = Counter(
            str(row.get("component", "unknown"))
            for row in monthly
            if row.get("component") is not None
        )
        # Sort by count descending, then component name ascending for determinism
        top_three = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:3]

        lines = [
            f"# {prefix}",
            "",
            f"Total defects: {total}",
            "",
            "## Top components",
        ]

        if top_three:
            for component, count in top_three:
                noun = "defect" if count == 1 else "defects"
                lines.append(f"- {component}: {count} {noun}")
        else:
            lines.append("- None")

        lines.append("")
        self.cold_dir.mkdir(parents=True, exist_ok=True)
        out_path = self.cold_dir / f"{prefix}.md"
        out_path.write_text("\n".join(lines), encoding="utf-8")
        return out_path