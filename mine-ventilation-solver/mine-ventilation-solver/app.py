"""Run with streamlit run app.py. All calculations live in ventnet/."""

from base64 import b64encode
from hashlib import sha256
from html import escape
from pathlib import Path

import pandas as pd
import streamlit as st

from ventnet import Network, solve
from ventnet.checks import check_limits, dilution_quantity, district_quantity
from ventnet.io import EXAMPLES, dumps, loads
from ventnet.optimizer import optimize, size_regulator
from ventnet.reporting import branch_rows, csv_bytes, search_rows
from ventnet.resistance import rectangular_resistance
from ventnet.visualization import (
    GREEN,
    PALETTE,
    RED,
    convergence_figure,
    network_svg,
    operating_figure,
    search_figure,
)

ASSETS = Path(__file__).parent / "assets"
MODELS = {
    "Two-face mine": "two_face_mine.json",
    "Parallel airways": "series_parallel.json",
    "McPherson · Fig. 7.2": "mcpherson_7_2.json",
    "McPherson · Fig. 7.5": "mcpherson_7_5.json",
    "Upload JSON": None,
}
state = st.session_state


def reset():
    for key in list(state):
        if key.startswith("mv_"):
            del state[key]


def reset_edge_inputs():
    for key in (
        "mv_multiplier",
        "mv_nvp",
        "mv_min",
        "mv_enable_min",
        "mv_velocity",
        "mv_vmin",
        "mv_vmax",
    ):
        state.pop(key, None)


def apply_settings(candidate):
    state.mv_drive = True
    state.mv_speed = round(candidate.speed * 100, 6)
    state.mv_reg = float(candidate.regulator_R)


def apply_sizing(value):
    state.mv_reg = float(value)


def save_reference(network):
    state.mv_baseline = network


def heading(text):
    st.html(f'<div class="mv-h">{escape(text)}</div>')


def section(text):
    st.html(f'<div class="mv-cap">{escape(text)}</div>')


def plot(fig):
    st.plotly_chart(
        fig,
        theme=None,
        width="stretch",
        config={"displaylogo": False, "displayModeBar": "hover", "responsive": True},
    )


def table(rows):
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


def load_source():
    data = b64encode((ASSETS / "mark.svg").read_bytes()).decode()
    mark = f'<img width="43" height="43" alt="" src="data:image/svg+xml;base64,{data}">'
    st.html(
        f'<div class="mv-brand">{mark}<div><strong>MineVent</strong><small>Ventilation network solver</small></div></div>'
    )
    section("Network")
    choice = st.selectbox("Network", list(MODELS), key="source", label_visibility="collapsed")
    filename = MODELS[choice]
    if filename:
        data = (EXAMPLES / filename).read_bytes()
    else:
        upload = st.file_uploader("Network JSON", type="json", key="file")
        st.download_button(
            "Download example JSON",
            (EXAMPLES / "two_face_mine.json").read_bytes(),
            file_name="example.json",
            mime="application/json",
        )
        if not upload:
            st.info("Choose a JSON network to start.")
            st.stop()
        data = upload.getvalue()
    token = (choice, sha256(data).hexdigest())
    if state.get("source_token") != token:
        reset()
        state.source_token = token
    return loads(data)


