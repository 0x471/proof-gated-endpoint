import json
import sys

from conftest import ROOT

sys.path.insert(0, str(ROOT / "observer"))
import by_result  # noqa: E402


def test_groups_lateness_and_check_time_by_result(tmp_path, capsys):
    recs = [{"result": "accept", "trace": {"target": 0, "sent": 100_000, "check_start": 0, "check_end": 5_000_000_000}},
            {"result": "deadline", "trace": {"target": 0, "sent": 1_500_000, "check_start": 0, "check_end": None}},
            {"result": "start"}]
    (tmp_path / "a.endpoint.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    by_result.main([str(tmp_path)])
    out = capsys.readouterr().out.splitlines()
    assert any("accept" in l and "lateness 0.100 ms" in l and "check 5.000 s" in l for l in out)
    assert any("deadline" in l and "lateness 1.500 ms" in l and "check -" in l for l in out)
    assert not any("start" in l.split()[1] for l in out)
