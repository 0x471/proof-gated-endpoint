import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "observer"))
import figures  # noqa: E402

RUNS = {"p9": ROOT / "runs/p9_20261121b", "p10": ROOT / "runs/p10_20261121", "p11": ROOT / "runs/p11_20261121"}


def test_ticks_cover_the_range_with_round_steps():
    assert figures.ticks(0, 12.5) == [0, 2.5, 5, 7.5, 10, 12.5]
    assert figures.ticks(0, 0.6) == [0, 0.2, 0.4, 0.6]


def test_strips_count_every_value_and_those_beyond_the_axis():
    body = "".join(figures.strips(100, 300, 0, [("row", [0.1, 0.2, 5.0], "#000")], 0, 1))
    assert body.count("<circle") == 3
    assert "n 3, median 0.2; 1 beyond the axis" in body
    low = "".join(figures.strips(100, 300, 0, [("row", [-0.5, 0.2, 0.3], "#000")], 0, 1))
    assert "n 3, median 0.2; 1 below the axis" in low


@pytest.mark.skipif(not all(p.exists() for p in RUNS.values()), reason="needs the local protocol 9-11 runs")
def test_all_figures_are_valid_svg(tmp_path):
    figures.main(["--p9", str(RUNS["p9"]), "--p10", str(RUNS["p10"]), "--p11", str(RUNS["p11"]), "--out", str(tmp_path)])
    names = sorted(p.name for p in tmp_path.glob("*.svg"))
    assert names == ["load-p11.svg", "order-to-failure.svg", "protocol10-arms.svg", "timing-p9.svg"]
    for p in tmp_path.glob("*.svg"):
        ET.parse(p)



def test_protocol_12_figure_draws_every_arm(tmp_path):
    import json
    sys.path.insert(0, str(ROOT / "tests"))
    from test_protocol12 import block
    import protocol12
    for name in protocol12.ARMS:
        a = block("01" * 8)
        (tmp_path / f"{name}.endpoint.jsonl").write_text("".join(json.dumps(r) + "\n" for r in a["records"]))
        (tmp_path / f"{name}.bits").write_text(a["bits"] + "\n")
    svg = figures.load_p12(tmp_path)
    ET.fromstring(svg)
    assert svg.count("n 16, median") == 4 and svg.count("n 8, median") == 4  # pooled code blocks, single honest arms