def controls(base: Network):
    if len(base.airways) > 60:
        raise ValueError("For the interactive demo, use at most 60 branches.")
    net = base
    st.caption(
        f"{len(net.nodes)} junctions  ·  {len(net.airways)} branches  ·  {len(net.airways) - len(net.nodes) + 1} loops"
    )
    st.divider()
    if net.fan:
        section("Main fan")
        drive = st.toggle("Fan running", value=bool(net.fan.speed), key="mv_drive")
        speed = st.slider(
            "Rated speed",
            0.0,
            100.0,
            float((net.fan.speed or 1) * 100),
            step=1.0,
            format="%.1f%%",
            disabled=not drive,
            key="mv_speed",
        )
        net = net.with_speed(speed / 100 if drive else 0)
    else:
        st.caption("Natural pressure sources only.")
    st.divider()
    section("Regulator")
    edges = [e.id for e in base.airways if not net.fan or e.id != net.fan.edge]
    reg = None
    if edges:
        default = next(
            (e.id for e in base.airways if e.regulator_R and e.id in edges),
            "A2" if "A2" in edges else edges[0],
        )
        reg = st.selectbox(
            "Controlled branch",
            edges,
            index=edges.index(default),
            key="mv_reg_edge",
            format_func=lambda k: f"{k}  ·  {base.edge(k).start} → {base.edge(k).end}",
            on_change=lambda: state.pop("mv_reg", None),
        )
        r = st.number_input(
            "Added R  (Pa·s²/m⁶)",
            min_value=0.0,
            value=float(base.edge(reg).regulator_R),
            step=0.05,
            format="%.6f",
            key="mv_reg",
        )
        net = net.edit(reg, regulator_R=r)
    if state.source == "Two-face mine":
        multiplier = st.slider("Face B resistance", 50, 200, 100, 5, format="%d%%", key="mv_factor")
        net = net.scaled(("B1", "B2"), multiplier / 100)
    with st.expander("Airway settings"):
        st.caption(
            "Apply a change to one selected branch. All other branches retain their original inputs."
        )
        edge = st.selectbox("Airway", net.ids, key="mv_edit", on_change=reset_edge_inputs)
        e = net.edge(edge)
        factor = st.slider("Base resistance multiplier", 0.1, 3.0, 1.0, 0.05, key="mv_multiplier")
        nvp = st.number_input("Added natural pressure (Pa)", value=0.0, step=10.0, key="mv_nvp")
        net = net.edit(edge, resistance=e.resistance * factor, nvp=e.nvp + nvp)
        if (state.source != "Two-face mine" or edge not in ("A1", "B1")) and st.checkbox(
            "Override minimum supply", key="mv_enable_min"
        ):
            qmin = st.number_input(
                "Signed minimum (m³/s)", min_value=0.0, value=float(e.min_flow or 0), key="mv_min"
            )
            net = net.edit(edge, min_flow=qmin)
        if e.area is not None and st.checkbox("Set velocity bounds", key="mv_velocity"):
            low = st.number_input(
                "Minimum speed (m/s)", 0.0, value=float(e.min_velocity or 0), key="mv_vmin"
            )
            high = st.number_input(
                "Maximum speed (m/s)",
                0.0,
                value=float(e.max_velocity if e.max_velocity is not None else 10),
                key="mv_vmax",
            )
            net = net.edit(edge, min_velocity=low, max_velocity=high)
    if state.source == "Two-face mine":
        with st.expander("Face targets"):
            for k in ("A1", "B1"):
                qmin = st.number_input(
                    f"{net.edge(k).end} (m³/s)",
                    min_value=0.0,
                    value=float(base.edge(k).min_flow),
                    key="mv_target_" + k,
                )
                net = net.edit(k, min_flow=qmin)
    st.button("Reset scenario", on_click=reset, width="stretch", icon=":material/restart_alt:")
    st.download_button(
        "Export scenario",
        dumps(net),
        file_name="scenario.json",
        mime="application/json",
        width="stretch",
        icon=":material/download:",
    )
    st.caption("Steady state · constant density · SI units")
    return net, reg


def summary(result, reference, checks):
    net = result.network
    misses = sum(not c.passed for c in checks)
    label = f"{misses} outside target" if misses else "Converged"
    st.html(f"""<div class="mv-top"><div><div class="mv-cap">Simulation workspace</div>
            <div class="mv-title">{escape(net.name)}</div>
            <div class="mv-sub">Hardy Cross &nbsp; / &nbsp; {result.iterations} sweeps &nbsp; / &nbsp; Max loop residual {result.history[-1].pressure:.2e} Pa</div></div>
            <div class="mv-pill {"bad" if misses else ""}"><span class="mv-dot"></span>{label}</div></div>""")

    def metric(label, value, unit, meta):
        return f'<div class="mv-metric"><div class="mv-sub">{label}</div><div class="num">{value} <span class="unit">{unit}</span></div><div class="mv-small">{meta}</div></div>'

    delta = result.power_kw - reference.power_kw if reference.valid else None
    airflow = "—" if result.fan_flow is None else f"{result.fan_flow:.2f}"
    meta = "No powered fan" if not net.fan else f"{net.fan.speed:.0%} of rated speed"
    passed = f"{len(checks) - misses} / {len(checks)}" if checks else "—"
    metrics = metric("Fan airflow", airflow, "m³/s", meta)
    metrics += metric(
        "Pressure rise",
        f"{result.fan_pressure:,.1f}" if net.fan else "—",
        "Pa",
        "Fan total pressure",
    )
    metrics += metric(
        "Input power",
        f"{result.power_kw:.2f}",
        "kW",
        f"{delta:+.2f} kW vs baseline" if delta is not None else "Baseline unavailable",
    )
    metrics += metric(
        "Targets met",
        passed,
        "",
        ("Check limits" if misses else "All configured limits") if checks else "No targets set",
    )
    st.html(f'<div class="mv-kpis">{metrics}</div>')


