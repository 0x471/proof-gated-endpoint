import json
import random
import sys

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "observer"))
import jitter_test  # noqa: E402
import protocol12 as p12  # noqa: E402


def block(bits, admit_step=7_000_000_000, late_ns=None, client_extra=None):
    n = len(bits) + 1
    rows, records = [], []
    for j in range(n):
        admit = 1_000_000_000 + j * admit_step + (client_extra[j] if client_extra else 0)
        target = admit + 10_000_000_000
        sent = target + (late_ns[j] if late_ns else 100_000)
        trace = {"cid": j, "admit": admit, "answer": admit + 1, "check_start": admit + 2,
                 "check_end": admit + 3, "target": target, "sent": sent}
        records.append({"seq": j + 1, "result": "accept", "trace": trace})
        rows.append({"id": j, "elapsed_ms": (sent - admit) / 1e6 + 1.0, "answer": {"id": j, "ok": True}})
    return {"rows": rows, "records": records, "bits": bits, "traces": {r["trace"]["cid"]: r["trace"] for r in records}}


def cpu_log(name, samples=30):
    pinned = name in p12.PINNED
    lines = []
    for k in range(samples):
        up = 1000 + 60 * k
        lines.append(f"{up} endpoint 500 pge-endpoint {'0' if pinned else '0-3'}")
        lines.append(f"{up} endpoint 501 worker {'1-3' if pinned else '0-3'}")
        if k % 3:
            lines.append(f"{up} cp_verify 900 cp_verify {'1-3' if pinned else '0-3'}")
    return "\n".join(lines) + "\n"


def load_log(values=None, n=180):
    values = values or [2.5 + 0.3 * ((k * 7) % 5) / 4 for k in range(n)]
    return "".join(f"{1764000000 + 10 * k}  {v:.2f} 2.40 2.30\n" for k, v in enumerate(values))


LOAD = load_log()
LAPTOP = ("before 2026-11-25T09:00:00Z 9:00  up 1 day, 8 users, load averages: 2.36 2.55 2.70\n"
          "after 2026-11-25T09:30:00Z 9:30  up 1 day, 8 users, load averages: 2.10 2.40 2.60\n")


def manifest(name, **over):
    m = {"status": "ok", "release_cpu": "0" if name in p12.PINNED else "", "cpu_sample": True, "commit": "c",
         "endpoint_sha256": "fd63c803aa", "pi_sha256": {"cp_verify": "25c4a614bb"},
         "pi_before": ["boot_id b", "uptime_s 1200.5"], "pi_after": ["boot_id b"],
         "started": f"2026-11-25T{9 + p12.ARMS.index(name):02d}:00:00Z", **p12.REGISTERED}
    return {**m, **over}


def bits_of(name):
    seed, skip = p12.SEEDS[name]
    return p12.registered_bits(seed, 256, skip)


def arms(**over):
    out = {}
    for name in p12.ARMS:
        o = dict(over.get(name, {}))
        out[name] = {"manifest": manifest(name, **o.pop("manifest", {})), "bits": bits_of(name),
                     "cpu": cpu_log(name), "laptop": LAPTOP, "laptop_load": LOAD, **o}
    return out


def test_registered_bits_match_the_runners_bits_function():
    r = random.Random(121)
    assert p12.registered_bits(121, 256, 256) == "".join(r.choice("01") for _ in range(512))[256:]


@pytest.mark.parametrize("code, control, expected", [
    (0.005, 0.5, "leak shown"), (0.005, 0.04, "inconclusive"), (0.03, 0.5, "inconclusive"),
    (0.2, 0.01, "not detected"), (100 / 10001, 0.5, "leak shown"), (0.01, 0.5, "inconclusive"),
    (0.05, 0.5, "inconclusive"), (0.0500001, 0.5, "not detected")])
def test_decision_rule(code, control, expected):
    assert p12.verdict(code, control) == expected


def reading(ci_u, ci_mag):
    return p12.effect_reading({"ci_u": ci_u, "ci_mag": ci_mag})


