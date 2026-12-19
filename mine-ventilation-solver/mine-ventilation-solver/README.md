# MineVent

**A Python solver for mine ventilation networks with a Streamlit scenario explorer.**

How much input power can a main fan save if a regulator redistributes air between two working faces? In the included synthetic network, a joint search cuts nominal input from **47.49 to 27.95 kW**. Raising the resistance along one route by 20% then puts a face below its target. A second search finds a setting that meets both cases at **30.98 kW** under nominal conditions.

![Two-face network, ventilation controls, airflow and target margins](assets/dashboard.png)

[Theory](docs/theory.md) · [Numerical verification](docs/validation.md) · [Case study](docs/case_study.md) · [Input format](docs/input.md) · [Results CSVs](docs/results)

## Run locally

Start in the directory containing `app.py`. Python 3.12 is recommended. A clean installation needs internet access for the dependencies. Running the example calculations requires no dataset or API key.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

**macOS or Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m streamlit run app.py
```

Open [localhost:8501](http://localhost:8501) if a tab does not open. Stop the server with Ctrl+C. For the app alone, install `requirements.txt`. On Windows, use `.\.venv\Scripts\python.exe` in place of `python` in the remaining commands unless you activated the environment.

## A three-minute demonstration

1. Open **Two-face mine** and read the starting power, airflow split and target margins. The original example is already saved as the first baseline.
2. Open **Optimise** and click **Evaluate 403 settings**. Leave branches B1 and B2 selected and additional resistance at 20%. The calculation checks each control pair twice.
3. Click **Apply nominal**, return to **Network** and raise **Face B resistance** to 120%. B1 falls to 15.179 m³/s, below its 16 m³/s target. The regulator changes how the two routes share the available pressure.
4. Restore **Face B resistance** to 100%. In **Optimise**, apply the all-case choice. Raise B to 120% again. Both modelled targets are now met. The optimiser always applies its stress percentage on top of the current nominal resistances.
5. Open **Compare** to inspect changes. Use **Diagnostics** for the fan characteristic, loop convergence, junction residuals and power balance. Export a scenario JSON or comparison CSV.
6. Reset and switch to **McPherson · Fig. 7.5**. Open **Diagnostics → Size the selected regulator**. Branch 3, with a target of 10 m³/s, requires approximately 11.39884 Pa·s²/m⁶ of added resistance.

![Nominal and paired-case search results with the feasible grid](assets/optimisation.png)

## Use as a Python library

Run from the project root. No Streamlit session is needed.

```python
from ventnet import solve
from ventnet.io import load_network
from ventnet.optimizer import optimize

mine = load_network("examples/two_face_mine.json")
duty = solve(mine)
if not duty.valid:
    raise RuntimeError(duty.message)

print(f"{duty.flow('A1'):.3f} m³/s at A, {duty.power_kw:.3f} kW input")
study = optimize(mine, "A2", stress_edges=("B1", "B2"), stress_factor=1.20)
if study.best:
    setting = study.best
    print(setting.speed, setting.regulator_R, setting.normal.power_kw)
```

## Verify and reproduce

```bash
python -m pytest -q
python -m ruff check .
python -m scripts.reproduce --output build/results
```

The last command regenerates branch errors, all grid points and a six-row case comparison. Checked-in results live under [docs/results](docs/results). Compare with tolerances because floating-point details can vary by platform. The tests also solve a separate set of junction-pressure and flow equations with SciPy. GitHub Actions runs the test suite on pushes and pull requests.

| Check | Reproduced value |
|---|---:|
| McPherson Figure 7.2 equivalent resistance | 0.54804034 Pa·s²/m⁶ |
| McPherson Figure 7.5 main fan flow after regulator sizing | 45.952735 m³/s |
| Maximum error against the ten rounded Figure 7.5 branch flows | 0.01574% or less |
| Feasible grid settings, nominal | 164 / 403 |
| Feasible grid settings, both cases | 123 / 403 |

## How the code fits together

| Module | Responsibility |
|---|---|
| `models`, `io`, `resistance` | Immutable records, JSON import/export and SI geometry calculations |
| `network`, `loops` | Multigraph, incidence matrix and signed fundamental cycles |
| `fans`, `solver` | Fan law, guarded Hardy Cross sweeps and diagnostics |
| `checks`, `optimizer` | Flow and velocity checks, bracketed regulator sizing, paired grid search |
| `visualization`, `reporting` | SVG diagrams, Plotly charts and CSV output |
| `app.py` | Streamlit controls and scenario state |
| `scripts/reproduce.py` | Headless numerical report generation |

## Deploy

Push this directory's contents to a GitHub repository. Follow the [Community Cloud deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy), select the branch and `app.py`, and choose Python 3.12. Keep `requirements.txt`, `.streamlit/config.toml`, `assets/` and `examples/` in the repository. Verify the examples and exports in a signed-out browser before sharing a demo link. Use synthetic inputs in a public deployment.

## Engineering scope

- Connected, steady, constant-density network. Branches follow the turbulent square law. One forward main fan is supported. A fixed signed natural pressure may be added to each branch.
- Efficiency is constant. The model excludes transients, detailed fan stall behaviour, density feedback, thermal transport and unmodelled leakage. Fan-off mode retains the specified passive resistance.
- Missing airway areas stay unknown. Published examples use assumed fan efficiency for display. Neither the efficiencies nor the synthetic face requirements are measurements.
- **Educational use only.** No field calibration, equipment selection, safety certification or legal compliance assessment has been performed.

The original code is provided under the [MIT licence](LICENSE). McPherson's figures are referenced by number. The book is not bundled.
