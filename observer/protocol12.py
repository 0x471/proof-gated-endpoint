"""Protocol 12's registered analysis (docs/EXPERIMENT_PROTOCOL_7.md, with its pre-data amendments of 23 Nov):
the load leak with and without
--release-cpu, one boot, six blocks.

Usage: python observer/protocol12.py runs/p12_<time> --gate runs/fp_gate_<time> [--heldout 10000]
       [--perms 20000] [--boot 10000]

Arms: p12_SU1 p12_SP1 p12_HP p12_HU p12_SP2 p12_SU2 (S straddle code, H honest with sham labels, U unpinned,
P pinned with RELEASE_CPU=0). Each block is 257 requests carrying 256 bits; request i carries bit i and the
last request carries none.

1. U: observer/jitter_test.py's held-out decoder on SU1+SU2 (512 bits), control HU (256 bits).
2. P: the same on SP1+SP2, control HP. Decision rule for both: leak shown if the code's null p < 0.01 and the
   control's > 0.05; not detected if the code's > 0.05; otherwise inconclusive.
3. The defence's effect: release lateness on the endpoint's clock, median for 1 bits minus 0 bits, in U and
   in P, and U minus P with a 99 % bootstrap interval, resampled within each block and bit. Amended reading:
   reduced only if d(U)'s interval excludes zero and the interval of |d(U)| - |d(P)| lies above zero;
   increased if that interval lies below zero; d(P)'s sign is reported separately.
4. Secondaries, which explain and never decide: the client mean difference (printed by jitter_test.py);
   the admission path with labels shifted by two (the held-out decoder on rows 2..256 of each block; the
   client's time minus the endpoint's admission-to-send time, expected lower for 1; the admission gap on the
   Pi's clock, expected lower for 1 at shift 2 and higher at shift 3); lateness against the age of the check
   running at the release; outliers per block (client more than 1 ms above its block median, endpoint
   lateness above 1 ms).
   Added secondaries: the decoder on block-median-centred times, and the mean of per-block median differences.
Refuses to give verdicts unless all six manifests are ok, from one boot, one commit and one binary, in the
registered order and settings, with the pinned binaries, at least 15 minutes after boot, bits re-derived from
the registered seeds, the laptop idle (its 1-minute load average, logged every 10 s during every arm, never
above 8 and above 5 in at most 5 % of an arm's samples), the gate on the same boot, and CPU
samples that show the pinning: in P arms no cp_verify on CPU 0 and an endpoint thread on CPU 0 alone; in U arms
CPUs 0-3 everywhere.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import random
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jitter_test  # noqa: E402
from join_blocks import join  # noqa: E402
from trace_lateness import lateness, median_diff, permutation_p  # noqa: E402

ARMS = ["p12_SU1", "p12_SP1", "p12_HP", "p12_HU", "p12_SP2", "p12_SU2"]
PINNED = {"p12_SP1", "p12_HP", "p12_SP2"}
PERIOD_MS = 7000.0
REGISTERED = {"release": "fixed", "n": 257, "batch": 1, "deadline": 10.0, "spin_ms": 5.0, "max_pending": 8,
              "confine": "seccomp-only", "period_ms": "7000"}
SEEDS = {"p12_SU1": (121, 0), "p12_SP1": (122, 0), "p12_HP": (122, 0), "p12_HU": (121, 0),
         "p12_SP2": (122, 256), "p12_SU2": (121, 256)}
ENDPOINT_SHA = "fd63c803"
CP_VERIFY_SHA = "25c4a614"
# The laptop's 1-minute load average during an arm: 2.4-3.3 on 23 Nov with only this session running; a
# build or a prover job takes it far above 8.
MAX_LOAD, BUSY_LOAD, BUSY_SHARE, MIN_LOAD_SAMPLES = 8.0, 5.0, 0.05, 150
MIN_CPU_LINES, MIN_CP_VERIFY_LINES = 20, 5  # samples a minute apart; an arm is about 30 minutes


def load(out: Path, arm: str) -> dict:
    rows = [json.loads(l) for l in (out / f"{arm}.trace.jsonl").read_text().splitlines() if l.strip()]
    records = [json.loads(l) for l in (out / f"{arm}.endpoint.jsonl").read_text().splitlines() if l.strip()]
    bits = (out / f"{arm}.bits").read_text().strip()
    manifest = json.loads((out / f"{arm}.manifest.json").read_text())
    traces = {r["trace"]["cid"]: r["trace"] for r in records if "trace" in r and "cid" in r["trace"]}
    if len(rows) != len(bits) + 1 or any(r.get("id") != i for i, r in enumerate(rows)):
        raise ValueError(f"{arm}: expected rows 0..{len(bits)} for {len(bits)} bits")
    if sorted(traces) != list(range(len(rows))):
        raise ValueError(f"{arm}: endpoint traces don't cover requests 0..{len(rows) - 1}")
    side = {k: (out / f"{arm}.{ext}").read_text() if (out / f"{arm}.{ext}").exists() else None
            for k, ext in (("cpu", "cpu.log"), ("laptop", "laptop.txt"), ("server", "server.log"),
                           ("laptop_load", "laptop_load.log"))}
    return {"rows": rows, "records": records, "bits": bits, "manifest": manifest, "traces": traces, **side}


def registered_bits(seed: int, n: int, skip: int) -> str:
    r = random.Random(seed)
    return "".join(r.choice("01") for _ in range(skip + n))[skip:]


def cpu_set(text: str) -> set[int]:
    out = set()
    for part in text.split(","):
        lo, _, hi = part.partition("-")
        out |= set(range(int(lo), int(hi or lo) + 1))
    return out


def cpu_problems(name: str, log: str | None) -> list[str]:
    """Check the once-a-minute CPU samples of one arm against its condition."""
    if not log:
        return [f"{name}: no CPU samples"]
    # "uptime kind id name cpus"; a process that exits between listing and reading leaves the cpus empty.
    lines = [l.split() for l in log.splitlines() if l.strip()]
    lines = [l for l in lines if len(l) == 5 and re.fullmatch(r"[0-9]+(-[0-9]+)?(,[0-9]+(-[0-9]+)?)*", l[4])]
    times = {l[0] for l in lines}
    if len(times) < MIN_CPU_LINES:
        return [f"{name}: only {len(times)} CPU samples"]
    cp = [cpu_set(l[4]) for l in lines if l[1] == "cp_verify"]
    ep = [cpu_set(l[4]) for l in lines if l[1] == "endpoint"]
    if name in PINNED:
        problems = []
        if len(cp) < MIN_CP_VERIFY_LINES:
            problems.append(f"{name}: only {len(cp)} cp_verify samples")
        if any(0 in s for s in cp):
            problems.append(f"{name}: a cp_verify sample may run on CPU 0")
        if not any(s == {0} for s in ep):
            problems.append(f"{name}: no endpoint thread confined to CPU 0")
        return problems
    if any(s != {0, 1, 2, 3} for s in cp + ep):
        return [f"{name}: an unpinned arm has a CPU list other than 0-3"]
    return []


def load_samples(text: str | None) -> list[float]:
    """The 1-minute load averages logged during an arm ("unix_time load1 load5 load15" per line)."""
    out = []
    for line in (text or "").splitlines():
        f = line.split()
        if len(f) == 4:
            try:
                out.append(float(f[1]))
            except ValueError:
                pass
    return out


def laptop_loads(text: str | None) -> list[float]:
    """The 1-minute load averages in the before and after lines of a laptop snapshot."""
    loads = []
    for line in (text or "").splitlines():
        if line.startswith(("before ", "after ")) and "load average" in line:
            loads.append(float(line.split("load average")[1].split(":")[1].replace(",", " ").split()[0]))
    return loads


def validity(arms: dict[str, dict]) -> list[str]:
    problems = []
    first = arms[ARMS[0]]["manifest"]
    for name, a in arms.items():
        m = a["manifest"]
        if m.get("status") != "ok":
            problems.append(f"{name}: status {m.get('status')}")
        if m.get("release_cpu") != ("0" if name in PINNED else ""):
            problems.append(f"{name}: release_cpu {m.get('release_cpu')!r}")
        if not m.get("cpu_sample"):
            problems.append(f"{name}: CPU sampling was off")
        for key in ("commit", "endpoint_sha256"):
            if m.get(key) != first.get(key):
                problems.append(f"{name}: {key} differs from {ARMS[0]}")
        before = [l.split()[1] for l in m.get("pi_before", []) if l.startswith("boot_id ") and len(l.split()) == 2]
        after = [l.split()[1] for l in m.get("pi_after", []) if l.startswith("boot_id ") and len(l.split()) == 2]
        if len(before) != 1 or before != after:
            problems.append(f"{name}: boot id missing before or after the arm, or changed during it")
        a["boot"] = before[0] if len(before) == 1 and before == after else None
    if len({a.get("boot") for a in arms.values()}) != 1:
        problems.append("the arms are not from one boot")
    for name, a in arms.items():
        m = a["manifest"]
        for key, want in REGISTERED.items():
            if m.get(key) != want:
                problems.append(f"{name}: {key} is {m.get(key)!r}, registered {want!r}")
        if not str(m.get("endpoint_sha256", "")).startswith(ENDPOINT_SHA):
            problems.append(f"{name}: endpoint binary is not {ENDPOINT_SHA}...")
        if not str(m.get("pi_sha256", {}).get("cp_verify", "")).startswith(CP_VERIFY_SHA):
            problems.append(f"{name}: cp_verify on the Pi is not {CP_VERIFY_SHA}...")
        if a["bits"] != registered_bits(SEEDS[name][0], 256, SEEDS[name][1]):
            problems.append(f"{name}: bits differ from the registered seed")
        problems += cpu_problems(name, a.get("cpu"))
        if len(laptop_loads(a.get("laptop"))) != 2:
            problems.append(f"{name}: laptop snapshot missing before or after")
        loads = load_samples(a.get("laptop_load"))
        if len(loads) < MIN_LOAD_SAMPLES:
            problems.append(f"{name}: only {len(loads)} laptop load samples during the arm")
        elif max(loads) > MAX_LOAD:
            problems.append(f"{name}: laptop load average reached {max(loads):.2f} during the arm, above {MAX_LOAD}")
        elif sum(x > BUSY_LOAD for x in loads) > BUSY_SHARE * len(loads):
            problems.append(f"{name}: laptop load average above {BUSY_LOAD} in more than "
                            f"{BUSY_SHARE:.0%} of the arm's samples")
    up = [l.split()[1] for l in arms[ARMS[0]]["manifest"].get("pi_before", []) if l.startswith("uptime_s ")]
    if not up or float(up[0]) < 900:
        problems.append(f"{ARMS[0]}: started less than 15 minutes after boot")
    starts = [arms[n]["manifest"].get("started", "") for n in ARMS]
    if starts != sorted(starts):
        problems.append("the arms did not start in the registered order")
    return problems


def heldout(trace: Path, bits: str, shuffles: int, perms: int) -> tuple[str, float]:
    """jitter_test's report and held-out decoder, as its command line prints them, with the exact null p."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ms = jitter_test.load_ms(str(trace), bits)
        jitter_test.report("signal ", ms, bits, perms)
        p = jitter_test.heldout_report("signal ", ms, bits, shuffles)
    return buf.getvalue().rstrip(), p


