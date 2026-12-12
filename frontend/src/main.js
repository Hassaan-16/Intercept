import {
  comparePolicies,
  fetchPolicies,
  fetchScenarios,
  getTrainingJob,
  runSimulation,
  startTraining,
} from "./api/client.js";
import { SceneManager } from "./scene/SceneManager.js";

const el = (id) => document.getElementById(id);

const scene = new SceneManager(el("scene-container"));

const state = {
  simData: null,
  frameIdx: 0,
  playing: false,
  timer: null,
  speed: 1,
  renderedEventCount: 0,
};

function setStatus(text) {
  el("sim-status").textContent = text;
}

function updateKPIs(metrics, reward = null) {
  if (!metrics) return;
  el("kpi-defence").textContent = `${(metrics.defence_score * 100).toFixed(1)}%`;
  el("kpi-leak").textContent = `${(metrics.leak_rate * 100).toFixed(1)}%`;
  el("kpi-val").textContent = `${(metrics.value_destroyed_pct * 100).toFixed(1)}%`;
  el("kpi-cost").textContent = metrics.interceptor_cost_total.toFixed(1);
  el("kpi-fk").textContent = `${metrics.interceptors_fired} / ${metrics.threats_destroyed}`;
  el("kpi-reward").textContent = reward !== null ? reward.toFixed(1) : "—";
}

function updateLaunchers(launchers) {
  const container = el("launcher-list");
  if (!launchers || launchers.length === 0) {
    container.textContent = "No launchers in scenario";
    return;
  }
  container.innerHTML = launchers
    .map((l) => {
      const pct = l.cap > 0 ? Math.round((l.mag / l.cap) * 100) : 0;
      return `
        <div class="launcher-row">
          <span><strong>${l.id}</strong> ${l.ready ? "RDY" : "RLD"}</span>
          <span>${l.mag}/${l.cap}</span>
          <div class="mag-bar"><div class="mag-fill" style="width:${pct}%"></div></div>
        </div>
      `;
    })
    .join("");
}

function appendEventsUpTo(t) {
  if (!state.simData) return [];
  const logEl = el("event-log");
  const events = state.simData.events || [];
  const fresh = [];
  while (state.renderedEventCount < events.length && events[state.renderedEventCount].time <= t + 0.01) {
    const ev = events[state.renderedEventCount++];
    fresh.push(ev);
    const cls =
      ev.type === "kill" ? "ev-kill" :
      ev.type === "leak" ? "ev-leak" :
      ev.type === "launch" ? "ev-launch" :
      ev.type === "miss" ? "ev-miss" : "";
    const detail = ev.threat_id || ev.target_id || "";
    const line = document.createElement("div");
    line.className = cls;
    line.textContent = `[${ev.time.toFixed(1)}s] ${ev.type.toUpperCase()} ${detail}`;
    logEl.appendChild(line);
  }
  logEl.scrollTop = logEl.scrollHeight;
  return fresh;
}

function showFrame(idx, resetLog = false) {
  if (!state.simData || !state.simData.frames.length) return;
  const clamped = Math.max(0, Math.min(idx, state.simData.frames.length - 1));
  state.frameIdx = clamped;
  const frame = state.simData.frames[clamped];

  if (resetLog) {
    el("event-log").innerHTML = "";
    state.renderedEventCount = 0;
    scene.resetTrails();
  }

  const freshEvents = appendEventsUpTo(frame.t);
  scene.renderFrame(frame, freshEvents);
  updateKPIs(frame.metrics, state.simData.composite_reward);
  updateLaunchers(frame.launchers);

  el("scrubber").value = String(clamped);
  el("time-readout").textContent = `T+${frame.t.toFixed(1)}s`;
}

function stopPlayback() {
  state.playing = false;
  el("play-btn").textContent = "Play";
  if (state.timer) {
    clearInterval(state.timer);
    state.timer = null;
  }
}

function startPlayback() {
  if (!state.simData || state.simData.frames.length === 0) return;
  stopPlayback();
  if (state.frameIdx >= state.simData.frames.length - 1) {
    showFrame(0, true);
  }
  state.playing = true;
  el("play-btn").textContent = "Pause";
  const intervalMs = Math.max(16, Math.round(50 / state.speed));
  state.timer = setInterval(() => {
    if (state.frameIdx >= state.simData.frames.length - 1) {
      stopPlayback();
      return;
    }
    showFrame(state.frameIdx + 1, false);
  }, intervalMs);
}

