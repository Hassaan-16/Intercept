# Intercept — WTA-Focused Defensive Missile System

## 1. Vision (Revised)

**Intercept** is a simulated integrated air-and-missile defense system focused on solving the **Weapon-Target Assignment (WTA)** problem using custom machine-learning models. A simplified 3D simulation models incoming threats entering defended airspace while distributed launchers coordinate interceptor launches. The ML model learns *which launcher fires at which threat and when*, optimising across three configurable objectives.

> [!IMPORTANT]
> **Scope boundary:** Only the WTA decision model is learned. Threat assessment is rule-based (pass-through). Intercept guidance uses classical proportional navigation. The entire ML research effort is concentrated on optimal assignment.

---

## 2. Scope Decisions (Locked)

| Dimension | Decision | Future Upgrade Path |
|---|---|---|
| Physics | Point-mass kinematics (pos + vel + accel cap) | Aerodynamic drag, thrust curves |
| Earth model | Flat plane | Spherical coordinates |
| Atmosphere | Ignored | Altitude-dependent density |
| Terrain | Flat ground | Elevation + LOS blocking |
| Threat behaviour | Fixed trajectories (no evasion) | Evasive manoeuvres, countermeasures |
| Simultaneous threats | Up to tens (~10–50) | Hundreds+ |
| ICBM modelling | Terminal re-entry only | Boost + midcourse + terminal |
| Threat value | Static per-type | Per-scenario, dynamic |
| Interceptor types | Single type | Multiple classes |
| Salvo size | Fixed input per engagement | Learned by model |
| Magazine | Finite per launcher + reload delay | — |
| Radar handoff | Perfect (instant, lossless) | Comms delay, data loss |
| Seeker radar | Activates on approach (terminal phase) | — |
| Rendering | Headless for training; 3D for playback | — |
| ML scope | **WTA only** | Threat assessment, guidance |
| ML framework | **PyTorch** | — |
| RL algorithm | **TBD** — see Section 11 | — |
| 3D renderer | **Three.js (browser)** | — |
| Attacker AI | **Scripted scenarios only** | Adversarial RL |
| Deployment | **Web app (FastAPI + Three.js)** | — |
| Data export | **JSON event logs** | Parquet for scale |
| Experiment tracking | **TensorBoard** | W&B / MLflow |

---

## 3. System Architecture

```mermaid
flowchart LR
    subgraph Sim["Simulation Engine (Python, Headless)"]
        Spawn["Threat Spawner"]
        World["World State\n(time-stepped)"]
        Physics["Point-Mass\nKinematics"]
        Radar["Radar Detection\n(range + RCS)"]
        Engage["Engagement\nResolution (Pk)"]
        Score["Scoreboard\n(economics)"]
    end

    subgraph WTA["WTA Decision Engine (PyTorch)"]
        State["State Encoder\n(tracks, inventory,\ngeometry)"]
        Model["WTA Model\n(RL policy network)"]
        CostFn["Cost Function\n(α,β,γ)"]
    end

    subgraph API["Web Backend (FastAPI)"]
        REST["REST API\n/scenarios, /run,\n/train, /replay"]
        WS["WebSocket\n(live sim stream)"]
        TB["TensorBoard\nIntegration"]
    end

    subgraph UI["Web Frontend (Three.js)"]
        Render["3D Scene\n(Three.js)"]
        HUD["Scoreboard\n+ Controls"]
        Dash["Training\nDashboard"]
    end

    Spawn --> World --> Physics
    Physics --> Radar --> State
    State --> Model --> Engage
    CostFn --> Model
    Engage --> Score
    Score --> World
    World --> REST
    REST --> WS --> Render
    Score --> HUD
    TB --> Dash
```

### Data Flow (Per Tick)

```
1. Threat Spawner → inject new threats per scenario timeline
2. Physics step → advance all entities (threats + in-flight interceptors)
3. Radar scan → detect threats within range, build track list
4. State Encoder → flatten tracks + launcher status into WTA input
5. WTA Model → output assignment: [(launcher_id, threat_id, salvo_count), ...]
6. Launch → deduct from magazine, spawn interceptor entities
7. Interceptor fly-out → proportional navigation toward assigned target
8. Terminal seeker → activate on-board radar when within seeker range
9. Engagement resolution → Pk roll per interceptor-threat pair
10. Scoreboard → update kills, leakers, cost, attacker losses
11. Log step → append to replay buffer (for training) and event log (for playback)
```

