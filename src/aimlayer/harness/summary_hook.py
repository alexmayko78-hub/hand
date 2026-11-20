"""Print the summary if Grok's summary module is present."""
from __future__ import annotations


def print_summary(trials_path) -> None:
    try:
        from . import summary
    except ImportError:
        print("summary module not available yet")
        return
    print(summary.format_report(summary.summarize(summary.load_rows([str(trials_path)]))))
