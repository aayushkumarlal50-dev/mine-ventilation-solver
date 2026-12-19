from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest


@pytest.fixture
def app():
    at = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=30).run()
    assert not at.exception and not at.error
    return at


def test_ui_optimization_and_reset(app):
    app.button(key="evaluate").click().run()
    assert not app.exception and not app.error
    app.button(key="apply_1").click().run()
    assert app.slider(key="mv_speed").value == 87
    assert app.number_input(key="mv_reg").value == 0.40
    app.button(key="save").click().run()
    assert app.session_state["mv_baseline"].fan.speed == 0.87
    app.toggle(key="mv_drive").set_value(False).run()
    assert not app.error and not app.exception
    assert app.session_state["mv_baseline"].fan.speed == 0.87
    next(btn for btn in app.button if btn.label == "Reset scenario").click().run()
    assert app.slider(key="mv_speed").value == 100
    assert not app.exception and not app.error


def test_all_models(app):
    for name in (
        "McPherson · Fig. 7.5",
        "Parallel airways",
        "McPherson · Fig. 7.2",
        "Two-face mine",
    ):
        app.selectbox(key="source").select(name).run()
        assert not app.error and not app.exception
        if "7.5" in name:
            assert app.number_input(key="mv_reg").value == 11.4
    assert app.number_input(key="mv_reg").value == 0


def test_sizing_callback(app):
    app.selectbox(key="source").select("McPherson · Fig. 7.5").run()
    next(b for b in app.button if b.label == "Calculate required resistance").click().run()
    next(b for b in app.button if b.label == "Apply calculated resistance").click().run()
    assert app.number_input(key="mv_reg").value == pytest.approx(11.39884, abs=1e-5)
    assert not app.error and not app.exception