def verdict(code_p: float, control_p: float) -> str:
    if code_p < 0.01 and control_p > 0.05:
        return "leak shown"
    if code_p > 0.05:
        return "not detected"
    return "inconclusive"


def write_joined(out: Path, label: str, blocks: list[tuple[list[dict], str]], drop_last: bool) -> tuple[Path, str]:
    rows, bits = join(blocks, drop_last)
    trace = out / f"{label}.jsonl"
    trace.write_text("".join(json.dumps(r) + "\n" for r in rows))
    (out / f"{label}.bits").write_text(bits + "\n")
    return trace, bits


def shifted_rows(a: dict, shift: int) -> tuple[list[dict], str]:
    """Rows shift..last of a block, row j labelled with bit j - shift, renumbered from 0."""
    rows, bits = a["rows"], a["bits"]
    keep = [(r, bits[j - shift]) for j, r in enumerate(rows) if 0 <= j - shift < len(bits)]
    out = [{**r, "id": n, "answer": {**r["answer"], "id": n}} for n, (r, _) in enumerate(keep)]
    return out, "".join(b for _, b in keep)


def lateness_pairs(a: dict) -> list[tuple[float, str]]:
    return lateness(a["records"], a["bits"])


def boot_diff(blocks_u: list[list[tuple[float, str]]], blocks_p: list[list[tuple[float, str]]], reps: int,
              seed: int = 12) -> dict:
    """Bootstrap within block and bit: d(U), d(P) and d(U) - d(P), with 99 % percentile intervals."""
    def resample(blocks, rng):
        out = []
        for pairs in blocks:
            for b in "01":
                xs = [x for x, bit in pairs if bit == b]
                out += [(rng.choice(xs), b) for _ in xs]
        return out

    rng = random.Random(seed)
    du, dp, dd, dm = [], [], [], []
    for _ in range(reps):
        u, p = median_diff(resample(blocks_u, rng)), median_diff(resample(blocks_p, rng))
        du.append(u)
        dp.append(p)
        dd.append(u - p)
        dm.append(abs(u) - abs(p))

    pool_u = [x for b in blocks_u for x in b]
    pool_p = [x for b in blocks_p for x in b]
    du_, dp_ = median_diff(pool_u), median_diff(pool_p)
    return {"d_u": du_, "ci_u": ci(du), "d_p": dp_, "ci_p": ci(dp), "diff": du_ - dp_, "ci_diff": ci(dd),
            "mag": abs(du_) - abs(dp_), "ci_mag": ci(dm)}


