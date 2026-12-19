# Engineering model and algorithm

## 1. Reference directions and SI units

Each record declares a positive arrow from `start` to `end`. Negative flow means that air moves in the opposite direction. All junctions, including the surface reference, conserve volume at one assumed density. Choose a single surface junction for two openings at the same reference pressure. Include the real intake and return resistances.

For a turbulent airway of length $L$, perimeter $O$ and area $A$, the Atkinson relationships are

$$
R = k L O / A^3, \qquad v=|q|/A, \qquad h_R=(R+r)q|q|.
$$

The friction factor $k$ is in kg/m³ at the assumed density. Dimensions use metres. Flow uses m³/s, pressure uses Pa and both the airway resistance $R$ and the added regulator resistance $r$ use Pa·s²/m⁶, equivalent to N·s²/m⁸. For the same surface roughness, the density adjustment is $k_2=k_1\rho_2/\rho_1$. Apply it once. Signed pressure loss reverses with flow and dissipated air power remains non-negative.

A fixed natural pressure rise $N$ is positive when it assists the stored arrow. For a simple pair of equal-depth shafts, an approximate driving pressure along the downcast-to-upcast circuit is $gH(\bar\rho_d-\bar\rho_u)$. Enter a chosen head on the corresponding path once. MineVent does not calculate temperature or density profiles.

## 2. Fan law

The rated forward characteristic is $H_1(q)=a+bq+cq^2$. For speed ratio $s>0$ the characteristic becomes

$$
H_s(q)=s^2H_1(q/s)=as^2+bsq+cq^2.
$$

The fan slope is $bs+2cq$ for forward flow. A constant-head source has $b=c=0$. The solver restricts $a>0$ and $b,c\leq0$ for a monotone pressure-drop relation. During iteration only, $q^2$ in the fan polynomial extends to $q|q|$ at negative trial flows. A final negative powered flow, negative fan head or violation of the rated interval for $q/s$ makes the operating point invalid.

Fan air power is $qH_s$ W. Input kW is $qH_s/(1000\eta)$ at constant combined efficiency $\eta$. Setting speed to zero removes all fan head terms. The remaining passive resistance is the specified return resistance. An idle rotor may impose additional drag in a real installation.

## 3. Topology

For $n$ nodes and $m$ branches the incidence matrix $B$ has +1 at an edge's tail and −1 at its head. Continuity requires $Bq=0$. A connected undirected multigraph retains each airway ID, including coincident parallel airways.

A minimum-resistance spanning tree contains $n-1$ edges. Follow each remaining chord in its stored direction, then follow the unique tree path back. This gives $m-n+1$ independent cycles. Each row $u$ of $C$ has entries +1 for traversal along the arrow, −1 against it and zero outside the cycle. The chord columns form an identity matrix. Thus $BC^T=0$ and every circulation $q=C^T x$ is balanced.

A different tree or cycle order can change the sweep count. Branch flows should agree on these monotone examples. A tree without pressure sources has a valid zero-flow solution. A running fan on a bridge has no return path and is rejected.

## 4. Sequential Hardy Cross

With fan and natural pressure counted as rises, the directed net drop is

$$
d_i(q_i)=(R_i+r_i)q_i|q_i|-H_i(q_i)-N_i.
$$

Kirchhoff pressure balance requires $Cd=0$. Linearise one loop residual around its current flow. For a cycle row $u$, the correction is

$$
\Delta=-\frac{u\,d(q)}{\sum_i u_i^2[2(R_i+r_i)|q_i|-H_i'(q_i)]},
\qquad q\leftarrow q+\omega\Delta u^T.
$$

Use updated values immediately in subsequent cycles. The derivative of fixed NVP is zero. The solver collects the curve and resistance terms into the equivalent expression $d_i=A_i q_i|q_i|+B_i q_i-D_i$. These scalar coefficients are distinct from the incidence matrix and cross-sectional area.

For each cycle the initial circulation is $\operatorname{sign}(uD)\sqrt{|uD|/\sum_i u_i^2 A_i}$. It is a seed that ignores coupling and the linear term. Zero net driving pressure starts at rest. A supplied warm start must already conserve volume.

**Guarding the iteration.** Over a directed move of magnitude $t$, the monotone function $q|q|$ changes by at least $t^2/2$ in the direction of the move. The code caps the absolute correction at $\sqrt{2|u\,d|/\sum_i u_i^2 A_i}$ and uses this limit if the slope vanishes. It halves an overshooting correction while the absolute residual increases. All-zero-resistance cycles are excluded. Damping $\omega$ defaults to 1 and can be reduced for difficult networks.

After each full sweep, check maximum node imbalance, loop residual and applied correction. Failure after the sweep cap returns diagnostics without an accepted power value. The signed power error is $-q^T d$ W. It compares the supplied fan and natural air power with $\sum_i(R_i+r_i)|q_i|^3$.

## 5. Other methods and diagnostics

A simultaneous loop Newton iteration would solve a system with Jacobian $C\,\mathrm{diag}(d'_i)C^T$. The independent test instead removes one row of $B$ to set a pressure reference and solves flow and junction pressure equations together with SciPy. See [verification](validation.md).

The plotted system curve uses $H=R_{eq}Q^2$ with $R_{eq}$ inferred from the current duty. This follows from homogeneity for a single fan and fixed quadratic losses. It is suppressed when any branch has a fixed natural source. Convergence plots use a $10^{-12}$ Pa floor to display zeros on a log axis. The reported residual is unmodified.

## 6. Teaching screens

- Flow limits apply to signed supply. Velocity bounds apply to magnitude. A returned flow cannot meet a positive supply requirement. The solver checks each configured limit individually.
- A historical Indian coal example uses the larger of $6N$ and $2.5T$ m³/min at the district last ventilation connection. $N$ is employment on the largest shift and $T$ is daily output in tonnes. Dividing by 60 converts to m³/s. This location can differ from an individual face. See the [Coal Mines Regulations 2017, regulations 153 and 160](https://www.dgms.gov.in/writereaddata/UploadFile/CoalMinesRegulation2017.pdf) and [DGMS technical circular 02 of 2025](https://www.dgms.gov.in/writereaddata/UploadFile/DGMSTechCir2of2025_Ventilation_17042025.pdf) for panel-specific context. Verify the current Gazette, amendments, mine type and local conditions separately.
- A simple dilute, well-mixed teaching estimate is $Q\approx G/(C_t-C_i)$ for gas emission $G$ in m³/s and concentration fractions $C_i<C_t$. The UI converts percentages to fractions. Stratification, irregular emissions and recirculation can invalidate this approximation.
- The calculators are separate from the optimisation constraints. An empirical target or historical rule does not establish compliance. Actual mine design requires current requirements, field measurements and competent review.

## Reading

Malcolm J. McPherson, [Subsurface Ventilation Engineering](https://www.srk.com/en/products/ventilation-textbook), Chapters 5, 7, 8, 9 and 10. Chapter 7 develops the loop correction in equations 7.34–7.36. The implementation here defines the slope as the derivative of net drop, so the derivative of fan rise enters with a minus sign.
