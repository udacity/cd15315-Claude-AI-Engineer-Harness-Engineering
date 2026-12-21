from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ForkSession:
    fork_id: str
    parent_run_id: str
    hypothesis: str
    snapshot_state: dict[str, Any]
    scratchpad: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


class ForkManager:
    """Creates isolated investigation forks with independent scratchpads and deep-copied state."""

    def __init__(self) -> None:
        self._forks: dict[str, ForkSession] = {}

    def create_fork(
        self,
        fork_id: str,
        parent_state: dict[str, Any],
        hypothesis: str,
    ) -> ForkSession:
        if fork_id in self._forks:
            raise ValueError(f"Fork '{fork_id}' already exists.")
        session = ForkSession(
            fork_id=fork_id,
            parent_run_id=str(parent_state.get("run_id", "unknown")),
            hypothesis=hypothesis,
            snapshot_state=deepcopy(parent_state),
            scratchpad={"hypothesis": hypothesis, "findings": []},
            notes=[],
        )
        self._forks[fork_id] = session
        return session

    def get_fork(self, fork_id: str) -> ForkSession:
        if fork_id not in self._forks:
            raise KeyError(f"Unknown fork_id: '{fork_id}'")
        return self._forks[fork_id]

    def record_finding(self, fork_id: str, key: str, value: Any, note: str | None = None) -> None:
        session = self.get_fork(fork_id)
        session.scratchpad[key] = deepcopy(value)
        session.scratchpad["findings"].append({key: deepcopy(value)})
        if note:
            session.notes.append(note)

    def list_forks(self) -> list[str]:
        return list(self._forks.keys())