---

## 4. Domain Model (Simplified)

### 4.1 Threat

```python
@dataclass
class Threat:
    id: str
    threat_type: ThreatType          # ICBM, CRUISE, DRONE, FIGHTER
    position: np.ndarray             # [x, y, z] km
    velocity: np.ndarray             # [vx, vy, vz] m/s
    trajectory: List[Waypoint]       # fixed path (pre-computed)
    value: float                     # strategic value (destroy reward)
    destination: np.ndarray          # target location
    destination_damage_cost: float   # cost if it gets through
    radar_cross_section: float       # m², affects detectability
    alive: bool = True
```

### 4.2 Threat Type Parameters (Static)

| Type | Speed | Altitude | RCS | Value | Damage Cost |
|---|---|---|---|---|---|
| ICBM (terminal) | ~7,000 m/s | 100→0 km | 0.01 m² | 100 | 500 |
| Cruise Missile | ~300 m/s | 0.05–5 km | 0.1 m² | 40 | 200 |
| Drone | ~80 m/s | 0.1–3 km | 0.5 m² | 10 | 50 |
| Fighter Jet | ~600 m/s | 5–15 km | 3.0 m² | 60 | 150 |

> [!NOTE]
> Values are illustrative defaults. All are configurable per scenario YAML.

### 4.3 Defence Assets

```python
@dataclass
class RadarSite:
    id: str
    position: np.ndarray             # [x, y, z] km
    max_range: float                  # km
    detection_probability: float      # base Pd at max range (scales with range/RCS)
    max_tracks: int                   # simultaneous track capacity
    active_tracks: List[str]          # threat IDs currently tracked

@dataclass
class Launcher:
    id: str
    position: np.ndarray             # [x, y, z] km
    magazine_capacity: int           # total interceptors
    magazine_remaining: int          # current inventory
    reload_time: float               # seconds between launches
    last_launch_time: float          # for reload tracking
    engagement_range: float          # max range this launcher can service

@dataclass
class Interceptor:
    id: str
    launcher_id: str
    target_id: str
    position: np.ndarray
    velocity: np.ndarray
    speed: float                     # max speed m/s
    kill_probability: float          # base Pk per shot
    seeker_range: float              # km — on-board radar activation distance
    seeker_active: bool = False
    cost: float = 1.0                # monetary cost
    alive: bool = True
```

### 4.4 Economics

```python
@dataclass
class Scoreboard:
    interceptors_fired: int = 0
    interceptor_cost_total: float = 0.0
    threats_destroyed: int = 0
    threats_leaked: int = 0
    attacker_value_destroyed: float = 0.0
    damage_incurred: float = 0.0

    @property
    def defence_score(self) -> float:
        """Higher is better — fraction of damage prevented."""
        max_damage = self.damage_incurred + self.attacker_value_destroyed  # proxy
        return 1.0 - (self.damage_incurred / max(max_damage, 1e-9))
```

---

## 5. The WTA Problem — Deep Dive

### 5.1 Formal Definition

The **Weapon-Target Assignment (WTA)** problem:

> Given a set of $n$ threats $T = \{t_1, \ldots, t_n\}$ and $m$ launchers $L = \{l_1, \ldots, l_m\}$ with finite inventory, find the assignment $x_{ij} \in \{0, 1, \ldots, s\}$ (number of interceptors from launcher $i$ assigned to threat $j$, bounded by salvo size $s$) that optimises the chosen objective.

**Classical formulation (minimise expected surviving threat value):**

$$\min \sum_{j=1}^{n} V_j \prod_{i=1}^{m} (1 - p_{ij})^{x_{ij}}$$

where:
- $V_j$ = value (or damage cost) of threat $j$
- $p_{ij}$ = single-shot kill probability of launcher $i$ against threat $j$
- $x_{ij}$ = number of interceptors assigned

