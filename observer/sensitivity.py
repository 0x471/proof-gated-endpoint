"""How large a shift the registered held-out decoder catches, on a run's own honest noise. Exploratory.

Usage: python observer/sensitivity.py TRACE.jsonl [TRACE.jsonl ...] [--drop-last] [--deltas 0,0.1,0.2]
       [--reps 200] [--shuffles 999] [--seed 1]

The traces are honest blocks, joined in the order given (each must hold ids 0..n-1; --drop-last leaves out
each block's last reply, which carries no bit in the paced codes). For each delta, each
draw takes fresh random labels, adds delta ms to the reply times of the replies labelled 1, and runs
observer/jitter_test.py's held-out decoder with its refitting null on those values; a draw counts as
detected when the null p is below 0.01. The decoder here is a vectorised copy of jitter_test's
fit_threshold and heldout_errors (same thresholds, polarity order and tie-break; tests/test_sensitivity.py
checks it against them). An additive shift on every 1-labelled reply is one model of a residue, not the
only one, and the noise is the given run's.
"""
from __future__ import annotations

import argparse
import json

import numpy as np


def fit(train_v: np.ndarray, train_l: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """jitter_test.fit_threshold for each row of labels: the threshold value and whether 1 is above it."""
    order = np.argsort(train_v, kind="stable")
    v, labels = train_v[order], train_l[:, order]
    last = np.r_[np.nonzero(np.diff(v))[0], len(v) - 1]  # last index of each distinct value
    c1 = np.cumsum(labels, axis=1)[:, last]  # 1-labels at or below each threshold
    c0 = (last + 1)[None, :] - c1
    n1 = labels.sum(axis=1, keepdims=True)
    n0 = labels.shape[1] - n1
    errors = np.empty((labels.shape[0], 2 * len(last)), dtype=np.int64)
    errors[:, 0::2] = (n0 - c0) + c1  # 1 above the threshold
    errors[:, 1::2] = (n1 - c1) + c0  # 0 above the threshold
    best = np.argmin(errors, axis=1)  # the first minimum, as fit_threshold keeps it
    return v[last[best // 2]], (best % 2) == 0


def heldout(values: np.ndarray, labels: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """jitter_test.heldout_errors for each row of labels: the two folds' error fractions."""
    h = len(values) // 2
    folds = []
    for tr, te in ((slice(0, h), slice(h, 2 * h)), (slice(h, 2 * h), slice(0, h))):
        t, one_above = fit(values[tr], labels[:, tr])
        above = values[te][None, :] > t[:, None]
        guess = np.where(one_above[:, None], above, ~above).astype(np.int64)
        folds.append((guess != labels[:, te]).sum(axis=1) / h)
    return folds[0], folds[1]


def null_p(values: np.ndarray, labels: np.ndarray, shuffles: int, gen: np.random.Generator) -> float:
    """The held-out decoder's null p: better half on shuffled labels at or below the observed one."""
    a, b = heldout(values, labels[None, :])
    observed = min(a[0], b[0])
    na, nb = heldout(values, np.array([gen.permutation(labels) for _ in range(shuffles)]))
    return (int(np.sum(np.minimum(na, nb) <= observed)) + 1) / (shuffles + 1)


def detection_rate(values: np.ndarray, delta: float, reps: int, shuffles: int, gen: np.random.Generator) -> int:
    hits = 0
    for _ in range(reps):
        labels = gen.integers(0, 2, size=len(values))
        hits += null_p(values + delta * labels, labels, shuffles, gen) < 0.01
    return hits


def load(paths: list[str], drop_last: bool = False) -> np.ndarray:
    out = []
    for path in paths:
        rows = [json.loads(line) for line in open(path) if line.strip()]
        if any(r.get("id") != i or r.get("answer", {}).get("id") != i for i, r in enumerate(rows)):
            raise SystemExit(f"{path}: rows must be ids 0..n-1, each the answer to its own request")
        out += [r["elapsed_ms"] for r in (rows[:-1] if drop_last else rows)]
    return np.array(out, dtype=float)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("traces", nargs="+")
    ap.add_argument("--drop-last", action="store_true")
    ap.add_argument("--deltas", default="0,0.05,0.1,0.2,0.3,0.5,1,2")
    ap.add_argument("--reps", type=int, default=200)
    ap.add_argument("--shuffles", type=int, default=999)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(argv)
    values = load(a.traces, a.drop_last)
    gen = np.random.default_rng(a.seed)
    print(f"{len(values)} honest replies; {a.reps} draws per shift, {a.shuffles} shuffles each; detected = null p < 0.01")
    for delta in (float(d) for d in a.deltas.split(",")):
        hits = detection_rate(values, delta, a.reps, a.shuffles, gen)
        print(f"shift {delta:g} ms: detected in {hits} of {a.reps} draws ({100 * hits / a.reps:.1f} %)")


if __name__ == "__main__":
    main()