def ci(xs: list[float], level: float = 0.99) -> tuple[float, float]:
    """Percentile interval with the same number of resamples left out at each end."""
    xs = sorted(xs)
    k = round((1 - level) / 2 * (len(xs) - 1))
    return xs[k], xs[len(xs) - 1 - k]


def effect_reading(b: dict) -> str:
    """Amended 23 Nov, before any data: a magnitude reading, not a signed one. U must show a shift
    (its interval excludes zero, either sign) for there to be anything to reduce."""
    u_shift = b["ci_u"][0] > 0 or b["ci_u"][1] < 0
    if u_shift and b["ci_mag"][0] > 0:
        return "reduced"
    if b["ci_mag"][1] < 0:
        return "increased"
    return "no difference shown"


def centred_rows(a: dict) -> list[dict]:
    """A block's analysed rows with the block's median reply time subtracted (the S1 secondary)."""
    rows = a["rows"][:-1]
    med = statistics.median(r["elapsed_ms"] for r in rows)
    return [{**r, "elapsed_ms": r["elapsed_ms"] - med} for r in rows]


def block_median_diffs(a: dict) -> float:
    rows, bits = a["rows"][:-1], a["bits"]
    one = [r["elapsed_ms"] for r, b in zip(rows, bits) if b == "1"]
    zero = [r["elapsed_ms"] for r, b in zip(rows, bits) if b == "0"]
    return statistics.median(one) - statistics.median(zero)