**Subject to:**
- $\sum_{j=1}^{n} x_{ij} \leq M_i$ (magazine constraint for launcher $i$)
- $x_{ij} = 0$ if threat $j$ is out of range of launcher $i$
- $x_{ij} \leq s$ (salvo size limit per engagement)
- Temporal constraints (reload time, threat time-to-impact)

> [!WARNING]
> This is **NP-hard** for the general case. Exact solutions are feasible for small instances (~10 threats × 5 launchers) but the ML approach aims to generalise and scale, and to incorporate the multi-objective trade-offs that make the classical formulation intractable.

### 5.2 Why ML for WTA?

| Approach | Strengths | Limitations |
|---|---|---|
| **ILP / exact solver** | Provably optimal | Exponential time; single objective; no temporal dynamics |
| **Greedy heuristic** | Fast, interpretable | Suboptimal, especially for multi-objective |
| **Genetic / evolutionary** | Good for multi-objective | Slow per decision; hard to deploy real-time |
| **RL policy network** | Amortised inference (fast at decision time); handles temporal dynamics; naturally multi-objective via reward shaping | Needs many training episodes; no optimality guarantee |

The ML model is trained offline on thousands of simulated scenarios and deployed as a fast inference policy.

### 5.3 State Space (WTA Model Input)

At each decision step, the model observes:

```
State = {
    # Per-threat features (n × F_t)
    threat_positions:      (n, 3)     # x,y,z
    threat_velocities:     (n, 3)     # vx,vy,vz
    threat_types:          (n,)       # one-hot or embedding
    threat_values:         (n,)       # strategic value
    threat_damage_costs:   (n,)       # cost if leaked
    time_to_impact:        (n,)       # estimated seconds to destination
    engaged_by:            (n,)       # how many interceptors already assigned

    # Per-launcher features (m × F_l)
    launcher_positions:    (m, 3)
    magazine_remaining:    (m,)
    reload_ready:          (m,)       # binary: can fire now?
    engagement_ranges:     (m,)

    # Pairwise features (m × n)
    distances:             (m, n)     # launcher-to-threat distances
    in_range:              (m, n)     # binary: can this launcher engage this threat?
    kill_probabilities:    (m, n)     # Pk adjusted for geometry

    # Global
    total_inventory:       scalar
    threats_remaining:     scalar
    time_elapsed:          scalar
}
```

### 5.4 Action Space

The model outputs one of:

**Option A — Full assignment matrix (combinatorial)**
```
Action = x[m][n]   # how many interceptors launcher i fires at threat j
```
- Large action space: $(s+1)^{m \times n}$
- Better suited for evolutionary or attention-based architectures

**Option B — Sequential single assignment (autoregressive)**
```
Action = (launcher_id, threat_id)   # one assignment per step
```
- Repeat until "no more assignments" token or budget exhausted
- Smaller per-step action space: $m \times n + 1$
- Naturally handles variable-size inputs
- **Recommended starting point**

**Option C — Priority vector (indirect)**
```
Action = priority_score[n]   # per-threat priority
```
- A deterministic rule then assigns the top-priority threats to the best-positioned launchers
- Simplest to train; least flexible

### 5.5 Reward / Cost Function

```python
def wta_reward(alpha, beta, gamma, scoreboard, step_metrics):
    """
    Called at end of episode (or per-step with shaping).

    Signs: the model MAXIMISES this reward.
    """
    # Defence: reward for preventing damage
    defence_reward = -alpha * scoreboard.damage_incurred

    # Cost: penalty for interceptors spent
    cost_penalty = -beta * scoreboard.interceptor_cost_total

    # Attacker loss: reward for destroying threat value
    attacker_loss_reward = gamma * scoreboard.attacker_value_destroyed

    return defence_reward + cost_penalty + attacker_loss_reward
```

**Reward shaping options (per-step):**
- **Kill reward:** +γ × threat.value on each confirmed kill
- **Launch penalty:** −β × interceptor.cost on each launch
- **Leak penalty:** −α × threat.damage_cost when a threat reaches its destination
- **Urgency bonus:** small positive reward for engaging high-value threats early
- **Waste penalty:** negative reward for firing at already-dead threats

