import json

import pytest

from ventnet import solve
from ventnet.io import EXAMPLES, dumps, load_network, loads
from ventnet.reporting import branch_rows, csv_bytes
from ventnet.visualization import network_svg


@pytest.mark.parametrize("path", list(EXAMPLES.glob("*.json")), ids=lambda f: f.stem)
def test_roundtrip(path):
    mine = load_network(path)
    assert loads(dumps(mine)) == mine


@pytest.mark.parametrize(
    "invalid",
    [
        "[]",
        "{}",
        '{"name":"A","name":"B"}',
        '{"version":2}',
        '{"name":"bad","airways":[[]]}',
        '{"name":"bad","airways":[{"id":"x"}]}',
        "x" * 524289,
    ],
)
def test_bad_upload(invalid):
    with pytest.raises(ValueError):
        loads(invalid)


def test_geometry_and_unknown_fields(mine):
    data = json.loads(dumps(mine))
    e = data["airways"][0]
    e["geometry"] = {"k": 0.01, "length": 100, "perimeter": 18}
    with pytest.raises(ValueError):
        loads(json.dumps(data))
    del e["resistance"]
    assert loads(json.dumps(data)).edge("I1").resistance == pytest.approx(18 / 14**3)
    e["unknown"] = 1
    with pytest.raises(ValueError):
        loads(json.dumps(data))


def test_svg_and_csv_escaping(mine):
    net = mine.edit("I1", id="=<script>alert(1)</script>")
    s = solve(net)
    assert "<script>" not in network_svg(s)
    assert "'=<script>" in csv_bytes(branch_rows(s)).decode("utf-8-sig")
