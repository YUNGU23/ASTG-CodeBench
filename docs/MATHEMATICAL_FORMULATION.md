# Mathematical Formulation (`v1.0.0-rc1`)

## 1. ASTG Typed Intermediate Representation
A 2D floor-plan precheck instance is represented as an attributed directed multi-graph $\mathcal{G} = (V, E, \alpha_V, \alpha_E)$ (`nx.MultiDiGraph`) paired with exact 2D space polygons $\mathcal{P}(v) \subset \mathbb{R}^2$, fixed obstacle holes $\mathcal{O}(v)$, hinged door kinematics, and non-visual scope metadata $\Sigma = (\text{occupancy}, \text{sprinklered}, \text{sprinkler\_evacs}, \text{zone\_scope}, \text{is\_in\_unit}, \epsilon)$.

## 2. Three Verified 2D Statutory Rule Operators
1. **`IBC_1020.3` (Corridor Bottleneck & Per-Angle Door Swing)**: Computes connected-component circular-disk Minkowski erosion (`buffer(-r, join_style=1)`) binary search verifying continuous entry-to-exit portal connectivity across $(\mathcal{P}(v) \setminus \mathcal{O}(v) \setminus \text{leaf}(\phi))$ for $\phi \in (0^\circ, \phi_{\max}]$, checking $w_{\mathrm{eff}} \ge \max(\theta_{\text{table}}, c \cdot OL)$, mid-swing residual $\ge 0.5\,\theta$, and open projection $\le 7.0''$ (exempting Group R-2 in-unit doors).
2. **`IBC_1006.2.1` & `§1020.5` (Group R-2 Egress & Dead-End)**: Constructs an exact 2D polygon visibility graph over `is_egress=True` portals, start points, and all polygon/obstacle reflex corners (`buffer(1e-7).covers()`), checking $OL \le 20 \land d_{cp} \le 125\text{ ft}$ (sprinklered; `NP` unsprinklered) and dead-end length $\le 50'/20'$.
3. **`A117_DOOR_MANEUVERING` (`zone_scope`-Gated Door Clearances)**: Verifies $90^\circ$ clear opening $\ge 32.0''$ ($31.75''$ for `dwelling_type_B`, no §404 rectangle) and oriented maneuvering-rectangle containment: front-pull $60'' \times (W+18'')$; front-push **$52''$ (`dwelling_type_A`, ICC A117.1-2017 Table 404.2.3.2 new construction)** vs. **$48''$ (`public_common`, 2010 ADA §404.2.4.1)** plus $12''$ latch-side when closer and latch are both present.

## 3. Strong-Kleene ($K_3$) Interval Semantics
For an observation $\hat{x}$ with uncertainty radius $\epsilon \ge 0$ and lower bound $\theta$:
$$\llbracket \hat{x} \ge_\epsilon \theta \rrbracket_{K_3} = \begin{cases}\text{PASS}, & \hat{x} - \epsilon \ge \theta \\ \text{FAIL}, & \hat{x} + \epsilon < \theta \\ \text{INDETERMINATE}, & \text{otherwise or if required scope metadata is }\bot\end{cases}$$
Upper-bound constraints are defined symmetrically. Composite verdicts aggregate under strong-Kleene conjunction ($\text{FAIL} \succ \text{INDETERMINATE} \succ \text{PASS}$) with deterministic clause-level witnesses $W$.
