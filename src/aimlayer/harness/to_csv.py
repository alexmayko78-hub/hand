"""Generate testset/results.csv rows from trials.jsonl logs. Append-only, never hand-typed."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

HEADER = ["datetime", "method", "target_id", "attempts", "hit", "first_hit",
          "false_success", "verified_by_screenshot", "notes"]


def _b(v) -> str:
    return "1" if v else "0"


def notes_for(row: dict) -> str:
    """controller is always the first item."""
    parts = [f"controller={row['controller']}"]
    if row.get("outcome") == "env_blocked":
        parts.append(f"env_blocked: {row.get('notes', '') or 'no reason given'}")
    parts.append(f"run={row.get('run_id', '')}")
    parts.append(f"seed={row.get('seed')}")
    parts.append(f"size={row.get('size')}")
    parts.append(f"outcome={row.get('outcome')}")
    parts.append(f"claimed={_b(row.get('claimed_success'))}")
    parts.append(f"verdict_mismatch={_b(row.get('verdict_mismatch'))}")
    parts.append(f"evidence={row.get('evidence', '')}")
    if row.get("notes") and row.get("outcome") != "env_blocked":
        parts.append(f"note: {row['notes']}")
    return "; ".join(parts).replace("\n", " ")


def row_to_csv(row: dict) -> list:
    blocked = row.get("outcome") == "env_blocked"
    return [
        row.get("datetime", ""), row["method"], row["target_id"],
        0 if blocked else int(row.get("attempts", 0)),
        0 if blocked else _b(row.get("hit")),
        0 if blocked else _b(row.get("first_hit")),
        0 if blocked else _b(row.get("false_success")),
        0 if blocked else _b(row.get("verified_by_screenshot")),
        notes_for(row),
    ]


def _key(method: str, target_id: str, notes: str) -> tuple:
    items = {p.split("=", 1)[0].strip(): p.split("=", 1)[1].strip()
             for p in notes.split("; ") if "=" in p}
    return (method, target_id, items.get("run"), items.get("seed"), items.get("controller"))


def existing_keys(csv_path: Path) -> set:
    if not csv_path.is_file():
        return set()
    with csv_path.open(newline="", encoding="utf-8") as f:
        return {_key(r["method"], r["target_id"], r.get("notes", "")) for r in csv.DictReader(f)}


def append_rows(rows: list, csv_path) -> int:
    """Append rows not already present. Creates the file with the header if missing. Returns rows added."""
    csv_path = Path(csv_path)
    seen = existing_keys(csv_path)
    new = []
    for r in rows:
        out = row_to_csv(r)
        k = _key(out[1], out[2], out[8])
        if k in seen:
            continue
        seen.add(k)
        new.append(out)
    need_header = not csv_path.is_file() or csv_path.stat().st_size == 0
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if need_header:
            w.writerow(HEADER)
        w.writerows(new)
    return len(new)


def load_trials(path) -> list:
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Append trial logs to results.csv")
    ap.add_argument("trials", nargs="+", help="trials.jsonl files")
    ap.add_argument("--csv", default="testset/results.csv")
    a = ap.parse_args(argv)
    total = 0
    for t in a.trials:
        total += append_rows(load_trials(t), a.csv)
    print(f"appended {total} rows to {a.csv}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
