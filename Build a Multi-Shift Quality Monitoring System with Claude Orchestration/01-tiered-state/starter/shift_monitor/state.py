from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field

HOT_STATE_BYTE_BUDGET: int = 5_120


class HotState(BaseModel):
    """Compact hot state read on every session call."""

    model_config = ConfigDict(extra="forbid")

    recent_defect_hashes: list[str] = Field(default_factory=list, max_length=20)
    current_shift_summary: str = ""
    active_alerts: list[str] = Field(default_factory=list)
    threshold_statuses: dict[str, str] = Field(default_factory=dict)

    def to_json_bytes(self) -> bytes:
        """Serialize model to compact UTF-8 JSON bytes."""
        payload = self.model_dump(mode="json")
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

    @classmethod
    def from_json_bytes(cls, data: bytes | str) -> HotState:
        """Deserialize UTF-8 JSON bytes/string back into HotState."""
        raw = data.decode("utf-8") if isinstance(data, bytes) else data
        parsed = json.loads(raw)
        return cls.model_validate(parsed)

    @classmethod
    def from_path(cls, path: str | Path) -> HotState:
        """Load and validate HotState from a JSON file on disk."""
        raw_bytes = Path(path).read_bytes()
        return cls.from_json_bytes(raw_bytes)

    def write_atomic(self, path: str | Path) -> Path:
        """Write serialized hot state durably using tempfile + fsync + os.replace."""
        payload = self.to_json_bytes()
        if len(payload) > HOT_STATE_BYTE_BUDGET:
            raise ValueError(
                f"HotState payload size ({len(payload)} bytes) exceeds "
                f"HOT_STATE_BYTE_BUDGET ({HOT_STATE_BYTE_BUDGET} bytes)."
            )

        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)

        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{target.name}.",
            suffix=".tmp",
            dir=str(target.parent),
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, target)
        except Exception:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            raise

        return target