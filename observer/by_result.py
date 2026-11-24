"""Release lateness and check time by result, from the endpoint's own trace. Exploratory.

Usage: python observer/by_result.py RUN_DIR [RUN_DIR ...] [--pool]

For every OUT/NAME.endpoint.jsonl in the given run folders, prints per arm and result (accept, reject,
deadline, ...): how many replies, and the median, smallest and largest release lateness (sent minus
target, ms) and check time (check_end minus check_start, s), all on the endpoint's monotonic clock. With
--pool it pools each result over every arm given instead. Only fixed release has a target; a reply
without one, or without a finished check, is left out of that column.
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path


def records(path: Path):
    for line in path.read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            if "trace" in r and "result" in r:
                yield r["result"], r["trace"]


def summary(xs: list[float], unit: str) -> str:
    if not xs:
        return "-"
    return f"{statistics.median(xs):.3f} {unit} ({min(xs):.3f} to {max(xs):.3f})"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--pool", action="store_true")
    a = ap.parse_args(argv)
    groups: dict[tuple[str, str], tuple[list[float], list[float]]] = {}
    for run in a.runs:
        for log in sorted(Path(run).glob("*.endpoint.jsonl")):
            arm = log.name.removesuffix(".endpoint.jsonl")
            for result, t in records(log):
                late, check = groups.setdefault(("all" if a.pool else f"{Path(run).name}/{arm}", result), ([], []))
                if t.get("sent") is not None and t.get("target") is not None:
                    late.append((t["sent"] - t["target"]) / 1e6)
                if t.get("check_start") is not None and t.get("check_end") is not None:
                    check.append((t["check_end"] - t["check_start"]) / 1e9)
    for (arm, result), (late, check) in sorted(groups.items()):
        print(f"{arm:40} {result:9} n {max(len(late), len(check)):4}  lateness {summary(late, 'ms'):30}  check {summary(check, 's')}")


if __name__ == "__main__":
    main()
