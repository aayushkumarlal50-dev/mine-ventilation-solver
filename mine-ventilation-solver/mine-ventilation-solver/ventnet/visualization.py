"""Deterministic network schematic and Plotly charts. All labels are escaped."""

from collections import defaultdict
from html import escape
from math import hypot

import networkx as nx
import numpy as np
import plotly.graph_objects as go

from .checks import check_limits
from .network import build_network
from .optimizer import SearchResult
from .solver import SolverResult

GREEN = "#007760"
INK = "#162e37"
BLUE = "#2565bc"
AMBER = "#b76a11"
RED = "#bc4033"
PALETTE = ("#83bfc1", "#299f9c", "#00796e", "#21599d")


def _layout(net):
    if net.positions:
        pts = {v: (x, y) for v, x, y in net.positions}
    else:
        pts = nx.spring_layout(build_network(net), seed=42, weight=None)
    x, y = np.array(list(pts.values())).T
    return {
        v: (70 + 700 * (u - min(x)) / (np.ptp(x) or 1), 53 + 230 * (max(y) - w) / (np.ptp(y) or 1))
        for v, (u, w) in pts.items()
    }


def _point(path, t):
    """Point plus tangent a fraction of the way down a piecewise linear edge."""
    segments = [(x, y, u - x, v - y, hypot(u - x, v - y)) for (x, y), (u, v) in zip(path, path[1:])]
    distance = t * sum(s[4] for s in segments)
    for x, y, dx, dy, length in segments:
        if length and distance <= length:
            return x + dx * distance / length, y + dy * distance / length, dx / length, dy / length
        distance -= length
    raise ValueError("Coincident junctions in layout")


def _short(name, n=13):
    return escape(name[: n - 1] + "…" if len(name) > n else name)


