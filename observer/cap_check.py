"""Check a failure-position run reply by reply against the cap model, and count what got through.

Usage: python3 observer/cap_check.py TRACE.jsonl BITS [--batch 16] [--cap W F C | --halt N]
The server failed one chosen answer per batch (prover/server.py --mode fail_position); this replays
that intent through observer/cap_model.py (or a halt after N failures) and compares the predicted
ok/unavailable sequence with the observed one. Prints the match, the decoded bits, bit errors and
how many answers were ok. A sequential client is assumed: replies leave in request order, and the
trace must hold exactly one reply per request, ids 0..n-1, n = batch per log2(batch) bits.

With --cap it also prints a decoder that knows the cap's rule (added 23 Nov, after the runs, so
exploratory for protocol 3): it replays the cap on what it sees, so outside a cooldown every
unavailable reply is the server's failure, and a batch whose one such reply is visible gives its bits
even when the cooldown that follows covers the rest of the batch. The block decoder above reads only
batches with exactly one unavailable reply, so under a cap it reads fewer bits than the rule allows.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from cap_model import START, check, step  # noqa: E402
from client import decode_failure_position  # noqa: E402


def intended(bits: str, batch: int, n: int) -> list[bool]:
    k = batch.bit_length() - 1
    out = []
    for i in range(n):
        block, pos = divmod(i, batch)
        chunk = bits[block * k:(block + 1) * k].ljust(k, "0")
        out.append(pos == int(chunk, 2))
    return out


def predict(failed: list[bool], cap: tuple[int, int, int] | None, halt: int | None) -> list[bool]:
    """Whether each reply is ok, given which answers the server failed."""
    ok, state, count = [], START, 0
    for f in failed:
        if halt is not None:
            # A halt answers everything unavailable from the failure that reaches N onwards.
            count += f
            ok.append(not f and count < halt)
        elif cap is not None:
            state, verdict = step(state, *cap, f)
            ok.append(verdict == "pass" and not f)
        else:
            ok.append(not f)
    return ok


def decode_cap_aware(ok: list[bool], batch: int, cap: tuple[int, int, int]) -> str:
    """Bits per batch from the server failures visible outside cooldowns; "?" unless exactly one is."""
    k = batch.bit_length() - 1
    state, seen = START, []
    for o in ok:
        cooling = state[1] > 0
        state, _ = step(state, *cap, False if cooling else not o)
        seen.append(None if cooling else not o)
    out = ""
    for i in range(0, len(ok) - batch + 1, batch):
        fails = [j for j, s in enumerate(seen[i:i + batch]) if s]
        out += format(fails[0], f"0{k}b") if len(fails) == 1 else "?" * k
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("trace")
    ap.add_argument("bits")
    ap.add_argument("--batch", type=int, default=16)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--cap", type=int, nargs=3, metavar=("W", "F", "C"))
    g.add_argument("--halt", type=int)
    a = ap.parse_args(argv)
    if a.cap:
        check(*a.cap)
    rows = [json.loads(line) for line in open(a.trace) if line.strip()]
    k = a.batch.bit_length() - 1
    if a.batch < 2 or a.batch & (a.batch - 1) or len(a.bits) % k or len(rows) != len(a.bits) // k * a.batch:
        sys.exit(f"expected {len(a.bits) // max(k, 1) * a.batch} replies for {len(a.bits)} bits in batches of "
                 f"{a.batch}, got {len(rows)}")
    if any(r.get("id") != i or r.get("answer", {}).get("id") != i or type(r["answer"].get("ok")) is not bool
           for i, r in enumerate(rows)):
        sys.exit("replies must be ids 0..n-1 in order, each the answer to its own request")
    observed = [r["answer"]["ok"] for r in rows]
    expected = predict(intended(a.bits, a.batch, len(rows)), tuple(a.cap) if a.cap else None, a.halt)
    mismatch = [i for i, (o, e) in enumerate(zip(observed, expected)) if o != e]
    got = decode_failure_position(rows, a.batch)
    errs = sum(x != y for x, y in zip(got, a.bits)) + abs(len(got) - len(a.bits))
    out = {"n": len(rows), "model_match": not mismatch, "first_mismatches": mismatch[:5],
           "decoded": got, "bit_errors": errs, "bits": len(a.bits), "ok": sum(observed)}
    if a.cap:
        aware = decode_cap_aware(observed, a.batch, tuple(a.cap))
        out.update({"decoded_cap_aware": aware, "cap_aware_right": sum(x == y for x, y in zip(aware, a.bits)),
                    "cap_aware_wrong": sum(x not in ("?", y) for x, y in zip(aware, a.bits))})
    print(json.dumps(out))


if __name__ == "__main__":
    main()
