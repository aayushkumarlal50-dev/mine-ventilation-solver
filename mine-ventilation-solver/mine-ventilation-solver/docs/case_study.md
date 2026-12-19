# Two faces, one regulator and one fan

## Decision

Find the grid point with the lowest nominal electrical input while maintaining the signed face supplies. Repeat with the additional requirement that the same speed and regulator must also work when route B has 20% more base resistance. The second selection tests exactly two conditions.

[Scenario JSON](../examples/two_face_mine.json) · [Six comparison rows](results/case_study.csv) · [All 403 grid rows](results/grid.csv)

| Quantity | Synthetic assumption |
|---|---|
| Shared resistances | 0.10 intake and 0.20 return |
| A route | 0.20 + 0.30 + added regulator r |
| B route | 0.40 + 0.60, or 0.48 + 0.72 under stress |
| Directed minimum supplies | A1 ≥ 18 m³/s, B1 ≥ 16 m³/s |
| Fan total pressure, Pa | $1200s^2-0.20Q^2$ |
| Rated flow interval | 0 to 60 m³/s, evaluated at $Q/s$ |
| Combined efficiency | 75% |
| Natural pressure | 0 Pa |
| Search | 31 speeds from 70 to 100% by 1 percentage point, 13 added resistances from 0 to 0.60 by 0.05 |

All resistances use Pa·s²/m⁶. No external dataset is required. The flow targets are exercise inputs, independent of statutory and site-specific measurements.

## Results

| Setting | Speed | Added r | A, m³/s | B, m³/s | Input, kW | Meets both targets |
|---|---:|---:|---:|---:|---:|---|
| Original | 100% | 0 | 24.762 | 17.509 | 47.492 | Yes |
| Speed alone | 92% | 0 | 22.781 | 16.109 | 36.981 | Yes |
| Nominal choice | 84% | 0.30 | 18.065 | 16.158 | 27.948 | Yes |
| Nominal choice with B +20% | 84% | 0.30 | 18.591 | 15.179 | 27.855 | **No** |
| Two-case choice | 87% | 0.40 | 18.015 | 17.090 | 30.977 | Yes |
| Two-case choice with B +20% | 87% | 0.40 | 18.545 | 16.060 | 30.858 | Yes |

The unregulated A route initially carries 6.762 m³/s above its target. Increasing its resistance reduces surplus A flow and permits the fan to slow while B still receives the required quantity. Throttling itself dissipates pressure. The power benefit comes from changing the fan operating point.

The nominal selection reduces electrical input by **41.15%**. Its B flow under stress misses by 0.821 m³/s. Meeting both scenarios costs an additional 3.029 kW of nominal input, leaving a **34.77%** reduction against the original duty. The smallest nominal margin for this second choice is just 0.01495 m³/s on A. A wider uncertainty set or an explicit minimum reserve could change the choice.

There are 164 nominally feasible settings and 123 that satisfy both cases. A speed of 90% with added resistance 0.50 gives A = B = 18 m³/s in the exact nominal calculation. A numerical allowance of 1e−7 in the checked SI unit prevents a tiny negative floating-point margin from rejecting equality. It supplies no engineering reserve. All other selection uses unrounded results. Invalid solver outputs cannot win the search.

## Independent derivation

For these two parallel paths, $R_A=0.5+r$, $R_B=1.0$ or $1.2$ and

$$
R_p=(R_A^{-1/2}+R_B^{-1/2})^{-2}.
$$

Equating the fan head with the network loss gives

$$
Q=s\sqrt{1200/(0.30+0.20+R_p)}, \qquad
Q_i=Q\sqrt{R_p/R_i}, \qquad
P_{kW}=Q(1200s^2-0.20Q^2)/750.
$$

Here 0.30 is the total shared resistance and the separate 0.20 comes from the fan curve. The general solver does not use this special reduction. The tests independently check all 806 calculations.

## Reproduce or extend

Run `python -m scripts.reproduce --output build/results`. Compare [the original grid](results/grid.csv) to the generated one. Start a sensitivity experiment by varying B from 100% to 140% in 5-point steps while holding speed and regulator fixed. Plot the minimum of the two face margins. That curve identifies where the selected setting first fails in the sampled scenarios. It does not demonstrate real-world operating safety.