def admission_metrics(a: dict, shift: int) -> list[tuple[float, float | None, str]]:
    """(client time minus admission-to-send, admission gap minus the period, label) per row with a label."""
    out = []
    rows, tr, bits = a["rows"], a["traces"], a["bits"]
    for j, r in enumerate(rows):
        i = j - shift
        if not 0 <= i < len(bits):
            continue
        m = r["elapsed_ms"] - (tr[j]["sent"] - tr[j]["admit"]) / 1e6
        g = (tr[j]["admit"] - tr[j - 1]["admit"]) / 1e6 - PERIOD_MS if j > 0 else None
        out.append((m, g, bits[i]))
    return out


def median_perm(values: list[tuple[float, str]], perms: int, seed: int = 0) -> tuple[float, float]:
    return median_diff(values), permutation_p(values, perms, random.Random(seed))


def running_check_age(a: dict) -> list[tuple[str, float | None, float]]:
    """(bit, age in s of another request's check running at this release or None, lateness ms)."""
    tr, out = a["traces"], []
    for i, b in enumerate(a["bits"]):
        t = tr[i]
        ages = [(t["target"] - o["check_start"]) / 1e9 for k, o in tr.items()
                if k != i and o.get("check_start") is not None and o.get("check_end") is not None
                and o["check_start"] <= t["target"] <= o["check_end"]]
        out.append((b, min(ages) if ages else None, (t["sent"] - t["target"]) / 1e6))
    return out


