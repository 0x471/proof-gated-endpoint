import sys

from conftest import ROOT

sys.path.insert(0, str(ROOT / "observer"))
import json

import pytest

import cap_check  # noqa: E402
from cap_check import decode_cap_aware, intended, predict  # noqa: E402


def test_one_failure_per_batch_at_the_coded_position():
    failed = intended("0111", 4, 8)
    # 2 bits per batch of 4: "01" fails position 1, "11" position 3, as prover/server.py encodes them.
    assert failed == [False, True, False, False, False, False, False, True]


def test_no_policy_passes_every_answer_the_server_did_not_fail():
    failed = [False, True, False, True]
    assert predict(failed, None, None) == [True, False, True, False]


def test_halt_stops_everything_from_the_nth_failure():
    failed = [False, True, False, True, False]
    assert predict(failed, None, 2) == [True, False, True, False, False]
    assert predict(failed, None, 1) == [True, False, False, False, False]


def test_cap_cooldown_refuses_the_next_replies():
    failed = [True, False, True, False, False, False]
    assert predict(failed, (4, 1, 2), None) == [False, True, False, False, False, True]


def test_cap_aware_decoder_reads_the_failure_that_trips_the_cap():
    bits = "0110"  # positions 1 and 2 of two batches of 4
    ok = predict(intended(bits, 4, 8), (8, 1, 8), None)
    # The 2nd failure trips an 8-reply cooldown that covers the rest of its batch, so the
    # block decoder loses that batch; the cap's rule says its first unavailable reply is the failure.
    assert ok == [True, False, True, True, True, True, False, False]
    rows = [{"answer": {"ok": o}} for o in ok]
    assert cap_check.decode_failure_position(rows, 4) == "01??"
    assert decode_cap_aware(ok, 4, (8, 1, 8)) == "0110"


def test_cap_aware_decoder_matches_every_planted_bit_it_reads():
    import random
    r = random.Random(4)
    for _ in range(50):
        bits = "".join(r.choice("01") for _ in range(32))
        for cap in ((64, 1, 64), (64, 2, 32), (16, 1, 8)):
            ok = predict(intended(bits, 16, 128), cap, None)
            got = decode_cap_aware(ok, 16, cap)
            assert all(g in ("?", b) for g, b in zip(got, bits))


def write(tmp_path, rows):
    f = tmp_path / "t.jsonl"
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return str(f)


@pytest.mark.parametrize("n", [0, 7, 9])
def test_refuses_a_trace_of_the_wrong_length(tmp_path, n):
    rows = [{"id": i, "answer": {"id": i, "ok": True}} for i in range(n)]
    with pytest.raises(SystemExit):
        cap_check.main([write(tmp_path, rows), "0110", "--batch", "4", "--cap", "8", "1", "8"])


def test_refuses_replies_out_of_order(tmp_path):
    rows = [{"id": i, "answer": {"id": i, "ok": True}} for i in (1, 0, 2, 3, 4, 5, 6, 7)]
    with pytest.raises(SystemExit):
        cap_check.main([write(tmp_path, rows), "0110", "--batch", "4"])
