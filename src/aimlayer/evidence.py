"""Evidence: save screenshots and append one JSON line per aim result."""
from __future__ import annotations

import dataclasses
import json
import time
from pathlib import Path

from .types import AimResult, Shot


class NullEvidence:
    """Keeps nothing. Paths come back empty."""
    def save(self, name: str, shot: Shot) -> str:
        return ""

    def log(self, result: AimResult) -> None:
        pass


class Evidence:
    def __init__(self, root, run_id: str):
        self.dir = Path(root) / run_id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.dir / "aim-result.jsonl"   # not trials.jsonl: that name is the harness log

    def save(self, name: str, shot: Shot) -> str:
        path = self.dir / f"{name}.png"
        path.write_bytes(shot.png)
        return str(path)

    def log(self, result: AimResult) -> None:
        row = dataclasses.asdict(result)
        row["datetime"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
