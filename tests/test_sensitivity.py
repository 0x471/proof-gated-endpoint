import random
import sys

import numpy as np

from conftest import ROOT

sys.path.insert(0, str(ROOT / "observer"))
import jitter_test  # noqa: E402
import sensitivity  # noqa: E402


def test_vectorised_decoder_matches_jitter_test_exactly():
    rng = random.Random(24)
    for _ in range(300):
        n = rng.choice([8, 16, 33, 64, 100])
        values = [round(rng.gauss(0, 1), rng.choice([0, 1, 3])) for _ in range(n)]  # rounding makes ties
        labels = "".join(rng.choice("01") for _ in range(n))
        a, b = sensitivity.heldout(np.array(values), np.array([[int(c) for c in labels]]))
        assert [a[0], b[0]] == jitter_test.heldout_errors(values, labels)


def test_null_p_matches_jitter_tests_heldout_report_in_distribution():
    rng = np.random.default_rng(2)
    values = rng.normal(size=128)
    labels = rng.integers(0, 2, size=128)
    p = sensitivity.null_p(values, labels, 1999, np.random.default_rng(3))
    slow = jitter_test.heldout_report("x", list(values), "".join(map(str, labels)), 1999)
    assert abs(p - slow) < 0.06  # two Monte Carlo estimates of the same null probability


def test_detection_is_rare_without_a_shift_and_certain_with_a_large_one():
    values = np.random.default_rng(4).normal(size=256)
    assert sensitivity.detection_rate(values, 0.0, 40, 199, np.random.default_rng(5)) <= 3
    assert sensitivity.detection_rate(values, 5.0, 10, 199, np.random.default_rng(6)) == 10


def test_load_can_drop_each_blocks_last_reply(tmp_path):
    import json
    for name in ("a", "b"):
        rows = [{"id": i, "elapsed_ms": float(i), "answer": {"id": i, "ok": True}} for i in range(3)]
        (tmp_path / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    paths = [str(tmp_path / "a.jsonl"), str(tmp_path / "b.jsonl")]
    assert list(sensitivity.load(paths)) == [0, 1, 2, 0, 1, 2]
    assert list(sensitivity.load(paths, drop_last=True)) == [0, 1, 0, 1]