### 5.6 Engagement Doctrines (Configurable)

| Doctrine | Description | Trade-off |
|---|---|---|
| **Shoot-Look-Shoot (SLS)** | Fire salvo → wait for result → decide if re-engagement needed | Higher Pk per threat; uses time; needs fast BDA |
| **Shoot-Shoot (SS)** | Fire all assigned interceptors without waiting | Faster; wastes ammo on already-killed threats |
| **Preferred Launcher** | Assign closest/best-positioned launcher first | Better Pk; may leave some launchers idle |
| **Distributed** | Spread engagements across launchers | Resilient to launcher loss; may reduce per-engagement Pk |

The doctrine is a **fixed input parameter** per experiment. The WTA model learns the best assignment *within* the chosen doctrine.

### 5.7 Kill Probability Model

```python
def compute_pk(interceptor, threat, distance, seeker_active):
    """
    Simplified Pk model.
    Base Pk modified by range, closing geometry, and threat type.
    """
    base_pk = interceptor.kill_probability

    # Range factor: Pk degrades beyond 70% of max range
    range_ratio = distance / interceptor.max_range
    range_factor = 1.0 if range_ratio < 0.7 else max(0.1, 1.0 - (range_ratio - 0.7) / 0.3)

    # Seeker bonus: +15% Pk when on-board radar is active
    seeker_factor = 1.15 if seeker_active else 1.0

    # Threat difficulty: fast/small targets are harder to hit
    type_factors = {
        ThreatType.ICBM: 0.5,      # very fast, small RCS
        ThreatType.CRUISE: 0.8,     # moderate
        ThreatType.DRONE: 0.95,     # slow, easy to hit
        ThreatType.FIGHTER: 0.7,    # fast, manoeuvrable
    }

    pk = base_pk * range_factor * seeker_factor * type_factors[threat.threat_type]
    return min(pk, 0.99)  # cap at 99%
```

**Salvo Pk (fixed salvo size $s$):**

$$P_{kill} = 1 - (1 - p_k)^s$$

### 5.8 Temporal Dynamics

Unlike the static WTA formulation, the simulation adds **time**:

```mermaid
sequenceDiagram
    participant T as Threats
    participant R as Radar
    participant WTA as WTA Model
    participant L as Launchers
    participant I as Interceptors

    loop Every decision_interval (e.g. 2s)
        T->>R: Threats advance along trajectories
        R->>WTA: Updated track list + time-to-impact
        WTA->>L: Assignment: [(launcher, threat, salvo)]
        L->>I: Launch interceptors (if magazine > 0 & reload ready)
    end

    Note over I,T: Interceptors fly toward targets (proportional nav)
    I->>T: Terminal seeker activates within seeker_range
    I->>T: Engagement resolution (Pk roll)
    alt Hit
        T-->>T: Destroyed — removed from track list
    else Miss
        Note over WTA: Next decision step may re-engage
    end
```

Key temporal factors the WTA model must reason about:
- **Time-to-impact:** urgent threats need faster assignment
- **Interceptor fly-out time:** can the interceptor reach the threat in time?
- **Reload delay:** don't assign a launcher that can't fire yet
- **Shoot-look-shoot windows:** is there time for a second salvo if the first misses?

### 5.9 Heuristic Baselines

These are the benchmarks the ML model must beat:

#### Baseline 1: Nearest-Threat-First
```
Sort threats by distance to nearest launcher.
Assign nearest available launcher to closest threat.
```

#### Baseline 2: Highest-Value-First
```
Sort threats by value (descending).
Assign best-positioned available launcher to highest-value threat.
```

#### Baseline 3: Highest-Damage-First
```
Sort threats by destination_damage_cost (descending).
Assign best-positioned available launcher to highest-damage threat.
```

#### Baseline 4: Most-Urgent-First
```
Sort threats by time_to_impact (ascending).
Assign nearest available launcher to most urgent threat.
```

#### Baseline 5: Greedy Cost-Effective
```
For each (launcher, threat) pair, compute:
    efficiency = threat.value × Pk / interceptor.cost
Sort by efficiency descending.
Assign greedily, respecting magazine constraints.
```

