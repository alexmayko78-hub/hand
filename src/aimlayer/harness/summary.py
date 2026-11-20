"""Print hit rates from trial logs.

Groups trials by controller and method. Rates use testable rows only: a row is
testable unless its outcome is env_blocked. Every printed rate includes k/n.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Fewer than this many testable rows is marked on the group header.
SMALL_SAMPLE = 20
REQUIRED_FIELDS = ("controller", "method", "outcome")


def load_rows(paths: list[str]) -> list[dict]:
    """Read trial rows from trials.jsonl files or directories that contain them."""
    files: list[Path] = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            files.extend(sorted(item for item in path.rglob("trials.jsonl") if item.is_file()))
        elif path.is_file():
            files.append(path)
        else:
            raise FileNotFoundError(raw)
    rows: list[dict] = []
    for file in files:
        rows.extend(_read_jsonl(file))
    return rows


def summarize(rows: list[dict]) -> dict:
    """Group rows by controller and method and count rates on testable rows."""
    pending: dict[tuple, dict] = {}
    mismatches: list[tuple] = []
    skipped = 0
    for row in rows:
        if not isinstance(row, dict) or any(row.get(key) is None for key in REQUIRED_FIELDS):
            skipped += 1
            continue
        key = (row["controller"], row["method"])
        group = pending.get(key)
        if group is None:
            group = _new_group(row["controller"], row["method"])
            pending[key] = group
        size = row.get("size")
        bucket = group["by_size"].get(size)
        if bucket is None:
            bucket = _counts()
            group["by_size"][size] = bucket
        if row.get("outcome") == "env_blocked":
            group["env_blocked"] += 1
        else:
            _add(group, row, "testable")
            _add(bucket, row, "n")
        if row.get("verdict_mismatch") is True:
            mismatches.append((
                row["controller"], row["method"], row.get("target_id"), row.get("seed"),
            ))
    groups = sorted(pending.values(), key=lambda group: (str(group["controller"]), str(group["method"])))
    return {"groups": groups, "mismatches": mismatches, "skipped": skipped}


def format_report(summary: dict) -> str:
    """Render a summary as text. Every rate is printed as k/n."""
    groups = sorted(summary["groups"], key=lambda group: (str(group["controller"]), str(group["method"])))
    mismatches = summary["mismatches"]
    skipped = summary["skipped"]
    if not groups and not mismatches and not skipped:
        return "no trials\n"
    parts: list[str] = []
    if groups:
        parts.append("\n\n".join(_format_group(group) for group in groups))
    if groups or mismatches:
        parts.append(_format_mismatches(mismatches))
    if skipped:
        parts.append(f"skipped {skipped} malformed rows")
    return "\n\n".join(parts) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python3 -m aimlayer.harness.summary",
        description="Print first-click, two-click and false-success rates from trials.jsonl logs.",
    )
    parser.add_argument(
        "paths", nargs="+", metavar="PATH",
        help="a trials.jsonl file, or a directory searched recursively for trials.jsonl",
    )
    args = parser.parse_args(argv)
    sys.stdout.write(format_report(summarize(load_rows(args.paths))))
    return 0


def _read_jsonl(path: Path) -> list[dict]:
    rows: list[dict] = []
    # utf-8-sig drops a leading BOM so the first line still parses.
    with path.open(encoding="utf-8-sig") as handle:
        for line in handle:
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                # Keep a placeholder so the bad line is counted, not dropped quietly.
                rows.append({})
                continue
            rows.append(value if isinstance(value, dict) else {})
    return rows


def _new_group(controller: str, method: str) -> dict:
    return {
        "controller": controller,
        "method": method,
        "testable": 0,
        "env_blocked": 0,
        "first_hit": 0,
        "two_click": 0,
        "false_success": 0,
        "by_size": {},
    }


def _counts() -> dict:
    return {"n": 0, "first_hit": 0, "two_click": 0, "false_success": 0}


def _add(bucket: dict, row: dict, n_key: str) -> None:
    bucket[n_key] += 1
    if row.get("first_hit") is True:
        bucket["first_hit"] += 1
    if row.get("hit") is True:
        bucket["two_click"] += 1
    if row.get("false_success") is True:
        bucket["false_success"] += 1


def _format_rate(k: int, n: int) -> str:
    if n == 0:
        return "0/0 (n/a)"
    return f"{k}/{n} ({100.0 * k / n:.1f}%)"


def _format_group(group: dict) -> str:
    n = group["testable"]
    header = f"{group['controller']} / {group['method']}"
    if n < SMALL_SAMPLE:
        header += " (small sample)"
    lines = [
        header,
        f"  testable: {n}",
        f"  env_blocked: {group['env_blocked']}",
        f"  first-click hit rate: {_format_rate(group['first_hit'], n)}",
        f"  two-click hit rate: {_format_rate(group['two_click'], n)}",
        f"  false-success rate: {_format_rate(group['false_success'], n)}",
    ]
    for size in sorted(group["by_size"], key=_size_sort_key):
        lines.append(_format_size(size, group["by_size"][size]))
    return "\n".join(lines)


def _format_size(size, bucket: dict) -> str:
    label = "n/a" if size is None else str(size)
    n = bucket["n"]
    return (
        f"  size {label}: n={n}"
        f" first-click {_format_rate(bucket['first_hit'], n)}"
        f" two-click {_format_rate(bucket['two_click'], n)}"
        f" false-success {_format_rate(bucket['false_success'], n)}"
    )


def _format_mismatches(mismatches: list) -> str:
    lines = ["verdict_mismatch:"]
    if not mismatches:
        lines.append("  (none)")
    else:
        for controller, method, target_id, seed in mismatches:
            lines.append(f"  {_cell(controller)} {_cell(method)} {_cell(target_id)} {_cell(seed)}")
    return "\n".join(lines)


def _cell(value) -> str:
    if value is None:
        return "n/a"
    return str(value)


def _size_sort_key(size):
    # null sizes print last, as n/a. bool is an int subclass and is not a size.
    if size is None:
        return (2, 0.0, "")
    if isinstance(size, bool):
        return (1, float(size), "")
    if isinstance(size, (int, float)):
        return (0, float(size), "")
    return (1, 0.0, str(size))


if __name__ == "__main__":
    sys.exit(main())