def test_effect_is_a_magnitude_reading():
    assert reading((0.1, 0.3), (0.01, 0.2)) == "reduced"
    assert reading((0.1, 0.3), (-0.2, -0.01)) == "increased"
    assert reading((0.1, 0.3), (-0.01, 0.01)) == "no difference shown"
    assert reading((-0.01, 0.3), (0.01, 0.2)) == "no difference shown"  # no U shift shown, nothing to reduce
    assert reading((-0.3, -0.1), (0.01, 0.2)) == "reduced"  # a negative U shift that pinning shrank


def test_a_reversed_sign_under_pinning_is_not_a_reduction():
    bits = "01" * 20
    up = block(bits, late_ns=[120_000 if b == "1" else 100_000 for b in bits] + [100_000])
    down = block(bits, late_ns=[40_000 if b == "1" else 100_000 for b in bits] + [100_000])
    b = p12.boot_diff([p12.lateness_pairs(up)], [p12.lateness_pairs(down)], 200)
    assert b["diff"] > 0  # the old signed reading would have said "reduced"
    assert p12.effect_reading(b) != "reduced"


def test_interval_leaves_out_the_same_count_at_each_end():
    xs = list(range(10000))
    lo, hi = p12.ci(xs)
    assert sum(x < lo for x in xs) == sum(x > hi for x in xs) == 50
    lo, hi = p12.ci(list(range(200)))
    assert sum(x < lo for x in range(200)) == sum(x > hi for x in range(200)) == 1


def test_validity_accepts_a_run_as_registered():
    assert p12.validity(arms()) == []


@pytest.mark.parametrize("arm, field, value", [
    ("p12_SU1", "status", "failed"), ("p12_SP2", "release_cpu", ""), ("p12_HU", "release_cpu", "0"),
    ("p12_HP", "cpu_sample", False), ("p12_SU2", "commit", "other"), ("p12_SP1", "endpoint_sha256", "x"),
    ("p12_HU", "pi_after", ["boot_id other"]), ("p12_HP", "pi_before", []), ("p12_SU2", "spin_ms", 4.0),
    ("p12_SP1", "deadline", 7.5), ("p12_HU", "confine", "landlock"), ("p12_HP", "period_ms", "-"),
    ("p12_SU1", "pi_sha256", {"cp_verify": "00"}), ("p12_SU1", "pi_before", ["boot_id b", "uptime_s 300"])])
def test_validity_refuses_any_broken_arm(arm, field, value):
    assert p12.validity(arms(**{arm: {"manifest": {field: value}}}))


def test_validity_refuses_arms_from_two_boots():
    over = {n: {"manifest": {"pi_before": ["boot_id two", "uptime_s 5000"], "pi_after": ["boot_id two"]}}
            for n in ("p12_SU2", "p12_SP2")}
    assert "the arms are not from one boot" in p12.validity(arms(**over))


def test_validity_refuses_arms_out_of_order():
    over = {"p12_SP1": {"manifest": {"started": "2026-11-25T23:00:00Z"}}}
    assert "the arms did not start in the registered order" in p12.validity(arms(**over))


def test_validity_refuses_bits_that_are_not_the_registered_draw():
    b = bits_of("p12_SU2")
    assert p12.validity(arms(p12_SU2={"bits": ("1" if b[0] == "0" else "0") + b[1:]}))


@pytest.mark.parametrize("arm, cpu", [
    ("p12_HP", None), ("p12_HP", ""), ("p12_SU1", "1000 endpoint 500 pge-endpoint 0-3\n"),
    ("p12_SP1", cpu_log("p12_SP1").replace("cp_verify 1-3", "cp_verify 0-3")),
    ("p12_SP2", cpu_log("p12_SP2").replace("pge-endpoint 0\n", "pge-endpoint 0-3\n")),
    ("p12_HU", cpu_log("p12_HU").replace("worker 0-3", "worker 1-3")),
    ("p12_HP", cpu_log("p12_HP").replace("cp_verify 900 cp_verify 1-3", "cp_verify 900 cp_verify"))])