async function loadMetadata() {
  const [scRes, polRes] = await Promise.all([fetchScenarios(), fetchPolicies()]);
  const scSel = el("scenario-select");
  scSel.innerHTML = scRes.scenarios
    .map((s) => `<option value="${s.filename}">${s.filename} (${s.launchers}L, ${s.duration}s)</option>`)
    .join("");

  const polOptions = polRes.policies
    .map((p) => `<option value="${p.id}">${p.label}</option>`)
    .join("");
  el("policy-select").innerHTML = polOptions;
  el("compare-policy-select").innerHTML = polOptions;
  el("policy-select").value = "greedy_cost_effective";
  el("compare-policy-select").value = "nearest_threat_first";
}

el("run-btn").addEventListener("click", async () => {
  stopPlayback();
  el("run-btn").disabled = true;
  setStatus("RUNNING SIMULATION...");
  try {
    const data = await runSimulation({
      scenario_name: el("scenario-select").value,
      policy: el("policy-select").value,
      objective: el("objective-select").value,
      doctrine: el("doctrine-select").value || null,
      seed: Number(el("seed-input").value) || 42,
      dt: 0.25,
      frame_stride: 4,
    });
    state.simData = data;
    scene.loadScenarioAssets(data.scenario);
    el("scrubber").max = String(Math.max(0, data.frames.length - 1));
    el("scrubber").disabled = false;
    el("play-btn").disabled = false;
    showFrame(0, true);
    setStatus(
      `${data.scenario.name.toUpperCase()} | ${data.policy} | ${data.frames.length} FRAMES`
    );
    startPlayback();
  } catch (err) {
    setStatus(`ERROR: ${err.message}`);
  } finally {
    el("run-btn").disabled = false;
  }
});

el("compare-btn").addEventListener("click", async () => {
  const box = el("compare-output");
  box.classList.remove("hidden");
  box.textContent = "Comparing...";
  try {
    const res = await comparePolicies({
      scenario_name: el("scenario-select").value,
      policy_a: el("policy-select").value,
      policy_b: el("compare-policy-select").value,
      objective: el("objective-select").value,
      seed: Number(el("seed-input").value) || 42,
    });
    const a = res.a;
    const b = res.b;
    box.innerHTML =
      `<div><strong>A:</strong> ${a.policy}<br/>Def ${(a.summary.defence_score * 100).toFixed(1)}% · Cost ${a.summary.interceptor_cost_total.toFixed(1)} · Rew ${a.composite_reward.toFixed(1)}</div>` +
      `<div style="margin-top:6px;"><strong>B:</strong> ${b.policy}<br/>Def ${(b.summary.defence_score * 100).toFixed(1)}% · Cost ${b.summary.interceptor_cost_total.toFixed(1)} · Rew ${b.composite_reward.toFixed(1)}</div>`;
  } catch (err) {
    box.textContent = `Error: ${err.message}`;
  }
});

el("train-btn").addEventListener("click", async () => {
  const statusEl = el("train-status");
  el("train-btn").disabled = true;
  try {
    const job = await startTraining({
      objective: el("train-obj").value,
      episodes: Number(el("train-episodes").value) || 24,
    });
    statusEl.textContent = `Job ${job.job_id.slice(0, 8)} running...`;
    const poll = setInterval(async () => {
      const updated = await getTrainingJob(job.job_id);
      if (updated.status === "completed") {
        clearInterval(poll);
        statusEl.textContent = `Done: ${updated.checkpoint}`;
        el("train-btn").disabled = false;
        await loadMetadata();
      } else if (updated.status === "failed") {
        clearInterval(poll);
        statusEl.textContent = `Failed: ${updated.error}`;
        el("train-btn").disabled = false;
      }
    }, 1500);
  } catch (err) {
    statusEl.textContent = `Error: ${err.message}`;
    el("train-btn").disabled = false;
  }
});

el("play-btn").addEventListener("click", () => {
  if (state.playing) stopPlayback();
  else startPlayback();
});

el("scrubber").addEventListener("input", (e) => {
  stopPlayback();
  showFrame(Number(e.target.value), true);
});

el("speed-select").addEventListener("change", (e) => {
  state.speed = Number(e.target.value) || 1;
  if (state.playing) startPlayback();
});

loadMetadata().catch((err) => setStatus(`API ERROR: ${err.message}`));
