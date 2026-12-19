"""JSON schema v1. No implicit file reads from uploaded JSON."""

import json
from dataclasses import asdict
from pathlib import Path

from .fans import Fan
from .models import Airway, Network
from .network import build_network
from .resistance import resistance

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
MAX_BYTES = 512 * 1024


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"Duplicate JSON key {key!r}")
        obj[key] = value
    return obj


def _edge(data):
    if not isinstance(data, dict):
        raise ValueError("Each airway must be an object")
    fields = dict(data)
    if "geometry" in fields:
        if "resistance" in fields:
            raise ValueError("Specify resistance or geometry, never both")
        fields["resistance"] = resistance(area=fields.get("area"), **fields.pop("geometry"))
    return Airway(**fields)


def loads(data: str | bytes) -> Network:
    if len(data) > MAX_BYTES:
        raise ValueError("Maximum network size is 512 KiB")
    try:
        obj = json.loads(data, object_pairs_hook=_unique)
        if not isinstance(obj, dict) or set(obj) - {
            "version",
            "name",
            "airways",
            "fan",
            "positions",
        }:
            raise ValueError("Expected a network object with known fields")
        if type(obj.get("version", 1)) is not int or obj.get("version", 1) != 1:
            raise ValueError("Unsupported schema version")
        if not isinstance(obj["airways"], list) or len(obj["airways"]) > 150:
            raise ValueError("Expected a list of up to 150 airways")
        pos = obj.get("positions", {})
        if not isinstance(pos, dict) or not all(
            isinstance(xy, list) and len(xy) == 2 for xy in pos.values()
        ):
            raise ValueError("Positions must map node names to [x, y]")
        fan = Fan(**obj["fan"]) if obj.get("fan") is not None else None
        net = Network(
            obj["name"],
            tuple(_edge(x) for x in obj["airways"]),
            fan,
            tuple((key, *xy) for key, xy in pos.items()),
        )
        build_network(net)
        return net
    except (TypeError, KeyError, IndexError, RecursionError, OverflowError) as exc:
        raise ValueError(f"Malformed network input: {exc}") from exc


def load_network(path: str | Path) -> Network:
    return loads(Path(path).read_bytes())


def dumps(network: Network) -> str:
    """Write a reproducible scenario, resolving any geometry to SI resistance."""
    data = {
        "version": 1,
        "name": network.name,
        "airways": [
            {key: val for key, val in asdict(e).items() if val is not None} for e in network.airways
        ],
    }
    if network.fan:
        data["fan"] = asdict(network.fan)
    if network.positions:
        data["positions"] = {key: [x, y] for key, x, y in network.positions}
    return json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