def network_svg(
    result: SolverResult,
    *,
    color_by: str = "Flow",
    regulator: str | None = None,
    scale: float | None = None,
) -> str:
    """Reusable schematic with native SVG tooltips and actual flow arrows."""
    if not result.valid:
        raise ValueError(result.message)
    net = result.network
    pts = _layout(net)
    groups = defaultdict(list)
    for edge in net.airways:
        groups[frozenset([edge.start, edge.end])].append(edge.id)
    failed = {x.edge for x in check_limits(result) if not x.passed}
    speeds = [abs(q) / e.area if e.area else None for e, q in zip(net.airways, result.flows)]
    peak = scale or max(max(abs(result.flows)), 1e-9)
    values = speeds if color_by == "Velocity" else abs(result.flows)
    color_peak = 6.0 if color_by == "Velocity" else peak
    chunks = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 840 390" width="100%" role="img" aria-label="Ventilation network with signed flows" style="display:block;font-family:Arial,sans-serif">',
        '<defs><pattern id="mv-grid" width="18" height="18" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="0.9" fill="#dce6e6"/></pattern></defs>',
        '<rect width="840" height="390" rx="12" fill="#f8fbfb"/><rect width="840" height="390" rx="12" fill="url(#mv-grid)"/>',
    ]
    labels = []
    for index, (e, q) in enumerate(zip(net.airways, result.flows)):
        x, y = pts[e.start]
        u, v = pts[e.end]
        fan = net.fan and net.fan.edge == e.id
        pair = groups[frozenset([e.start, e.end])]
        length = hypot(u - x, v - y)
        t = 0.5
        if len(pair) > 1:
            offset = (pair.index(e.id) - (len(pair) - 1) / 2) * 85 * (1 if e.start < e.end else -1)
            path = [
                (x, y),
                ((x + u) / 2 + (y - v) * offset / length, (y + v) / 2 + (u - x) * offset / length),
                (u, v),
            ]
        elif fan and abs(u - x) > 400:
            path = [(x, y), (x, 338), (u, 338), (u, v)]
            t = (338 - y + abs(u - x) * 0.5) / (676 - y - v + abs(u - x))
        else:
            path = [(x, y), (u, v)]
        value = values[index]
        color = PALETTE[min(3, int(4 * value / color_peak))] if value is not None else "#8b9da6"
        if e.id in failed:
            color = RED
        stroke = 3 + 6 * min(1, abs(q) / peak)
        points = " ".join(f"{a:.2f},{b:.2f}" for a, b in path)
        speed = "—" if speeds[index] is None else f"{speeds[index]:.2f} m/s"
        title = escape(
            f"{e.id} · {e.start} → {e.end} | {q:+.4f} m³/s | {speed} | R = {e.total_R:g} | loss {result.losses[index]:.2f} Pa"
        )
        chunks.append(
            f'<g><title>{title}</title><polyline points="{points}" fill="none" stroke="{color}" stroke-width="{stroke:.1f}" stroke-linejoin="round"/><polyline points="{points}" fill="none" stroke="transparent" stroke-width="22"/>'
        )
        if abs(q) > 1e-7:
            at = 0.76 if length >= 165 else 0.62
            ax, ay, dx, dy = _point(path, at if q > 0 else 1 - at)
            if q < 0:
                dx, dy = -dx, -dy
            chunks.append(
                f'<path d="M {ax + 9 * dx} {ay + 9 * dy} L {ax - 7 * dx - 9 * dy} {ay - 7 * dy + 9 * dx} L {ax - 7 * dx + 9 * dy} {ay - 7 * dy - 9 * dx} Z" fill="{color}"/>'
            )
        x0, y0, dx, dy = _point(path, t)
        if fan:
            chunks.append(
                f'<g transform="translate({x0} {y0})"><circle r="17" fill="#173642" stroke="white" stroke-width="3"/>'
            )
            for angle in (0, 120, 240):
                chunks.append(
                    f'<path d="M 0 0 Q -9 -4 -4 -11 Q 6 -15 2 -2 Z" fill="white" transform="rotate({angle})"/>'
                )
            chunks.append('<circle r="2" fill="white"/></g>')
        elif e.regulator_R > 0 or regulator == e.id:
            chunks.append(
                f'<g transform="translate({x0} {y0})"><rect x="-10" y="-10" width="20" height="20" rx="4" fill="#b56a10" stroke="white" stroke-width="2"/><path d="M -5 -5 L 5 5 M -5 5 L 5 -5" stroke="white" stroke-width="2"/></g>'
            )
        chunks.append("</g>")
        # Label placement follows the geometric edge, independent of flow direction.
        xlab, ylab = x0, y0 - 23
        if 0.25 < abs(dy) <= 0.82:
            xlab = x0 + (30 if dx * dy > 0 else -30)
            ylab = y0 - 29
        if abs(dy) > 0.82:
            xlab = x0 + 54
            ylab = y0
        if len(pair) > 1 and y0 >= (y + v) / 2:
            ylab = y0 + 22
        if fan:
            xlab, ylab = x0, y0 + 32
        if color_by == "Velocity":
            val = "n/a" if value is None else f"{value:.2f}"
        else:
            val = f"{abs(q):.2f}"
        label = _short(e.id, 6)
        xlab = max(56, min(784, xlab))
        ylab = max(16, min(372, ylab))
        labels.append(
            f'<g transform="translate({xlab} {ylab})"><title>{title}</title><rect x="-49" y="-13" width="98" height="26" rx="6" fill="white" stroke="#d2dfe2"/><text text-anchor="middle" y="5" font-size="14" font-weight="600" fill="{INK}"><tspan fill="#536871" font-size="12">{label}  </tspan>{val}</text></g>'
        )
    chunks.extend(labels)
    for node, (x, y) in pts.items():
        chunks.append(
            f'<g transform="translate({x} {y})"><title>{escape(node)}</title><circle r="10" fill="white" stroke="{INK}" stroke-width="3.5"/><circle r="3.5" fill="{INK}"/><text text-anchor="middle" y="-19" font-size="16" font-weight="700" fill="{INK}" stroke="#f8fbfb" stroke-width="5" paint-order="stroke">{_short(node)}</text></g>'
        )
    return "".join(chunks) + "</svg>"


