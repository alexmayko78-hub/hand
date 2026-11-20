"""File-based controller: a model (kiro, grok or muse) looks at images and answers with points.

For every question the harness writes `req-<n>.png` and `req-<n>.json`, then waits for
`resp-<n>.json` containing {"x": .., "y": ..} (pixels of that image) or {"none": true}.
The images are exactly what the method would show a controller: the 0.5 panorama, or the
full-resolution crop. Nothing about the true target position is written.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from ..core import LocatorError
from ..types import Shot, Target


class FileLocator:
    def __init__(self, controller: str, dirpath, timeout_s: float = 900.0, poll_s: float = 0.4):
        if controller not in ("kiro", "grok", "muse"):
            raise ValueError("controller must be kiro, grok or muse")
        self.controller = controller
        self.dir = Path(dirpath)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.timeout_s = timeout_s
        self.poll_s = poll_s
        self.n = 0
        stale = sorted(self.dir.glob("resp-*.json"))
        if stale:      # an old answer file would be taken as the answer to a new question
            raise ValueError(f"{self.dir} already holds answers ({stale[0].name}...); use a fresh run id")

    def _ask(self, kind: str, shot: Shot, target: Target):
        self.n += 1
        stem = f"{self.n:04d}"
        (self.dir / f"req-{stem}.png").write_bytes(shot.png)
        resp = self.dir / f"resp-{stem}.json"
        req = {"n": self.n, "kind": kind, "target": target.description,
               "image": f"req-{stem}.png", "image_size": [shot.width, shot.height],
               "answer_file": resp.name,
               "answer_format": '{"x": <pixel in this image>, "y": <pixel>} or {"none": true}'}
        tmp = self.dir / f"req-{stem}.json.tmp"
        tmp.write_text(json.dumps(req, indent=1))
        tmp.rename(self.dir / f"req-{stem}.json")      # appears atomically
        end = time.time() + self.timeout_s
        while time.time() < end:
            if resp.exists():
                try:
                    ans = json.loads(resp.read_text())
                    if ans.get("none"):
                        return None
                    return (float(ans["x"]), float(ans["y"]))
                except (json.JSONDecodeError, KeyError, TypeError, ValueError, AttributeError):
                    time.sleep(self.poll_s)      # half-written or malformed: keep waiting for a valid answer
                    continue
            time.sleep(self.poll_s)
        raise LocatorError(f"no valid answer to {kind} request {self.n} within {self.timeout_s:g}s")

    def coarse(self, full: Shot, target: Target):
        return self._ask("coarse", full, target)

    def measure(self, crop: Shot, target: Target):
        return self._ask("measure", crop, target)


class FileVerifier:
    """A model looks at the before and after images and answers hit / miss / unknown.

    Used for real apps, where there is no colour change to match and no ground-truth log.
    """
    def __init__(self, controller: str, dirpath, timeout_s: float = 900.0, poll_s: float = 0.4):
        self.dir = Path(dirpath)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.timeout_s, self.poll_s, self.n = timeout_s, poll_s, 0
        self.controller = controller

    def check(self, before: Shot, after_full: Shot, after_crop, target: Target) -> str:
        self.n += 1
        stem = f"v{self.n:04d}"
        (self.dir / f"{stem}-before.png").write_bytes(before.png)
        (self.dir / f"{stem}-after.png").write_bytes(after_full.png)
        files = [f"{stem}-before.png", f"{stem}-after.png"]
        if after_crop is not None:
            (self.dir / f"{stem}-after-crop.png").write_bytes(after_crop.png)
            files.append(f"{stem}-after-crop.png")
        resp = self.dir / f"resp-{stem}.json"
        req = {"kind": "verify", "target": target.description, "images": files,
               "answer_file": resp.name,
               "answer_format": '{"verdict": "hit" | "miss" | "unknown"}'}
        tmp = self.dir / f"req-{stem}.json.tmp"
        tmp.write_text(json.dumps(req, indent=1))
        tmp.rename(self.dir / f"req-{stem}.json")
        end = time.time() + self.timeout_s
        while time.time() < end:
            if resp.exists():
                try:
                    v = json.loads(resp.read_text()).get("verdict")
                except json.JSONDecodeError:
                    time.sleep(self.poll_s)
                    continue
                return v if v in ("hit", "miss", "unknown") else "unknown"
            time.sleep(self.poll_s)
        return "unknown"
