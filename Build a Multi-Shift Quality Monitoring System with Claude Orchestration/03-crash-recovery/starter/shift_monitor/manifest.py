from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field


class Step(BaseModel):
    """Durable step record appended to the shift manifest."""

    step_id: str
    name: str
    ts: datetime
    invocation_shape: Literal["thin", "rich", "resumed"]
    payload: dict[str, Any] = Field(default_factory=dict)


class ManifestState(BaseModel):
    """Loaded state of a shift manifest file."""

    complete: bool
    steps: list[Step] = Field(default_factory=list)


class Manifest:
    """Append-only durable JSONL manifest backed by binary append + fsync."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def append_step(self, step: Step) -> None:
        """Append a single JSON line and flush + fsync to disk before returning."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = (step.model_dump_json() + "\n").encode("utf-8")

        # Open in binary append mode so partial/unflushed buffers never mask durability
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
        try:
            view = memoryview(line)
            total_written = 0
            while total_written < len(line):
                written = os.write(fd, view[total_written:])
                total_written += written
            os.fsync(fd)
        finally:
            os.close(fd)

    @classmethod
    def load(cls, path: str | Path) -> ManifestState:
        """Load manifest steps; missing file returns complete=False, steps=[]."""
        target = Path(path)
        if not target.exists():
            return ManifestState(complete=False, steps=[])

        steps: list[Step] = []
        with target.open("rb") as f:
            for raw_line in f:
                stripped = raw_line.strip()
                if not stripped:
                    continue
                try:
                    data = json.loads(stripped.decode("utf-8"))
                    steps.append(Step.model_validate(data))
                except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
                    # Ignore an incomplete/torn trailing line if a crash occurred mid-write
                    continue

        is_complete = bool(steps) and steps[-1].name == "complete"
        return ManifestState(complete=is_complete, steps=steps)