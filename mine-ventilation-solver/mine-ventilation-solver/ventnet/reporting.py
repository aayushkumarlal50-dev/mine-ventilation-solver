"""Export-friendly tables shared by the web interface and tests."""

import csv
import io
from dataclasses import asdict

from .checks import check_limits
from .optimizer import SearchResult
from .solver import SolverResult


def branch_rows(result: SolverResult) -> list[dict]:
    failed = {x.edge for x in check_limits(result) if not x.passed}
    rows = []
    fan = result.network.fan
    for i, e in enumerate(result.network.airways):
        q = float(result.flows[i])
        rows.append(
            {
                "ID": e.id,
                "From": e.start,
                "To": e.end,
                "Flow (m³/s)": q,
                "Speed (m/s)": abs(q) / e.area if e.area else None,
                "Total R": e.total_R,
                "Loss (Pa)": float(result.losses[i]),
                "Fan (Pa)": result.fan_pressure if fan and fan.edge == e.id else 0,
                "NVP (Pa)": e.nvp,
                "Net (Pa)": float(result.net_pressure[i]),
                "State": "Check limit"
                if e.id in failed
                else ("Reverse" if q < 0 else "Still" if q == 0 else "Forward"),
            }
        )
    return rows


def search_rows(search: SearchResult) -> list[dict]:
    rows = []
    for c in search.rows:
        row = {"speed": c.speed, "regulator_R": c.regulator_R, "feasible": c.feasible}
        for prefix, case in (("nominal", c.normal), ("stress", c.stress)):
            if case:
                row.update(
                    {
                        f"{prefix}_{k}": v
                        for k, v in asdict(case).items()
                        if k not in {"margins", "checks"}
                    }
                )
                for label, margin in zip(case.checks, case.margins, strict=True):
                    row[f"{prefix}_margin_{label}"] = margin
                row[f"{prefix}_feasible"] = case.feasible
        rows.append(row)
    return rows


def csv_bytes(rows: list[dict]) -> bytes:
    """Quote spreadsheet formula prefixes in user-provided text, keep numbers numeric."""
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                k: (
                    "'" + v
                    if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@"))
                    else v
                )
                for k, v in row.items()
            }
        )
    return out.getvalue().encode("utf-8-sig")