def overview(net, result, reference, reg, checks):
    a, b = st.columns([2.15, 1], gap="medium")
    with a, st.container(key="panel_map"):
        left, right = st.columns([1.55, 1], vertical_alignment="center")
        with left:
            heading("Airflow distribution")
        with right:
            choice = (
                st.segmented_control(
                    "Colour by",
                    ["Flow", "Velocity"],
                    default="Flow",
                    label_visibility="collapsed",
                    key="mv_colour",
                )
                or "Flow"
            )
        peak = max(
            float(max(abs(result.flows))),
            float(max(abs(reference.flows))) if reference.valid else 0,
            1e-6,
        )
        # Only the internally generated SVG goes into the frame. Labels are escaped.
        diagram = network_svg(result, color_by=choice, regulator=reg, scale=peak)
        st.iframe(
            "<!doctype html><style>body{margin:0}</style>" + diagram,
            height="content",
            alt="Network schematic with signed flow tooltips",
        )
        scale = 6 if choice == "Velocity" else peak
        unit = "m/s" if choice == "Velocity" else "m³/s"
        bands = "".join(f'<i style="background:{c}"></i>' for c in PALETTE)
        st.html(
            f'<div class="mv-legend"><span>0 {bands} {scale:.1f} {unit}</span><span>↑ Actual direction</span><span><i style="background:#b56a10"></i>Regulator</span><span><i style="background:{RED}"></i>Limit missed</span></div>'
        )
        if choice == "Velocity" and any(e.area is None for e in net.airways):
            st.caption("Grey branches have no supplied area. Velocity is unavailable.")
        st.caption("Width shows flow magnitude. Hover over a branch for signed values.")
    with b, st.container(key="panel_targets"):
        heading("Operating limits")
        if not checks:
            st.caption(
                "No limits in this network. Set a signed minimum in Airway settings to assess a branch."
            )
        for c in checks:
            edge = net.edge(c.edge)
            color = GREEN if c.passed else RED
            scale = max(abs(c.actual), c.limit, 1) * 1.15
            st.html(f"""<div class="mv-check"><div class="mv-row"><strong>{escape(edge.end)} · {escape(c.edge)}</strong><span class="mv-small" style="color:{color}">{"Met" if c.passed else "Below" if not c.upper else "Above"}</span></div>
            <div style="margin-top:6px"><b>{c.actual:.3f}</b> <span class="mv-small">{c.unit}</span></div>
            <div class="mv-track"><span style="width:{max(c.actual, 0) / scale * 100}%;background:{color}"></span><i style="left:{c.limit / scale * 100}%"></i></div>
            <div class="mv-row mv-small"><span>{c.kind} {c.limit:g}</span><span style="color:{color}">{c.margin:+.3f} {c.unit}</span></div></div>""")
        if net.fan:
            st.html(
                f'<div class="mv-sub">Combined efficiency &nbsp; <b>{net.fan.efficiency:.0%}</b></div>'
            )
            if not net.fan.speed:
                st.caption("Fan off. The return retains passive airway loss only.")
        st.button(
            "Save as baseline",
            key="save",
            width="stretch",
            icon=":material/bookmark_add:",
            on_click=save_reference,
            args=(net,),
        )
        if state.get("mv_baseline") == net:
            st.caption("Current settings saved for comparison.")
    with st.container(key="panel_branches"):
        heading("Branch results")
        rows = branch_rows(result)
        table(rows)
        st.download_button(
            "Export branch CSV",
            csv_bytes(rows),
            "branches.csv",
            "text/csv",
            icon=":material/download:",
        )
    if state.source == "McPherson · Fig. 7.5" and net.edge("3").regulator_R == 11.4:
        st.info(
            "The published added resistance of 11.4 gives a slightly rounded duty. Use Diagnostics to size the regulator for 10 m³/s."
        )