def _style(fig, x, y, height=330):
    fig.update_layout(
        height=height,
        margin=dict(l=77, r=18, t=20, b=76),
        plot_bgcolor="white",
        paper_bgcolor="white",
        font=dict(family="Arial", color=INK, size=13),
        legend=dict(orientation="h", y=1.03, yanchor="bottom"),
        xaxis_title=x,
        yaxis_title=y,
    )
    fig.update_xaxes(title_standoff=12, automargin=True, gridcolor="#ebf0f1", zeroline=False)
    fig.update_yaxes(title_standoff=12, automargin=True, gridcolor="#ebf0f1", zeroline=False)
    return fig


def operating_figure(result: SolverResult):
    fan = result.network.fan
    if not result.valid or not fan or not fan.speed:
        raise ValueError("A valid powered fan is required")
    duty = result.fan_flow
    upper = fan.q_max * fan.speed if fan.q_max else 1.45 * duty + 1
    x = np.linspace(fan.q_min * fan.speed, upper, 180)
    y = np.array([fan.pressure(q) for q in x])
    fig = go.Figure()
    fig.add_scatter(
        x=x[y >= 0], y=y[y >= 0], name="Fan", mode="lines", line=dict(color=GREEN, width=3)
    )
    # With NVP the network cannot be reduced to a single quadratic through zero.
    if duty > 0 and not any(e.nvp for e in result.network.airways):
        system = result.fan_pressure * (x / duty) ** 2
        mask = system <= max(fan.pressure(0), result.fan_pressure) * 1.35
        fig.add_scatter(
            x=x[mask], y=system[mask], name="System", mode="lines", line=dict(color=BLUE, width=3)
        )
    fig.add_scatter(
        x=[duty],
        y=[result.fan_pressure],
        mode="markers",
        name="Duty point",
        marker=dict(size=13, color=AMBER, line=dict(width=2, color="white")),
    )
    return _style(fig, "Fan flow (m³/s)", "Total pressure (Pa)")


def convergence_figure(result: SolverResult):
    fig = go.Figure()
    fig.add_scatter(
        x=list(range(1, result.iterations + 1)),
        y=[max(s.pressure, 1e-12) for s in result.history],
        mode="lines+markers",
        line=dict(color=GREEN),
        showlegend=False,
    )
    fig.update_yaxes(type="log", tickformat=".0e", nticks=6)
    return _style(fig, "Sweep", "Max loop residual (Pa)")


def search_figure(search: SearchResult):
    x = sorted({round(row.speed * 100, 5) for row in search.rows})
    y = sorted({row.regulator_R for row in search.rows})
    states = {(round(row.speed * 100, 5), row.regulator_R): row for row in search.rows}
    z = [[states[s, r].normal.power_kw if states[s, r].feasible else None for s in x] for r in y]
    fig = go.Figure(
        go.Heatmap(
            x=x,
            y=y,
            z=z,
            colorscale=[[0, GREEN], [0.55, "#9bdaca"], [1, "#fcdda7"]],
            colorbar=dict(title="kW"),
            xgap=1,
            ygap=1,
            hovertemplate="%{x}% · R %{y:.2f}<br>%{z:.3f} kW<extra></extra>",
            hoverongaps=False,
        )
    )
    if search.best:
        cell = search.best
        fig.add_scatter(
            x=[100 * cell.speed],
            y=[cell.regulator_R],
            mode="markers",
            marker=dict(symbol="star", color=INK, size=16, line=dict(color="white", width=1)),
            name="Best feasible point",
            showlegend=False,
        )
    return _style(fig, "Fan speed (%)", "Added R (Pa·s²/m⁶)", 400)
