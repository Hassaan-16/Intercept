/**
 * Structured technical documentation for the "System & ML Guide" view.
 * Explains end-to-end simulation mechanics, objective priority modes,
 * and every ML / heuristic WTA model in full detail.
 */

export const GUIDE_SECTIONS = [
  {
    id: "system-overview",
    title: "How the system works",
    summary: "Time-stepped 3D airspace kinematics, radar detection, proportional navigation, and salvo kill resolution",
  },
  {
    id: "objective-modes",
    title: "Objective modes & priorities",
    summary: "How the composite objective weights (α, β, γ) shift fire-control behaviour across the four modes",
  },
  {
    id: "ml-architecture",
    title: "PyTorch PPO model & state encoder",
    summary: "Inside the 613-feature state representation, action masking, actor-critic network, and PPO curriculum",
  },
  {
    id: "heuristic-models",
    title: "Heuristic baseline models",
    summary: "Exact decision equations, strengths, and trade-offs for all five deterministic WTA baselines",
  },
  {
    id: "doctrines-sites",
    title: "Doctrines & defended site scaling",
    summary: "Shoot-Look-Shoot vs Shoot-Shoot fire discipline and how installation value scales leak damage",
  },
];

export function renderGuideHTML() {
  return `
    <article class="guide-section" id="guide-system-overview">
      <header class="guide-section-header">
        <span class="guide-kicker">01 · Simulation architecture</span>
        <h2>How the defense system works</h2>
        <p class="guide-lead">
          Intercept simulates an integrated air-and-missile defense network over a 3D flat-Earth coordinate frame
          (<code>X = East</code>, <code>Y = North</code>, <code>Z = Altitude</code> in kilometres, velocities in metres per second).
          Physics advances every <code>dt = 0.1s</code> (<code>0.25s</code> in fast web playback), while the Weapon-Target Assignment
          (WTA) decision engine evaluates the battlespace every <code>2.0s</code>.
        </p>
      </header>

      <div class="guide-pipeline">
        <div class="pipeline-step">
          <span class="step-num">1</span>
          <div>
            <h3>Wave spawning &amp; trajectories</h3>
            <p>Incoming threats enter on scheduled wave timestamps. Ballistic re-entry vehicles follow a 3D parabolic arc from high altitude; aerodynamic threats fly constant-altitude vectors toward their assigned site.</p>
          </div>
        </div>
        <div class="pipeline-step">
          <span class="step-num">2</span>
          <div>
            <h3>Radar detection &amp; track capacity</h3>
            <p>Ground radars scan active threats using fourth-root radar cross-section (RCS) range scaling, <code>R_eff = R_max · (RCS)^0.25</code>, with range-degraded detection probability <code>Pd</code> up to each site's simultaneous track limit.</p>
          </div>
        </div>
        <div class="pipeline-step">
          <span class="step-num">3</span>
          <div>
            <h3>WTA decision engine</h3>
            <p>Tracked threats, launcher magazines, reload timers, and pairwise kill probabilities feed into the selected policy (PyTorch PPO network or heuristic baseline) to produce <code>(launcher_id, threat_id)</code> fire orders.</p>
          </div>
        </div>
        <div class="pipeline-step">
          <span class="step-num">4</span>
          <div>
            <h3>Proportional navigation &amp; terminal seeker</h3>
            <p>Launched interceptors steer via 3D Proportional Navigation (<code>N = 4.0</code>, capped at <code>300 m/s²</code> lateral acceleration). Closing within <code>seeker_range</code> activates the missile's on-board radar for a <code>1.15×</code> terminal accuracy bonus.</p>
          </div>
        </div>
        <div class="pipeline-step">
          <span class="step-num">5</span>
          <div>
            <h3>Engagement &amp; economics ledger</h3>
            <p>Within <code>0.5 km</code> proximity, single-shot <code>Pk</code> combines range degradation, seeker lock, and target difficulty into a salvo roll <code>P_kill = 1 − (1 − Pk)^s</code>. Hits credit destroyed threat value; leakers inflict site-scaled damage.</p>
          </div>
        </div>
      </div>

      <div class="guide-table-wrap">
        <h3>Threat classes &amp; baseline parameters</h3>
        <table class="guide-table">
          <thead>
            <tr>
              <th>Threat class</th>
              <th>Speed</th>
              <th>Cruise / entry alt</th>
              <th>Radar cross-section</th>
              <th>Difficulty factor</th>
              <th>Asset value</th>
              <th>Base damage</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td><strong>ICBM (terminal RV)</strong></td>
              <td class="num">7,000 m/s</td>
              <td class="num">100 → 0 km</td>
              <td class="num">0.01 m²</td>
              <td class="num">0.50×</td>
              <td class="num">100</td>
              <td class="num">500</td>
            </tr>
            <tr>
              <td><strong>Fighter jet</strong></td>
              <td class="num">600 m/s</td>
              <td class="num">10.0 km</td>
              <td class="num">3.00 m²</td>
              <td class="num">0.70×</td>
              <td class="num">60</td>
              <td class="num">150</td>
            </tr>
            <tr>
              <td><strong>Cruise missile</strong></td>
              <td class="num">300 m/s</td>
              <td class="num">2.0 km</td>
              <td class="num">0.10 m²</td>
              <td class="num">0.80×</td>
              <td class="num">40</td>
              <td class="num">200</td>
            </tr>
            <tr>
              <td><strong>One-way drone (UAS)</strong></td>
              <td class="num">80 m/s</td>
              <td class="num">1.0 km</td>
              <td class="num">0.50 m²</td>
              <td class="num">0.95×</td>
              <td class="num">10</td>
              <td class="num">50</td>
            </tr>
          </tbody>
        </table>
      </div>
    </article>

    <article class="guide-section" id="guide-objective-modes">
      <header class="guide-section-header">
        <span class="guide-kicker">02 · Multi-objective optimisation</span>
        <h2>What the different modes prioritise</h2>
        <p class="guide-lead">
          Every episode is scored—and every RL checkpoint is trained—against a configurable composite objective combining
          three competing operational goals: preventing ground damage, conserving interceptor expenditure, and maximising
          enemy asset attrition.
        </p>
      </header>

      <div class="formula-card">
        <div class="formula-label">Composite episode reward (maximised by WTA policy)</div>
        <div class="formula-eq">Reward = −α · Damage_Incurred − β · Interceptor_Cost + γ · Attacker_Value_Destroyed</div>
        <p class="formula-note">
          During PPO training, dense per-step deltas (<code>ΔDamage</code>, <code>ΔCost</code>, <code>ΔValue_Destroyed</code> scaled by <code>0.01</code>)
          are delivered at every 2-second decision tick so the critic can attribute delayed impacts to earlier launch choices.
        </p>
      </div>

      <div class="mode-cards-grid">
        <div class="mode-card">
          <div class="mode-card-top">
            <h3>Balanced</h3>
            <span class="mono-tag">α = 0.6 · β = 0.3 · γ = 0.1</span>
          </div>
          <p>
            Default operational posture. Weighs prevented site damage twice as heavily as missile cost while granting a
            modest bonus for destroying high-value airframes. Engages serious threats promptly without emptying magazines
            into low-probability tail chases.
          </p>
          <div class="mode-priority-line"><strong>Prioritises:</strong> High-damage threats to key sites at reasonable shot efficiency</div>
        </div>

        <div class="mode-card">
          <div class="mode-card-top">
            <h3>Maximise defence</h3>
            <span class="mono-tag">α = 1.0 · β = 0.1 · γ = 0.0</span>
          </div>
          <p>
            Zero-leakage posture for protecting critical command centres or population sites. Ammunition cost carries minimal
            penalty (<code>β = 0.1</code>), so the policy fires early and re-engages missed fast movers whenever geometry allows,
            accepting a higher cost-per-kill to suppress ground impacts.
          </p>
          <div class="mode-priority-line"><strong>Prioritises:</strong> Survival of defended sites regardless of interceptor spend</div>
        </div>

        <div class="mode-card">
          <div class="mode-card-top">
            <h3>Minimise cost</h3>
            <span class="mono-tag">α = 0.3 · β = 1.0 · γ = 0.0</span>
          </div>
          <p>
            Austere magazine-preservation posture. Because interceptor cost carries weight <code>1.0</code> against <code>0.3</code> on damage,
            launching an interceptor of cost <code>C</code> is only net-positive when <code>0.3 · Expected_Damage · Pk &gt; C</code>.
            Low-damage drones targeting low-value depots are deliberately withheld if shot geometry is poor.
          </p>
          <div class="mode-priority-line"><strong>Prioritises:</strong> Positive economic exchange ratio and magazine conservation</div>
        </div>

        <div class="mode-card">
          <div class="mode-card-top">
            <h3>Maximise attacker loss</h3>
            <span class="mono-tag">α = 0.2 · β = 0.1 · γ = 1.0</span>
          </div>
          <p>
            Attrition-focused posture. Dominated by <code>γ = 1.0</code> on destroyed enemy asset value (<code>ICBM = 100</code>,
            <code>Fighter = 60</code>, <code>Cruise = 40</code>, <code>Drone = 10</code>). Concentrates fire on high-value platforms
            with solid <code>Pk</code> even when cheaper drones threaten secondary installations.
          </p>
          <div class="mode-priority-line"><strong>Prioritises:</strong> Destroying the highest total strategic value of enemy platforms</div>
        </div>
      </div>
    </article>

    <article class="guide-section" id="guide-ml-architecture">
      <header class="guide-section-header">
        <span class="guide-kicker">03 · Machine learning models</span>
        <h2>How the ML models work in detail</h2>
        <p class="guide-lead">
          Weapon-Target Assignment is NP-hard in its static combinatorial form and harder still under real-time reload delays,
          fly-out travel times, and stochastic hits. Intercept frames dynamic WTA as a masked sequential Markov Decision Process
          solved offline with Proximal Policy Optimization (PPO) in PyTorch.
        </p>
      </header>

      <div class="model-detail-stack">
        <section class="model-box">
          <div class="model-box-head">
            <h3>1. Structured state encoder (<code>StateEncoder</code> — 613 dimensions)</h3>
            <span class="mono-tag">intercept/wta/state_encoder.py</span>
          </div>
          <p>
            At each decision tick, active radar-tracked threats are sorted by time-to-impact (up to <code>N = 20</code> slots) alongside
            up to <code>M = 5</code> launcher slots and normalized into four contiguous float32 blocks plus a boolean validity mask:
          </p>
          <div class="guide-table-wrap">
            <table class="guide-table">
              <thead>
                <tr>
                  <th>Tensor block</th>
                  <th>Shape</th>
                  <th>Dim</th>
                  <th>Encoded features</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td><strong>Per-threat matrix</strong></td>
                  <td class="num">20 × 14</td>
                  <td class="num">280</td>
                  <td>3D position (<code>/300 km</code>), 3D velocity (<code>/7000 m/s</code>), 4-class one-hot type, asset value (<code>/500</code>), site-scaled damage cost (<code>/500</code>), clipped time-to-impact (<code>/300 s</code>), inbound interceptor count (<code>/5</code>)</td>
                </tr>
                <tr>
                  <td><strong>Per-launcher matrix</strong></td>
                  <td class="num">5 × 6</td>
                  <td class="num">30</td>
                  <td>3D position (<code>/300 km</code>), remaining magazine fraction, binary reload-ready flag, normalized engagement range</td>
                </tr>
                <tr>
                  <td><strong>Pairwise geometry &amp; Pk</strong></td>
                  <td class="num">5 × 20 × 3</td>
                  <td class="num">300</td>
                  <td>Normalized launcher-to-threat slant range, binary in-range envelope indicator, expected single-shot terminal <code>Pk</code></td>
                </tr>
                <tr>
                  <td><strong>Global context</strong></td>
                  <td class="num">3</td>
                  <td class="num">3</td>
                  <td>Aggregate remaining inventory ratio, active tracked threat ratio, normalized episode clock</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <section class="model-box">
          <div class="model-box-head">
            <h3>2. Masked actor-critic network (<code>WTAPolicyValueNet</code>)</h3>
            <span class="mono-tag">intercept/wta/model.py</span>
          </div>
          <p>
            A dual-head PyTorch neural network processes the flattened 613-dimensional state vector through a shared trunk of two
            128-unit linear layers with <code>LayerNorm</code>, <code>Tanh</code> non-linearities, and orthogonal weight initialization
            (hidden gain <code>√2</code>, policy head gain <code>0.01</code> for uniform initial exploration, critic gain <code>1.0</code>):
          </p>
          <ul class="guide-list">
            <li><strong>Discrete policy head (<code>101</code> logits):</strong> Outputs scores for every <code>(launcher i, threat j)</code> pair (<code>5 × 20 = 100</code>) plus action index <code>100</code> representing <code>HOLD</code> (fire nothing this tick).</li>
            <li><strong>Hard invalid-action masking:</strong> Any pair where the launcher is empty, reloading, out of range, or locked out by <em>Shoot-Look-Shoot</em> doctrine has its logit set to <code>−10⁹</code> prior to categorical softmax—guaranteeing 100% legal fire commands from episode 1.</li>
            <li><strong>State-value critic head (<code>1</code> scalar):</strong> Estimates expected discounted objective return <code>V(s)</code> to reduce policy-gradient variance.</li>
          </ul>
        </section>

        <section class="model-box">
          <div class="model-box-head">
            <h3>3. PPO training &amp; 3-stage curriculum (<code>train_wta_ppo</code>)</h3>
            <span class="mono-tag">intercept/wta/training.py</span>
          </div>
          <p>
            Models are trained on batches of randomized scenarios using Generalized Advantage Estimation (<code>γ = 0.99</code>,
            <code>λ = 0.95</code>) and PPO's clipped surrogate loss (<code>clip_ratio = 0.2</code>, 4 epochs per batch, Adam <code>lr = 3×10⁻⁴</code>,
            value coefficient <code>0.5</code>, entropy bonus <code>0.01</code>, max gradient norm <code>0.5</code>).
          </p>
          <p>
            To prevent sparse-reward collapse on dense raids, curriculum learning progresses automatically across training episodes:
            <strong>Easy</strong> (first 35%: 2–5 threats, 1–2 launchers) → <strong>Medium</strong> (35–75%: 5–15 threats, 2–3 launchers) →
            <strong>Hard</strong> (final 25%: 15–50 threats, 3–5 launchers, 3 waves).
          </p>
          <div class="checkpoint-chips">
            <span class="mono-tag">PPO: wta_maximise_defence.pt</span>
            <span class="mono-tag">PPO: wta_minimise_cost.pt</span>
            <span class="mono-tag">PPO: wta_maximise_attacker_loss.pt</span>
            <span class="mono-tag">Custom trained checkpoints via UI / CLI</span>
          </div>
        </section>

        <section class="model-box">
          <div class="model-box-head">
            <h3>4. Pass-through tracking &amp; guidance sub-models</h3>
            <span class="mono-tag">Scoped architecture boundaries</span>
          </div>
          <p>
            To isolate research cleanly on the NP-hard assignment problem, sensor track correlation is deterministic rule-based pass-through
            from active radar sites, and midcourse/terminal missile steering uses closed-form 3D Proportional Navigation rather than a separate
            steering neural network. Both interfaces are modular so learned track-priority or RL endgame guidance networks can slot in directly.
          </p>
        </section>
      </div>
    </article>

    <article class="guide-section" id="guide-heuristic-models">
      <header class="guide-section-header">
        <span class="guide-kicker">04 · Benchmark algorithms</span>
        <h2>Heuristic baseline models explained</h2>
        <p class="guide-lead">
          Every trained neural checkpoint is benchmarked on identical random seeds against five classical fire-control heuristics
          plus an unmitigated reference policy. All heuristics obey the same radar tracking, reload, range, and doctrine rules.
        </p>
      </header>

      <div class="mode-cards-grid">
        <div class="mode-card">
          <div class="mode-card-top">
            <h3>Greedy cost-effective</h3>
            <span class="mono-tag">Score = (Value · Pk) / Cost</span>
          </div>
          <p>Evaluates every legal <code>(launcher, threat)</code> pair, ranks pairs by expected value destroyed per unit interceptor cost, and assigns one-to-one greedily. Strongest all-around heuristic on balanced and attrition objectives.</p>
        </div>

        <div class="mode-card">
          <div class="mode-card-top">
            <h3>Highest damage first</h3>
            <span class="mono-tag">Sort by Site_Scaled_Damage ↓</span>
          </div>
          <p>Ranks tracked threats by <code>destination_damage_cost</code>—which incorporates both warhead class and targeted site value (HQ vs Depot)—and pairs each with the ready launcher offering maximum <code>Pk</code>.</p>
        </div>

        <div class="mode-card">
          <div class="mode-card-top">
            <h3>Highest value first</h3>
            <span class="mono-tag">Sort by Threat_Asset_Value ↓</span>
          </div>
          <p>Prioritises expensive enemy platforms (<code>ICBM &gt; Fighter &gt; Cruise &gt; Drone</code>) regardless of which ground installation they target, assigning the highest-<code>Pk</code> ready battery to each.</p>
        </div>

        <div class="mode-card">
          <div class="mode-card-top">
            <h3>Most urgent first</h3>
            <span class="mono-tag">Sort by Time_to_Impact ↑</span>
          </div>
          <p>Computes remaining seconds until impact (<code>Distance_to_Site / Speed</code>) and engages imminent impacts first using the geographically closest ready launcher.</p>
        </div>

        <div class="mode-card">
          <div class="mode-card-top">
            <h3>Nearest threat first</h3>
            <span class="mono-tag">Sort by Min_Slant_Range ↑</span>
          </div>
          <p>engages threats closest to any ready battery first. Maximises short-range <code>Pk</code> and fast intercept turnover, though it can be decoyed by close low-value drones while distant fast movers close in.</p>
        </div>

        <div class="mode-card">
          <div class="mode-card-top">
            <h3>No defence (reference)</h3>
            <span class="mono-tag">Zero launches</span>
          </div>
          <p>Holds all fire across the episode to establish the scenario's unmitigated damage ceiling and baseline leak rate for normalized comparison.</p>
        </div>
      </div>
    </article>

    <article class="guide-section" id="guide-doctrines-sites">
      <header class="guide-section-header">
        <span class="guide-kicker">05 · Fire discipline &amp; asset valuation</span>
        <h2>Doctrines &amp; defended site scaling</h2>
        <p class="guide-lead">
          Engagement outcomes depend heavily on fire-control doctrine and on the strategic hierarchy of the installations being defended.
        </p>
      </header>

      <div class="split-2">
        <div class="model-box">
          <h3>Shoot-Look-Shoot (SLS) vs Shoot-Shoot (SS)</h3>
          <p>
            Under <strong>Shoot-Look-Shoot</strong>, any threat that already has an active interceptor inbound is masked out of new
            assignments until that engagement resolves. SLS cuts ammunition consumption roughly in half on medium raids, but fast
            threats (ICBMs, supersonic fighters) may impact before a second shot can fly if the first misses.
          </p>
          <p>
            Under <strong>Shoot-Shoot</strong>, multiple ready batteries—or successive ticks from reloaded launchers—may stack
            overlapping interceptors onto the same high-priority track, raising cumulative kill probability at higher cost-per-kill.
          </p>
        </div>

        <div class="model-box">
          <h3>Defended site value scaling</h3>
          <p>
            When a threat targets a named installation, its leak penalty scales proportionally around a standard <code>500</code>-point Military Base:
          </p>
          <div class="formula-eq small">Effective_Damage = Base_Threat_Damage × (Site_Value / 500)</div>
          <p>
            Default valuations: <strong>Population Center</strong> (<code>1200</code>), <strong>Headquarters</strong> (<code>1000</code>),
            <strong>Power Plant</strong> (<code>750</code>), <strong>Airstrip</strong> (<code>600</code>), <strong>Military Base</strong> (<code>500</code>),
            and <strong>Supply Depot</strong> (<code>300</code>). Custom scenarios allow arbitrary valuations per site.
          </p>
        </div>
      </div>
    </article>
  `;
}
