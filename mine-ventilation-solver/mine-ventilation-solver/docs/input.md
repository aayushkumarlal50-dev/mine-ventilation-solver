# Network format, version 1

Start with [two_face_mine.json](../examples/two_face_mine.json). Edit a copy and choose **Upload JSON**. Junctions are inferred from airway endpoints. Each branch has a unique ID, even when two endpoints match those of another branch.

## A complete minimal example

```json
{
  "version": 1,
  "name": "Test circuit",
  "fan": {"edge": "F", "a": 500, "efficiency": 0.8},
  "airways": [
    {"id": "I", "start": "Surface", "end": "Face", "resistance": 0.2, "area": 10},
    {"id": "F", "start": "Face", "end": "Surface", "resistance": 0}
  ],
  "positions": {"Surface": [0, 0], "Face": [1, 0]}
}
```

Expected airflow is 50 m³/s and input is 31.25 kW. This is a test circuit with a lossless ideal source and one resistive branch.

## Fields

| Input | Meaning and units |
|---|---|
| `name` | Required display name |
| `airways` | Non-empty array in the order used by solution vectors |
| `positions` | Optional coordinate map, positive y upwards. Cover every node with distinct points or omit for a deterministic spring layout. Positions have no physical effect. |
| `fan` | Optional single object. Omit for an NVP-only network. |
| `id`, `start`, `end` | Required nonempty strings. Positive flow runs from start to end. |
| `resistance` | Base R in Pa·s²/m⁶. Non-negative. The regulator is additional. |
| `geometry` | Alternative to resistance. Supply an object with `k` in kg/m³, `length` and `perimeter` in m, plus a sibling `area` field. Export converts geometry to resistance. |
| `area` | Optional positive cross-sectional area, m². Required for velocity calculations. |
| `regulator_R` | Added resistance in Pa·s²/m⁶. Defaults to zero. |
| `nvp` | Signed natural pressure rise in Pa along the reference direction. Defaults to zero. |
| `min_flow` | Minimum signed supply, m³/s. Omit on branches without targets. |
| `min_velocity`, `max_velocity` | Optional bounds on speed magnitude in m/s. |

A geometric airway could be written as follows.

```json
{"id":"I","start":"Surface","end":"Face","area":12,
 "geometry":{"k":0.012,"length":500,"perimeter":14}}
```

A fan requires an existing `edge` and positive shutoff pressure `a` in Pa. Optional `b` and `c` are the linear and quadratic coefficients for flow in m³/s. Both default to zero and must be nonpositive. The supported range of `speed` is 0–1. Default speed is 1 and default combined efficiency is 0.75. Supply `q_min` and `q_max` in m³/s at rated speed to restrict valid operating points. An omitted upper limit permits any forward flow with non-negative fan head.

## Modelling and troubleshooting

- Use a common surface reference junction when the openings share pressure. Every running fan needs a closed return path. Dead-end branches without sources or sinks carry zero steady flow.
- Give every loop some physical resistance. Self-loops, disconnected networks, duplicate IDs, duplicate JSON keys and cycles made entirely of ideal branches are rejected.
- Use a single common reference density. Add an NVP source once per intended path. The same source appears in all loops that traverse its branch.
- The sidebar edits one regulator and one additional airway at a time. Changing the selected airway resets its temporary overrides. For several permanent changes, edit the JSON or chain immutable `Network.edit` calls.
- The Face B slider scales the base resistances of B1 and B2. The separate stress selection multiplies the current base resistances again. Neither scales regulator resistance.
- Keep imports under 512 KiB. The JSON loader permits 150 branches and the interactive app permits 60. For dense layouts supply hand-picked coordinates and inspect the branch table for exact values. The diagram is schematic and can have overlapping labels.
- An out-of-range fan, reversed powered duty or iteration cap suppresses input power. Check the pressure source orientation, units, cycle closure and fan range before changing tolerances.