---

## 6. Training Pipeline

```mermaid
flowchart TD
    Config["Experiment Config\n(α,β,γ, doctrine, scenario distribution)"]
    ScenGen["Scenario Generator\n(random threat waves,\nlauncher placements)"]
    Sim["Headless Simulation\n(fast-forward, no rendering)"]
    Buffer["Experience Buffer\n(states, actions, rewards)"]
    Train["WTA Model Training\n(policy gradient / Q-learning)"]
    Eval["Evaluation\n(vs heuristic baselines)"]
    Log["TensorBoard\n(metrics, curves, checkpoints)"]

    Config --> ScenGen
    ScenGen --> Sim
    Sim --> Buffer
    Buffer --> Train
    Train -->|updated weights| Sim
    Train --> Eval
    Eval --> Log
    Eval -->|compare| Baselines["Heuristic Baselines"]

    style Train fill:#4a90d9,color:#fff
    style Eval fill:#7bc67e,color:#fff
```

### Training Details

- **Episode:** one full scenario from first detection to all threats resolved (hit or leaked)
- **Decision frequency:** every `decision_interval` seconds (e.g. 2s)
- **Batch:** multiple episodes before weight update
- **Curriculum learning:** start with simple scenarios (2 threats, 1 launcher), gradually increase complexity

### Evaluation Metrics

| Metric | Formula | Objective Link |
|---|---|---|
| **Leak Rate** | threats_leaked / threats_total | Defence |
| **Damage Prevented (%)** | 1 − damage_incurred / max_possible_damage | Defence |
| **Cost per Kill** | interceptor_cost_total / threats_destroyed | Cost |
| **Interceptors per Kill** | interceptors_fired / threats_destroyed | Cost |
| **Threat Value Destroyed (%)** | value_destroyed / total_threat_value | Attacker Loss |
| **Inventory Efficiency** | threats_destroyed / interceptors_fired | Cost |
| **Composite Score** | α·defence + β·(−cost) + γ·attacker_loss | All |

---

## 7. Multi-Objective Exploration

### Pareto Frontier

By sweeping (α, β, γ) weights, we map the trade-off surface:

```
Experiment grid:
  α ∈ [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
  β ∈ [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
  γ = 1.0 - α - β  (constrained to α+β+γ=1)

For each (α,β,γ):
  Train WTA model → evaluate on test scenarios → record metrics
  Plot: defence_score vs cost vs attacker_loss (3D Pareto)
```

### Research Questions

1. **Does the RL model dominate all heuristics on the Pareto frontier?**
2. **Which (α,β,γ) blend works best for "balanced" defence?**
3. **How sensitive is the optimal policy to threat mix changes?**
4. **Does curriculum learning (easy→hard) outperform random scenario training?**
5. **What is the minimum training budget to consistently beat the best heuristic?**

---

## 8. Scenario System

### Scenario YAML Format

```yaml
name: "mixed_salvo_01"
description: "10 mixed threats vs 3 distributed launchers"
duration: 300  # seconds

defence:
  interceptor:
    speed: 1500        # m/s
    cost: 2.0
    kill_probability: 0.7
    seeker_range: 15   # km
    max_range: 150     # km

  launchers:
    - id: L1
      position: [0, 0, 0]
      magazine: 12
      reload_time: 5
      engagement_range: 150
    - id: L2
      position: [50, 30, 0]
      magazine: 8
      reload_time: 5
      engagement_range: 150
    - id: L3
      position: [-30, 60, 0]
      magazine: 10
      reload_time: 5
      engagement_range: 150

  radars:
    - id: R1
      position: [10, 10, 0]
      max_range: 300
      detection_probability: 0.95
      max_tracks: 20

  salvo_size: 2
  doctrine: "shoot_look_shoot"

threats:
  waves:
    - time: 0
      threats:
        - type: ICBM
          count: 2
          origin: [200, 300, 100]
          destination: [0, 0, 0]
        - type: CRUISE
          count: 3
          origin: [-150, 200, 2]
          destination: [10, 20, 0]
    - time: 30
      threats:
        - type: DRONE
          count: 5
          origin: [100, 250, 1]
          destination: [50, 30, 0]

objective:
  alpha: 0.6
  beta: 0.3
  gamma: 0.1
```