def compare(result, ref):
    if not ref.valid:
        st.warning("The original operating point is invalid. Save a valid baseline first.")
        return
    with st.container(key="panel_compare"):
        heading("Baseline vs current")
        st.caption(
            "The original example is the baseline until you save another. Reset restores the original."
        )
        rows = []
        for label, x, y in [
            ("Input (kW)", ref.power_kw, result.power_kw),
            ("Fan pressure (Pa)", ref.fan_pressure, result.fan_pressure),
        ]:
            if x is not None:
                rows.append({"Measurement": label, "Baseline": x, "Current": y, "Change": y - x})
        for e, q0, q in zip(result.network.airways, ref.flows, result.flows):
            rows.append(
                {
                    "Measurement": f"{e.id} · {e.start} → {e.end} (m³/s)",
                    "Baseline": q0,
                    "Current": q,
                    "Change": q - q0,
                }
            )
        if ref.power_kw:
            st.metric(
                "Change in input power", f"{100 * (result.power_kw / ref.power_kw - 1):+.2f}%"
            )
        table(rows)
        st.download_button("Export comparison CSV", csv_bytes(rows), "comparison.csv", "text/csv")
        st.download_button(
            "Export baseline JSON", dumps(ref.network), "baseline.json", "application/json"
        )
        if any(not c.passed for c in check_limits(result)):
            st.warning(
                "At least one target is missed. Lower power alone does not make this an acceptable setting."
            )


def search(net, reg):
    with st.container(key="panel_search"):
        heading("Minimise nominal fan input")
        if not reg or not net.fan or not any(e.min_flow and e.min_flow > 0 for e in net.airways):
            st.info(
                "Optimisation needs a fan, a separate regulator branch and a positive flow target. Add a target in Airway settings."
            )
            return
        st.caption(
            f"Search 70–100% speed and 0–0.60 added R on {reg}. Each trial replaces these two settings. All other inputs stay fixed."
        )
        selectable = [e.id for e in net.airways if e.id != net.fan.edge]
        left, right = st.columns([2, 1])
        with left:
            stress = st.multiselect(
                "Stress-test branches",
                selectable,
                default=["B1", "B2"] if state.source == "Two-face mine" else [],
                key="mv_stress",
            )
        with right:
            change = st.number_input(
                "Additional resistance (%)", 0, 300, 20, 5, key="mv_stress_pct"
            )
        # Exclude swept variables from cache identity. All other edits invalidate the study.
        design = net.with_speed(1.0).edit(reg, regulator_R=0.0)
        signature = (design, reg, tuple(stress), change)
        if st.button("Evaluate 403 settings", type="primary", key="evaluate"):
            with st.spinner("Solving network at every setting…"):
                state.mv_study = (
                    signature,
                    optimize(design, reg, stress_edges=stress, stress_factor=1 + change / 100),
                )
        if "mv_study" not in state or state.mv_study[0] != signature:
            st.caption(
                "Select branches to require feasibility under both nominal and increased resistance. Leave empty for a single case."
            )
            return
        study = state.mv_study[1]
        good = sum(c.normal.feasible for c in study.rows)
        both = sum(c.feasible for c in study.rows)
        failures = sum(
            c.normal.power_kw is None or (c.stress is not None and c.stress.power_kw is None)
            for c in study.rows
        )
        st.write(
            f"{good} nominally feasible · {both} feasible across selected cases · {failures} invalid settings"
        )
        if study.best is None:
            st.warning("No feasible setting on this grid. Inspect target margins and fan limits.")
        else:
            cols = st.columns(2)
            for i, (name, choice) in enumerate(
                [("Nominal minimum", study.best_nominal), ("All selected cases", study.best)]
            ):
                with cols[i]:
                    st.metric(name, f"{choice.normal.power_kw:.3f} kW")
                    st.caption(f"{choice.speed:.0%} speed · added R {choice.regulator_R:.2f}")
                    if not choice.feasible:
                        st.caption("Stress case fails · " + choice.stress.reason)
                    else:
                        st.caption("Meets the selected constraints")
                    st.button(
                        "Apply nominal" if i == 0 else "Apply all-case choice",
                        key=f"apply_{i}",
                        on_click=apply_settings,
                        args=(choice,),
                        width="stretch",
                    )
            if stress:
                with st.expander("Check each margin before applying"):
                    data = []
                    for label, control in (
                        ("Nominal minimum", study.best_nominal),
                        ("All cases", study.best),
                    ):
                        for idx, check in enumerate(control.normal.checks):
                            data.append(
                                {
                                    "Setting": label,
                                    "Constraint": check,
                                    "Nominal margin": control.normal.margins[idx],
                                    "Stress margin": control.stress.margins[idx]
                                    if control.stress.margins
                                    else None,
                                }
                            )
                    table(data)
            plot(search_figure(study))
            st.caption(
                "White cells violate a limit or have no valid solution. The star minimises nominal input among all selected cases. Applying a setting updates speed and regulator only."
            )
        st.download_button(
            "Export full grid", csv_bytes(search_rows(study)), "control_grid.csv", "text/csv"
        )


