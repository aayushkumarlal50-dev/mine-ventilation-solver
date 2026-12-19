"""Recompute the published checks and the two-face case without starting the UI."""

from argparse import ArgumentParser
from pathlib import Path

from ventnet import solve
from ventnet.io import EXAMPLES, load_network
from ventnet.optimizer import optimize, size_regulator
from ventnet.reporting import csv_bytes, search_rows


def reproduce(output: Path | None = None):
    segment = solve(load_network(EXAMPLES / "mcpherson_7_2.json"))
    book = load_network(EXAMPLES / "mcpherson_7_5.json")
    r = size_regulator(book, "3", 10.0)
    sized = solve(book.edit("3", regulator_R=r))
    if not segment.valid or not sized.valid:
        raise RuntimeError("Textbook check did not converge to a valid duty")
    req = segment.fan_pressure / segment.fan_flow**2
    print(f"Fig. 7.2 equivalent R = {req:.8f}")
    print(f"Fig. 7.5 added R = {r:.8f}, regulator head = {r * sized.flow('3') ** 2:.5f} Pa")
    reference = [45.95, 20.85, 10.0, 28.30, 45.95, 25.10, 10.85, 18.30, 17.65, 35.95]
    validation = [
        dict(
            edge=k,
            printed=q,
            solved=float(v),
            absolute_error=abs(q - v),
            error_percent=100 * abs(q - v) / q,
        )
        for k, q, v in zip(book.ids, reference, sized.flows, strict=True)
    ]
    print(
        f"Maximum airflow error relative to printed Fig. 7.5 = {max(x['error_percent'] for x in validation):.5f}%"
    )

    mine = load_network(EXAMPLES / "two_face_mine.json")
    stress = ("B1", "B2")
    study = optimize(mine, "A2", stress_edges=stress)
    best = study.best_nominal
    both = study.best
    if best is None or both is None:
        raise RuntimeError("Expected feasible grid points")
    speed_only = min(
        (c for c in study.rows if c.regulator_R == 0 and c.normal.feasible),
        key=lambda c: c.normal.power_kw,
    )
    print(
        f"{len(study.rows)} settings, {sum(c.normal.feasible for c in study.rows)} nominal, {sum(c.feasible for c in study.rows)} feasible in both"
    )
    reference_power = solve(mine).power_kw
    rows = []
    for name, s, r, factor in [
        ("Baseline", 1.0, 0.0, 1.0),
        ("Speed only", speed_only.speed, 0.0, 1.0),
        ("Joint", best.speed, best.regulator_R, 1.0),
        ("Joint under stress", best.speed, best.regulator_R, 1.2),
        ("Both cases", both.speed, both.regulator_R, 1.0),
        ("Both under stress", both.speed, both.regulator_R, 1.2),
    ]:
        net = mine.with_speed(s).edit("A2", regulator_R=r).scaled(stress, factor)
        result = solve(net)
        if not result.valid:
            raise RuntimeError(result.message)
        a, b = result.flow("A1"), result.flow("B1")
        reduction = 100 * (1 - result.power_kw / reference_power)
        print(f"{name:20s} {s:.0%} R={r:.2f}  A={a:.5f}  B={b:.5f}  {result.power_kw:.5f} kW")
        rows.append(
            dict(
                case=name,
                speed=s,
                added_R=r,
                route_B_factor=factor,
                A_m3s=a,
                B_m3s=b,
                A_margin=a - 18,
                B_margin=b - 16,
                fan_m3s=result.fan_flow,
                fan_Pa=result.fan_pressure,
                input_kW=result.power_kw,
                percent_reduction_vs_original=reduction,
                sweeps=result.iterations,
                max_node_m3s=result.history[-1].continuity,
                max_loop_Pa=result.history[-1].pressure,
            )
        )
    if output:
        output.mkdir(parents=True, exist_ok=True)
        for file, data in [
            ("validation.csv", validation),
            ("case_study.csv", rows),
            ("grid.csv", search_rows(study)),
        ]:
            (output / file).write_bytes(csv_bytes(data))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write CSVs to this directory")
    reproduce(parser.parse_args().output)