### Scenario Generator (for Training)

```python
def generate_random_scenario(difficulty: str = "medium") -> Scenario:
    """
    Randomise:
    - Number of threats (2–50 based on difficulty)
    - Threat mix (type distribution)
    - Entry directions and timing
    - Launcher positions and magazine sizes
    - Radar placement
    """
```

---

## 9. Technology Stack (Locked)

| Layer | Technology | Role |
|---|---|---|
| **Language (backend)** | Python 3.11+ | Simulation, ML, API |
| **ML Framework** | PyTorch | WTA model, custom loss functions |
| **RL Library** | TBD (see Section 11) | Algorithm implementation |
| **Web Backend** | FastAPI | REST API + WebSocket |
| **Web Frontend** | Three.js + Vite | 3D playback, UI |
| **Numerics** | NumPy / SciPy | Physics, vector math |
| **Config** | YAML + Pydantic | Scenario definitions, API schemas |
| **Data Export** | JSON | Event logs for replay + analysis |
| **Experiment Tracking** | TensorBoard | Loss curves, metrics, model comparison |
| **Testing** | pytest | Backend unit + integration tests |

---

## 10. Project Structure (Revised)

```
Intercept/
├── README.md
├── pyproject.toml
├── requirements.txt
│
├── intercept/                     # Python backend
│   ├── __init__.py
│   │
│   ├── simulation/
│   │   ├── __init__.py
│   │   ├── world.py               # World state, time stepper, main loop
│   │   ├── threats.py             # Threat dataclass, spawner, trajectory
│   │   ├── defence.py             # Radar, Launcher, Interceptor dataclasses
│   │   ├── physics.py             # Point-mass kinematics, proportional nav
│   │   ├── engagement.py          # Pk computation, kill resolution
│   │   ├── scoreboard.py          # Economics tracking
│   │   └── scenario.py            # Scenario loader (YAML) & random generator
│   │
│   ├── wta/
│   │   ├── __init__.py
│   │   ├── state_encoder.py       # World state → model input tensor
│   │   ├── model.py               # WTA neural network (PyTorch, policy + value heads)
│   │   ├── heuristics.py          # 5 baseline heuristics
│   │   ├── cost_functions.py      # Composite loss with (α,β,γ)
│   │   ├── training.py            # Training loop + TensorBoard logging
│   │   └── evaluation.py          # Eval vs baselines, metric computation
│   │
│   ├── api/                        # FastAPI web backend
│   │   ├── __init__.py
│   │   ├── app.py                  # FastAPI app, CORS, lifespan
│   │   ├── routes/
│   │   │   ├── scenarios.py        # CRUD for scenarios
│   │   │   ├── simulation.py       # Run sim, get results
│   │   │   ├── training.py         # Start/stop/monitor training
│   │   │   └── replay.py           # Fetch event logs for 3D playback
│   │   ├── websocket.py            # WebSocket for live sim streaming
│   │   └── schemas.py              # Pydantic request/response models
│   │
│   └── config/
│       ├── defaults.yaml
│       └── scenarios/
│           ├── basic_icbm.yaml
│           ├── cruise_swarm.yaml
│           ├── drone_wave.yaml
│           └── mixed_salvo.yaml
│
├── frontend/                       # Three.js web frontend
│   ├── package.json
│   ├── vite.config.js              # Vite bundler
│   ├── index.html
│   ├── src/
│   │   ├── main.js                 # Entry point
│   │   ├── scene/
│   │   │   ├── SceneManager.js     # Three.js scene, camera, renderer
│   │   │   ├── Terrain.js          # Ground plane, grid
│   │   │   ├── ThreatEntity.js     # Threat 3D models + trails
│   │   │   ├── DefenceEntity.js    # Launcher, radar, interceptor visuals
│   │   │   └── EngagementFX.js     # Hit/miss explosion effects
│   │   ├── ui/
│   │   │   ├── HUD.js              # Scoreboard overlay
│   │   │   ├── Controls.js         # Play/pause, speed, camera
│   │   │   ├── ScenarioPanel.js    # Scenario selection & config
│   │   │   └── TrainingPanel.js    # Training controls + TensorBoard embed
│   │   ├── api/
│   │   │   ├── client.js           # REST API client
│   │   │   └── websocket.js        # WebSocket connection manager
│   │   └── utils/
│   │       ├── constants.js        # Colours, sizes, speeds
│   │       └── math.js             # Coordinate transforms
│   └── public/
│       └── assets/                 # Textures, icons
│
├── scripts/
│   ├── run_server.py               # Launch FastAPI + serve frontend
│   ├── train.py                    # CLI: launch WTA training
│   ├── evaluate.py                 # CLI: evaluate model vs baselines
│   └── sweep.py                    # CLI: Pareto frontier sweep
│
├── experiments/                    # Experiment configs & results
│   ├── configs/
│   └── results/
│
├── models/                         # Saved PyTorch model checkpoints
├── logs/                           # JSON event logs + TensorBoard runs
│
└── tests/
    ├── test_physics.py
    ├── test_engagement.py
    ├── test_wta_heuristics.py
    ├── test_scenario_loader.py
    ├── test_scoreboard.py
    └── test_api.py
```