def diagnostics(net, result, reg):
    a, b = st.columns(2)
    with a, st.container(key="panel_duty"):
        heading("Fan operating point")
        if net.fan and net.fan.speed:
            plot(operating_figure(result))
            if any(e.nvp for e in net.airways):
                st.caption("The system parabola is omitted for nonzero natural pressure.")
        else:
            st.caption("No running fan.")
    with b, st.container(key="panel_conv"):
        heading("Convergence")
        plot(convergence_figure(result))
    with st.container(key="panel_residuals"):
        heading("Balance checks")
        st.write(
            f"Maximum node imbalance {result.history[-1].continuity:.3e} m³/s · Air power residual {result.energy_error_w:.3e} W"
        )
        c, d = st.columns(2)
        with c:
            table(
                [
                    {"Junction": n, "Imbalance (m³/s)": f"{q:.3e}"}
                    for n, q in zip(net.nodes, result.node_residuals)
                ]
            )
        with d:
            if result.loop_residuals.size:
                table(
                    [
                        {"Loop": i, "Residual (Pa)": f"{p:.3e}"}
                        for i, p in enumerate(result.loop_residuals, 1)
                    ]
                )
    if reg:
        with st.expander("Size the selected regulator"):
            target = st.number_input(
                "Desired branch flow (m³/s)", min_value=0.001, value=10.0, key="mv_size"
            )
            if st.button("Calculate required resistance"):
                try:
                    value = size_regulator(net, reg, target)
                    st.success(f"{reg} needs an added R of {value:.8f} Pa·s²/m⁶.")
                    st.button("Apply calculated resistance", on_click=apply_sizing, args=(value,))
                except ValueError as exc:
                    st.warning(str(exc))
    with st.expander("Airway resistance calculator"):
        a, b = st.columns(2)
        w = a.number_input("Width (m)", min_value=0.1, value=4.0)
        height = b.number_input("Height (m)", min_value=0.1, value=3.0)
        length = a.number_input("Length (m)", min_value=0.1, value=500.0)
        k = b.number_input(
            "Atkinson k (kg/m³)", min_value=0.0001, value=0.012, format="%.4f", step=0.001
        )
        st.write(f"Base resistance {rectangular_resistance(k, length, w, height):.7f} Pa·s²/m⁶")
    with st.expander("District quantity and gas dilution examples"):
        st.caption(
            "Independent teaching calculations. The district formula uses CMR 2017 153(2)(a) at the last ventilation connection. Verify current legal and site requirements. Outputs are not applied to face targets."
        )
        a, b = st.columns(2)
        n = a.number_input("Largest shift (workers)", 0, value=100)
        t = b.number_input("Daily output (tonnes)", 0.0, value=600.0)
        st.write(f"District quantity {district_quantity(n, t):.3f} m³/s")
        rate = a.number_input("Gas rate (m³/s)", 0.0, value=0.05, format="%.4f")
        incoming = b.number_input("Inlet concentration (%)", 0.0, 99.0, 0.0, 0.01)
        limit = a.number_input("Design target (%)", 0.001, 99.0, 0.5, 0.01)
        if limit > incoming:
            st.write(
                f"Well-mixed, dilute estimate {dilution_quantity(rate, limit / 100, incoming / 100):.3f} m³/s"
            )
        else:
            st.warning("The target must exceed the inlet concentration.")


def main():
    st.set_page_config(
        page_title="MineVent · Network solver",
        page_icon="⛏",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.html(ASSETS / "style.css")
    try:
        with st.sidebar:
            base = load_source()
            net, reg = controls(base)
        result = solve(net)
        reference = solve(state.get("mv_baseline", base))
        if not result.valid:
            st.error(result.message)
            plot(convergence_figure(result))
            st.info(
                "Change the inputs or reset this scenario. Invalid duty points have no reported power."
            )
            return
        checks = check_limits(result)
        summary(result, reference, checks)
        first, second, third, fourth = st.tabs(["Network", "Compare", "Optimise", "Diagnostics"])
        with first:
            overview(net, result, reference, reg, checks)
        with second:
            compare(result, reference)
        with third:
            search(net, reg)
        with fourth:
            diagnostics(net, result, reg)
    except (ValueError, OverflowError) as exc:
        st.error(f"Check network inputs. {exc}")
    finally:
        st.caption(
            "Educational simulation only. Results depend on model inputs and do not establish mine safety or regulatory compliance."
        )


if __name__ == "__main__":
    main()
