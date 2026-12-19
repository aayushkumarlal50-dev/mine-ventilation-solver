import csv
import json
import re
from pathlib import Path

import pytest

from scripts.reproduce import reproduce
from ventnet import solve
from ventnet.io import loads
from ventnet.optimizer import optimize
from ventnet.reporting import csv_bytes, search_rows
from ventnet.visualization import network_svg, operating_figure

ROOT = Path(__file__).parents[1]


def test_guide_example():
    sample = re.findall(
        r"```json\n(.+?)\n```", (ROOT / "docs/input.md").read_text(encoding="utf-8"), re.S
    )[0]
    duty = solve(loads(sample))
    assert duty.valid and duty.fan_flow == pytest.approx(50)
    assert duty.power_kw == pytest.approx(31.25)
    case = json.loads(sample)
    case["airways"][0]["nvp"] = 10
    assert len(operating_figure(solve(loads(json.dumps(case)))).data) == 2


def test_exported_grid(mine):
    grid = optimize(mine, "A2", speeds=(0.84,), settings=(0.3,), stress_edges=("B1", "B2"))
    data = csv_bytes(search_rows(grid)).decode("utf-8-sig")
    row = next(csv.DictReader(data.splitlines()))
    assert float(row["stress_margin_B1 Min flow (m³/s)"]) == pytest.approx(-0.82054031)
    assert row["nominal_feasible"] == "True" and row["feasible"] == "False"


def test_off_diagram(mine):
    plot = network_svg(solve(mine.with_speed(0)), color_by="Velocity")
    assert "0.00" in plot and "nan" not in plot.lower()


def test_reproducible_reports(tmp_path):
    reproduce(tmp_path)
    for name, n in [("grid", 403), ("validation", 10), ("case_study", 6)]:
        file = tmp_path / f"{name}.csv"
        with file.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == n
        if name == "grid":
            assert sum(x["feasible"] == "True" for x in rows) == 123