---

## 11. Development Phases (Revised)

### Phase 1 — Core Simulation (Week 1–2)
- [ ] Data classes: `Threat`, `Launcher`, `Interceptor`, `RadarSite`, `Scoreboard`
- [ ] Point-mass kinematics engine (position += velocity × dt)
- [ ] Fixed trajectory generation (straight-line or waypoint-interpolated)
- [ ] Radar detection (range check + RCS-based Pd)
- [ ] Interceptor proportional navigation (guidance toward assigned target)
- [ ] Seeker radar activation (within `seeker_range` of target)
- [ ] Engagement resolution (Pk roll, salvo Pk formula)
- [ ] Scenario YAML loader + random scenario generator
- [ ] Headless simulation loop with JSON event logging
- [ ] Scoreboard / economics tracking
- [ ] Unit tests for physics, engagement, scenario loading

### Phase 2 — WTA Heuristic Baselines (Week 2)
- [ ] Implement 5 heuristic baselines
- [ ] State encoder (world state → structured input)
- [ ] Evaluation harness: run N scenarios, collect metrics
- [ ] Baseline comparison report (tables + charts)

### Phase 3 — WTA ML Model + Training (Weeks 3–5)
- [ ] Define WTA PyTorch model architecture (policy + value heads)
- [ ] Implement cost functions with (α, β, γ) weighting
- [ ] Training loop (episode collection, reward computation, weight update)
- [ ] TensorBoard logging (loss curves, reward, Pk, leak rate per epoch)
- [ ] Curriculum learning (easy → hard scenarios)
- [ ] Train initial models for each of the 3 objectives
- [ ] Compare ML model vs heuristic baselines

### Phase 4 — Multi-Objective & Research (Weeks 5–7)
- [ ] Pareto sweep over (α, β, γ) grid
- [ ] Sensitivity analysis (threat mix variation)
- [ ] Engagement doctrine comparison (SLS vs SS)
- [ ] Ablation studies (state features, network size)
- [ ] Generate research report

### Phase 5 — Web App + 3D Playback (Weeks 5–7)
- [ ] FastAPI backend: REST endpoints for scenarios, simulation, training, replay
- [ ] WebSocket endpoint for live simulation streaming
- [ ] Three.js frontend: terrain, camera, orbit controls
- [ ] Render launcher/radar positions, threat trajectories, interceptor flights
- [ ] Engagement effects (hit markers, miss trails, explosions)
- [ ] HUD: live scoreboard, threat list, timeline scrubber
- [ ] Scenario configuration panel (select/edit scenarios from browser)
- [ ] Training dashboard (start/stop training, embedded TensorBoard iframe)
- [ ] Replay mode: load JSON event log → animate 3D playback
- [ ] Side-by-side view: heuristic vs ML replay