def test_validity_reads_the_cpu_samples_not_the_flag(arm, cpu):
    assert p12.validity(arms(**{arm: {"cpu": cpu}}))


def test_cpu_samples_ignore_a_line_left_empty_by_an_exiting_process():
    log = cpu_log("p12_SP1") + "2900 cp_verify 901 cp_verify\n"
    assert p12.cpu_problems("p12_SP1", log) == []


@pytest.mark.parametrize("laptop", [None, LAPTOP.splitlines()[0] + "\n"])
def test_validity_refuses_an_unrecorded_laptop_snapshot(laptop):
    assert p12.validity(arms(p12_HU={"laptop": laptop}))


@pytest.mark.parametrize("load, ok", [
    (load_log(), True),
    (load_log([2.5] * 170 + [6.0] * 8), True),            # above 5 in 8 of 178 samples: under 5 %
    (load_log([2.5] * 170 + [6.0] * 10), False),          # 10 of 180: over 5 %
    (load_log([2.5] * 179 + [8.5]), False),               # one sample above 8: a job ran during the arm
    (load_log(n=100), False), (None, False), ("garbage\n", False)])
def test_validity_reads_the_laptop_load_during_each_arm(load, ok):
    assert (p12.validity(arms(p12_SP2={"laptop_load": load})) == []) is ok


def test_heldout_returns_the_exact_p_and_prints_jitter_tests_lines(tmp_path):
    r = random.Random(5)
    bits = "".join(r.choice("01") for _ in range(64))
    a = block(bits, late_ns=[400_000 if b == "1" else 100_000 for b in bits] + [100_000])
    trace, b = p12.write_joined(tmp_path, "S", [(a["rows"], bits)], True)
    text, p = p12.heldout(trace, b, 99, 200)
    want = jitter_test.heldout_report("signal ", jitter_test.load_ms(str(trace), b), b, 99)
    assert p == want and "held-out errors" in text and "signal " in text


def test_shifted_rows_label_row_j_with_bit_j_minus_shift():
    rows, bits = p12.shifted_rows(block("0110"), 2)
    assert bits == "011" and [r["id"] for r in rows] == [0, 1, 2]
    assert [r["answer"]["id"] for r in rows] == [0, 1, 2]
    assert rows[0]["elapsed_ms"] == block("0110")["rows"][2]["elapsed_ms"]


def test_admission_metrics_read_a_late_admission_from_both_clocks():
    bits = "0101" * 8
    extra = [0, 0] + [300_000 if b == "0" else 0 for b in bits]  # request j admitted late when bit j-2 is 0
    a = block(bits, client_extra=extra[: len(bits) + 1])
    for r, x in zip(a["rows"], extra):
        r["elapsed_ms"] += x / 1e6  # the client sees the late admission; the endpoint's admit-to-send doesn't
    ms = p12.admission_metrics(a, 2)
    d, _ = p12.median_perm([(m, l) for m, _, l in ms], 200)
    g, _ = p12.median_perm([(g, l) for _, g, l in ms if g is not None], 200)
    assert d == pytest.approx(-0.3) and g < 0


def test_bootstrap_difference_is_zero_for_identical_conditions_and_positive_when_p_is_flat():
    rng = random.Random(1)
    bits = "01" * 40
    leaky = block(bits, late_ns=[(400_000 if b == "1" else 100_000) + rng.randrange(50_000) for b in bits] + [0])
    flat = block(bits, late_ns=[100_000 + rng.randrange(50_000) for _ in bits] + [0])
    same = p12.boot_diff([p12.lateness_pairs(leaky)], [p12.lateness_pairs(leaky)], 200)
    assert same["diff"] == 0 and same["ci_diff"][0] <= 0 <= same["ci_diff"][1]
    assert same["ci_u"][0] < same["ci_u"][1]  # resamples vary, so the interval is not degenerate
    less = p12.boot_diff([p12.lateness_pairs(leaky)], [p12.lateness_pairs(flat)], 200)
    assert less["diff"] == pytest.approx(0.3, abs=0.05) and p12.effect_reading(less) == "reduced"


