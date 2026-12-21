from __future__ import annotations

import importlib
import shutil
from pathlib import Path
from typing import Any, Iterable


def _resolve_scratchpad_cls() -> Any:
    """Resolve the Scratchpad class from shift_monitor.scratchpad (or fallback)."""
    for mod_name in ("scratchpad", "state", "models"):
        try:
            mod = importlib.import_module(f".{mod_name}", package=__package__)
        except ModuleNotFoundError:
            continue
        if hasattr(mod, "Scratchpad"):
            return getattr(mod, "Scratchpad")
    raise ImportError("Could not locate Scratchpad class in shift_monitor.")


Scratchpad = _resolve_scratchpad_cls()


def fork_for_hypothesis(
    base_hot_state_path: str | Path,
    hypothesis_id: str,
    forks_root: str | Path,
) -> Path:
    """Create a namespaced fork directory and copy base hot state without mutating it."""
    src_path = Path(base_hot_state_path)
    fork_dir = Path(forks_root) / hypothesis_id
    fork_dir.mkdir(parents=True, exist_ok=True)

    dst_hot_state = fork_dir / "hot_state.json"
    shutil.copyfile(src_path, dst_hot_state)
    return fork_dir


def _iter_entries_from_source(source: Any) -> list[Any]:
    """Read entries from a Scratchpad instance or path to a scratchpad file."""
    if isinstance(source, Scratchpad):
        return list(source.read())
    sp = Scratchpad(Path(source))
    return list(sp.read())


def merge_findings(
    scratchpad_paths: Iterable[str | Path],
    main_scratchpad: Any,
) -> int:
    """Append entries from fork scratchpads into main_scratchpad via Scratchpad.append."""
    target = (
        main_scratchpad
        if isinstance(main_scratchpad, Scratchpad)
        else Scratchpad(Path(main_scratchpad))
    )

    appended_count = 0
    for sp_source in scratchpad_paths:
        for entry in _iter_entries_from_source(sp_source):
            target.append(entry)
            appended_count += 1

    return appended_count
    