### Phase 6 — Polish & Documentation (Week 8)
- [ ] CLI interface for train/evaluate/sweep scripts
- [ ] Documentation (README, architecture guide, API docs, experiment guide)
- [ ] Example scenarios + pre-trained model checkpoints
- [ ] Final demo: web app with live sim, training dashboard, 3D replay

---

## 12. Remaining Open Question

> [!NOTE]
> **Resolved decisions:** PyTorch (ML framework), Three.js (renderer), scripted scenarios (attacker AI), FastAPI + Three.js web app (deployment), JSON event logs (data export), TensorBoard (experiment tracking).

### Q2: RL Algorithm (Still Open)

This is the most impactful remaining decision. The choice affects training speed, sample efficiency, and how well the model handles the WTA combinatorial action space.

| Option | Pros | Cons | Best When |
|---|---|---|---|
| **PPO (Proximal Policy Optimization)** | Stable, well-understood; works on discrete + continuous actions; strong PyTorch ecosystem (Stable-Baselines3, TorchRL); good default baseline; trust-region clipping prevents catastrophic updates | Sample-inefficient (on-policy — can't reuse old episodes); needs many parallel envs for speed; hyperparameter-sensitive (clip ratio, epochs) | You want a reliable first algorithm; moderate compute budget; discrete sequential action space |
| **DQN / Double DQN** | Simple to implement; off-policy (replay buffer — reuses old data); well-suited for small discrete action spaces; stable with target network | Struggles with large/combinatorial action spaces; no continuous actions; overestimation bias (mitigated by Double DQN); doesn't scale to $m \times n$ joint actions | Action space is small (e.g. Option C — priority vector); want fast initial experiments |
| **SAC (Soft Actor-Critic)** | Off-policy (sample efficient); entropy regularisation encourages exploration; handles continuous actions well; automatic temperature tuning | Primarily designed for continuous actions — needs adaptation for discrete WTA; more complex implementation; entropy bonus may conflict with deterministic doctrine policies | Action space is continuous (e.g. priority scores); sample efficiency matters more than simplicity |
| **A2C / A3C** | Simple actor-critic; easily parallelisable across CPU cores; low memory footprint | Less stable than PPO; sensitive to learning rate; no trust-region — updates can be too large; generally superseded by PPO | Compute-constrained; want simplest actor-critic; many CPU cores available |
| **MCTS + Neural Net (AlphaZero-style)** | Excellent for combinatorial problems; tree search can guarantee near-optimal solutions; handles large action spaces via pruning; proven on games like Go | Computationally expensive per decision (search at inference time); complex to implement; needs a fast simulator for rollouts; may be overkill for tens of threats | WTA is framed as a combinatorial assignment problem; want strongest possible performance; willing to invest in implementation complexity |
| **Evolutionary / Genetic (NSGA-II)** | Naturally multi-objective (directly finds Pareto front); no gradient required; explores diverse solutions; population-based — resistant to local optima | Very slow convergence (1000s of generations); not suitable for real-time deployment; no temporal reasoning (optimises static assignments); large population memory cost | Multi-objective Pareto exploration is the primary goal; ok with slow training; don't need real-time decisions |

**Recommendation:** Start with **PPO** (stable, well-supported, proven on discrete sequential actions), then try **MCTS + Neural Net** if PPO doesn't outperform heuristics on harder scenarios.

---

## 13. Risk Mitigations (Revised)

| Risk | Impact | Mitigation |
|---|---|---|
| RL doesn't beat heuristics | Core thesis fails | Start with simple scenarios; ensure heuristics are strong; use curriculum learning; try multiple algorithms |
| Action space too large | Training doesn't converge | Use autoregressive (sequential) action space; mask invalid actions |
| Reward signal too sparse | Slow/no learning | Per-step reward shaping (kill bonus, launch penalty, leak penalty) |
| Simulation too slow for training | Not enough episodes | Profile early; vectorise physics; consider parallel envs (VecEnv) |
| Scope creep | Never ship v1 | Strict phases; Models 1 & 3 deferred; no atmosphere/terrain/countermeasures until core WTA works |
| Overfitting to specific scenarios | Model fails on unseen configs | Random scenario generator; held-out test scenarios; domain randomisation |