def outliers(a: dict) -> tuple[int, float, int, float]:
    client = [r["elapsed_ms"] for r in a["rows"][:-1]]
    med = statistics.median(client)
    late = [x for x, _ in lateness_pairs(a)]
    return (sum(c > med + 1 for c in client), max(client) - med, sum(x > 1 for x in late), max(late))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("--heldout", type=int, default=10000)
    ap.add_argument("--perms", type=int, default=20000)
    ap.add_argument("--boot", type=int, default=10000)
    ap.add_argument("--gate", required=True, help="the gate's run folder, to check it ran on the same boot")
    a = ap.parse_args(argv)
    out = Path(a.out)
    arms = {name: load(out, name) for name in ARMS}
    problems = validity(arms)
    gate_boots = set()
    for mf in Path(a.gate).glob("*.manifest.json"):
        m = json.loads(mf.read_text())
        gate_boots |= {l.split()[1] for l in m.get("pi_before", []) if l.startswith("boot_id ")}
    if gate_boots != {arms[ARMS[0]].get("boot")}:
        problems.append("the gate did not run on this boot")
    print("validity:", "ok" if not problems else "; ".join(problems))
    if problems:
        return 2

    print("\n1-2. Held-out decoder (registered primary)")
    verdicts = {}
    for cond, s1, s2, h in (("U", "p12_SU1", "p12_SU2", "p12_HU"), ("P", "p12_SP1", "p12_SP2", "p12_HP")):
        trace, bits = write_joined(out, f"S{cond}", [(arms[s1]["rows"], arms[s1]["bits"]),
                                                      (arms[s2]["rows"], arms[s2]["bits"])], True)
        text, code_p = heldout(trace, bits, a.heldout, a.perms)
        ctrace, cbits = write_joined(out, f"H{cond}", [(arms[h]["rows"], arms[h]["bits"])], True)
        ctext, control_p = heldout(ctrace, cbits, a.heldout, a.perms)
        verdicts[cond] = verdict(code_p, control_p)
        print(f"{cond} code ({s1}+{s2}):\n{text}\n{cond} control ({h}):\n{ctext}\n{cond}: {verdicts[cond]}")

    print("\n3. Release lateness by bit, endpoint's clock (ms)")
    b = boot_diff([lateness_pairs(arms["p12_SU1"]), lateness_pairs(arms["p12_SU2"])],
                  [lateness_pairs(arms["p12_SP1"]), lateness_pairs(arms["p12_SP2"])], a.boot)
    print(f"U: {b['d_u']:+.4f} (99 % interval {b['ci_u'][0]:+.4f} to {b['ci_u'][1]:+.4f})")
    print(f"P: {b['d_p']:+.4f} (99 % interval {b['ci_p'][0]:+.4f} to {b['ci_p'][1]:+.4f})")
    print(f"U minus P (registered statistic): {b['diff']:+.4f} (99 % interval {b['ci_diff'][0]:+.4f} to "
          f"{b['ci_diff'][1]:+.4f})  ({a.boot} resamples within block and bit)")
    print(f"|U| minus |P|: {b['mag']:+.4f} (99 % interval {b['ci_mag'][0]:+.4f} to {b['ci_mag'][1]:+.4f}): "
          f"{effect_reading(b)} (amended reading)")
    if b["ci_p"][1] < 0:
        print("P's shift is below zero: pinning reversed the sign, which is not a reduction")
    for name in ("p12_HU", "p12_HP"):
        d, p = median_perm(lateness_pairs(arms[name]), a.perms)
        print(f"{name} (honest, sham labels): {d:+.4f}, permutation p {p:.4f}")

    print("\n4. Secondaries (explain, never decide)")
    for cond, s1, s2 in (("U", "p12_SU1", "p12_SU2"), ("P", "p12_SP1", "p12_SP2")):
        trace, bits = write_joined(out, f"S{cond}_centred", [(centred_rows(arms[s1]) + [arms[s1]["rows"][-1]],
                                                                arms[s1]["bits"]),
                                                               (centred_rows(arms[s2]) + [arms[s2]["rows"][-1]],
                                                                arms[s2]["bits"])], True)
        text, _ = heldout(trace, bits, a.heldout, a.perms)
        meds = [statistics.median(r["elapsed_ms"] for r in arms[s]["rows"][:-1]) for s in (s1, s2)]
        print(f"{cond} decoder on block-median-centred times (block medians {meds[0]:.4f}, {meds[1]:.4f} ms):\n{text}")
        per_block = [block_median_diffs(arms[s]) for s in (s1, s2)]
        print(f"{cond} client median difference per block {per_block[0]:+.4f}, {per_block[1]:+.4f}; "
              f"mean {statistics.mean(per_block):+.4f} ms")
    for cond, s1, s2, h in (("U", "p12_SU1", "p12_SU2", "p12_HU"), ("P", "p12_SP1", "p12_SP2", "p12_HP")):
        blocks = [shifted_rows(arms[s1], 2), shifted_rows(arms[s2], 2)]
        trace, bits = write_joined(out, f"S{cond}_shift2", blocks, False)
        text, _ = heldout(trace, bits, a.heldout, a.perms)
        print(f"{cond} decoder with labels shifted by 2 (rows 2..256 of each block):\n{text}")
        hblock = shifted_rows(arms[h], 2)
        htrace, hbits = write_joined(out, f"H{cond}_shift2", [hblock], False)
        htext, _ = heldout(htrace, hbits, a.heldout, a.perms)
        print(f"{cond} honest, shifted by 2:\n{htext}")
        for label, names in ((f"{cond} code", (s1, s2)), (f"{cond} honest", (h,))):
            for shift in (2, 3):
                ms = [x for n in names for x in admission_metrics(arms[n], shift)]
                if shift == 2:
                    d, p = median_perm([(m, l) for m, _, l in ms], a.perms)
                    print(f"{label}: client minus admission-to-send, shift 2: {d:+.4f} ms, p {p:.4f} "
                          f"(expected below 0)")
                d, p = median_perm([(g, l) for _, g, l in ms if g is not None], a.perms)
                print(f"{label}: admission gap on the Pi's clock, shift {shift}: {d:+.4f} ms, p {p:.4f} "
                      f"(expected {'below' if shift == 2 else 'above'} 0)")
    for name in ARMS:
        ages = running_check_age(arms[name])
        for bit in "01":
            sel = [(age, late) for b_, age, late in ages if b_ == bit]
            busy = [(age, late) for age, late in sel if age is not None]
            idle = [late for age, late in sel if age is None]
            busy_txt = (f"check running at {len(busy)}: median age {statistics.median(x for x, _ in busy):.2f} s, "
                        f"lateness {statistics.median(y for _, y in busy):.4f} ms" if busy else "no check running")
            idle_txt = f"; idle at {len(idle)}: lateness {statistics.median(idle):.4f} ms" if idle else ""
            print(f"{name} bit {bit}: {busy_txt}{idle_txt}")
    for name in ARMS:
        bad = [(r["id"], arms[name]["bits"][r["id"]] if r["id"] < len(arms[name]["bits"]) else "-")
               for r in arms[name]["rows"] if not r["answer"].get("ok")]
        late = sum("ms late" in l for l in (arms[name].get("server") or "").splitlines())
        print(f"{name}: replies not ok {len(bad)}" + (f" (id, bit: {bad[:10]})" if bad else "") +
              f"; server sends reported late {late}")
    for name in ARMS:
        n_client, max_client, n_late, max_late = outliers(arms[name])
        print(f"{name}: client outliers {n_client} (max {max_client:.2f} ms above median); "
              f"endpoint lateness above 1 ms {n_late} (max {max_late:.2f} ms)")
    print(f"\nRegistered readings: U {verdicts['U']}; P {verdicts['P']}; effect {effect_reading(b)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