def test_centred_rows_remove_a_block_offset():
    a = block("0110")
    for r in a["rows"]:
        r["elapsed_ms"] += 5.0
    assert [r["elapsed_ms"] for r in p12.centred_rows(a)] == [0.0] * 4


def test_load_refuses_a_block_with_a_missing_reply(tmp_path):
    a = block("01")
    (tmp_path / "x.trace.jsonl").write_text("".join(json.dumps(r) + "\n" for r in a["rows"][:-1]))
    (tmp_path / "x.endpoint.jsonl").write_text("".join(json.dumps(r) + "\n" for r in a["records"]))
    (tmp_path / "x.bits").write_text("01\n")
    (tmp_path / "x.manifest.json").write_text("{}")
    with pytest.raises(ValueError):
        p12.load(tmp_path, "x")


def write_run(out, leak_u_ns):
    rng = random.Random(7)
    for name in p12.ARMS:
        bits = bits_of(name)
        shift = leak_u_ns if name in ("p12_SU1", "p12_SU2") else 0
        late = [100_000 + rng.randrange(100_000) + (shift if b == "1" else 0) for b in bits] + [100_000]
        a = block(bits, late_ns=late)
        (out / f"{name}.trace.jsonl").write_text("".join(json.dumps(r) + "\n" for r in a["rows"]))
        (out / f"{name}.endpoint.jsonl").write_text("".join(json.dumps(r) + "\n" for r in a["records"]))
        (out / f"{name}.bits").write_text(bits + "\n")
        (out / f"{name}.manifest.json").write_text(json.dumps(manifest(name)))
        (out / f"{name}.cpu.log").write_text(cpu_log(name))
        (out / f"{name}.laptop.txt").write_text(LAPTOP)
        (out / f"{name}.laptop_load.log").write_text(LOAD)
        (out / f"{name}.server.log").write_text("")


def gate_dir(tmp_path, boot="b"):
    gate = tmp_path / "gate"
    gate.mkdir(exist_ok=True)
    (gate / "fp_gate_cpu.manifest.json").write_text(json.dumps({"pi_before": [f"boot_id {boot}"]}))
    return str(gate)


def test_main_reads_a_planted_u_leak_and_its_removal(tmp_path, capsys):
    write_run(tmp_path, 300_000)
    argv = [str(tmp_path), "--gate", gate_dir(tmp_path), "--heldout", "199", "--perms", "199", "--boot", "200"]
    assert p12.main(argv) == 0
    text = capsys.readouterr().out
    assert "validity: ok" in text
    assert "Registered readings: U leak shown; P not detected; effect reduced" in text
    assert "replies not ok 0" in text and "block-median-centred" in text


def test_main_refuses_to_read_an_invalid_run(tmp_path, capsys):
    write_run(tmp_path, 300_000)
    (tmp_path / "p12_SP1.cpu.log").write_text("")
    assert p12.main([str(tmp_path), "--gate", gate_dir(tmp_path), "--heldout", "19", "--perms", "19",
                     "--boot", "20"]) == 2
    assert "p12_SP1: no CPU samples" in capsys.readouterr().out


def test_main_needs_the_gate(tmp_path):
    write_run(tmp_path, 0)
    with pytest.raises(SystemExit):
        p12.main([str(tmp_path), "--heldout", "19", "--perms", "19", "--boot", "20"])


@pytest.mark.parametrize("boot, code", [("b", 0), ("other", 2)])
def test_main_checks_the_gate_ran_on_the_same_boot(tmp_path, capsys, boot, code):
    run, gate = tmp_path / "run", tmp_path / "gate"
    run.mkdir()
    gate.mkdir()
    write_run(run, 300_000)
    (gate / "fp_gate_cpu.manifest.json").write_text(json.dumps({"pi_before": [f"boot_id {boot}"]}))
    argv = [str(run), "--gate", str(gate), "--heldout", "19", "--perms", "19", "--boot", "20"]
    assert p12.main(argv) == code
