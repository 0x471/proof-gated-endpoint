"""How long cp_verify takes on a FlashProve proof and on copies broken in different places. Exploratory.

Usage: python3 device/flashprove_check_times.py CP_VERIFY EXAMPLE_DIR OUT [--accepts 3] [--each 2] [--seed 25]

EXAMPLE_DIR is one of FlashProve's examples (config/, ivk/, example.req, example.y, example.proof, ID.txt).
The changed copies: one bit flipped at 10, 50 and 90 % of the proof, the request's first word and the word
before its last two changed by one. Calls run in a shuffled order, so a case's time isn't confounded with
warm-up or heat. Prints and saves, per call: case, exit code, the last output line, wall time, and the peak
resident memory of the largest finished child so far (MiB). Needs Linux and enough memory for the example.
"""
import argparse, json, os, random, resource, struct, subprocess, time


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cp_verify"); ap.add_argument("example"); ap.add_argument("out")
    ap.add_argument("--accepts", type=int, default=3); ap.add_argument("--each", type=int, default=2)
    ap.add_argument("--seed", type=int, default=25)
    a = ap.parse_args()
    ex, out = a.example, a.out
    os.makedirs(out, exist_ok=True)
    ident = open(f"{ex}/ID.txt").read().strip()
    req, y, proof = (open(f"{ex}/{n}", "rb").read() for n in ("example.req", "example.y", "example.proof"))

    def word(b, i):
        b = bytearray(b); v = struct.unpack_from("<I", b, 4 * i)[0]
        b[4 * i:4 * i + 4] = struct.pack("<I", v - 1 if v > 0 else v + 1); return bytes(b)

    def flip(b, frac):
        b = bytearray(b); b[int(len(b) * frac)] ^= 1; return bytes(b)

    n = len(req) // 4
    cases = {"accept": (req, proof), "flip_10pct": (req, flip(proof, 0.10)), "flip_50pct": (req, flip(proof, 0.50)),
             "flip_90pct": (req, flip(proof, 0.90)), "prompt_first": (word(req, 0), proof),
             "req_word_last_cont": (word(req, n - 3), proof)}
    for name, (r, p) in cases.items():
        open(f"{out}/{name}.req", "wb").write(r); open(f"{out}/{name}.proof", "wb").write(p)
    open(f"{out}/example.y", "wb").write(y)
    plan = ["accept"] * a.accepts + [c for c in cases if c != "accept" for _ in range(a.each)]
    random.Random(a.seed).shuffle(plan)
    rows = []
    for k, name in enumerate(plan):
        t0 = time.perf_counter()
        pr = subprocess.run([a.cp_verify, f"{ex}/config", f"{ex}/ivk", f"{out}/{name}.req", f"{out}/example.y",
                             f"{out}/{name}.proof", "-id", ident, "-q"], capture_output=True, text=True)
        dt = time.perf_counter() - t0
        peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024
        last = (pr.stdout.strip().splitlines() or [""])[-1][:60]
        rows.append({"k": k, "case": name, "exit": pr.returncode, "last": last, "s": round(dt, 2), "maxrss_mib_so_far": peak})
        print(json.dumps(rows[-1]), flush=True)
    json.dump({"machine": os.uname().machine, "nproc": os.cpu_count(), "rows": rows}, open(f"{out}/summary.json", "w"), indent=1)


if __name__ == "__main__":
    main()
