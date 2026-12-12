import {
  comparePolicies,
  deleteCustomScenario,
  fetchCatalog,
  fetchPolicies,
  fetchScenarioDetail,
  fetchScenarios,
  getTrainingJob,
  runSimulation,
  saveCustomScenario,
  startTraining,
} from "./api/client.js";
import { SceneManager } from "./scene/SceneManager.js";
import { GUIDE_SECTIONS, renderGuideHTML } from "./ui/guideContent.js";
import { HeroEngagementPlot } from "./ui/heroPlot.js";

const el = (id) => document.getElementById(id);

const scene = new SceneManager(el("scene-container"));

const heroPlot = new HeroEngagementPlot(el("hero-plot-canvas"), {
  prevented: el("hero-stat-prev"),
  cost: el("hero-stat-cost"),
  loss: el("hero-stat-loss"),
  note: el("hero-mode-note"),
});

const DEFAULT_SITE_VALUES = {
  HEADQUARTERS: 1000,
  AIRSTRIP: 600,
  BASE: 500,
  POWER_PLANT: 750,
  DEPOT: 300,
  CITY: 1200,
};

const SITE_TYPE_LABELS = {
  HEADQUARTERS: "Headquarters",
  AIRSTRIP: "Airstrip",
  BASE: "Military Base",
  POWER_PLANT: "Power Plant",
  DEPOT: "Supply Depot",
  CITY: "Population Center",
};

const THREAT_ALTITUDES = {
  ICBM: 100,
  FIGHTER: 10,
  CRUISE: 2,
  DRONE: 1,
};

const BEARING_DEGREES = {
  N: 90,
  NE: 45,
  E: 0,
  SE: 315,
  S: 270,
  SW: 225,
  W: 180,
  NW: 135,
};

const BEARINGS = ["AUTO", "N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const THREAT_TYPES = ["ICBM", "CRUISE", "DRONE", "FIGHTER"];
const LOCAL_SCENARIOS_KEY = "intercept-saved-custom-scenarios-v1";

function createDefaultBuilderState() {
  return {
    sites: [
      { id: "S1", type: "HEADQUARTERS", name: "Central Command HQ", value: 1000, x: 0, y: 0 },
      { id: "S2", type: "AIRSTRIP", name: "Alpha Airstrip", value: 600, x: 35, y: 20 },
      { id: "S3", type: "BASE", name: "West Garrison Base", value: 500, x: -30, y: 25 },
    ],
    attackers: [
      { type: "ICBM", count: 2, target_site: "S1", bearing: "N", distance_km: 230, spawn_time: 0 },
      { type: "CRUISE", count: 4, target_site: "S2", bearing: "NE", distance_km: 130, spawn_time: 0 },
      { type: "DRONE", count: 6, target_site: "AUTO", bearing: "NW", distance_km: 85, spawn_time: 15 },
      { type: "FIGHTER", count: 2, target_site: "S3", bearing: "W", distance_km: 150, spawn_time: 10 },
    ],
    launchers: [
      { id: "L1", x: 0, y: -10, magazine: 12, reload_time: 4, engagement_range: 160 },
      { id: "L2", x: 40, y: 15, magazine: 10, reload_time: 4, engagement_range: 150 },
      { id: "L3", x: -35, y: 20, magazine: 10, reload_time: 4, engagement_range: 150 },
    ],
    radars: [
      { id: "R1", x: 5, y: 10, max_range: 340, detection_probability: 0.96, max_tracks: 30 },
    ],
  };
}

const state = {
  currentView: "landing",
  theme: "default",
  scenarios: [],
  localScenarios: {},
  siteTypeDefaults: { ...DEFAULT_SITE_VALUES },
  simData: null,
  frameIdx: 0,
  playing: false,
  timer: null,
  speed: 1,
  renderedEventCount: 0,
  builderOpen: false,
  consoleInitialized: false,
  builder: createDefaultBuilderState(),
};

function loadLocalScenariosMap() {
  try {
    const raw = localStorage.getItem(LOCAL_SCENARIOS_KEY);
    state.localScenarios = raw ? JSON.parse(raw) : {};
  } catch (_e) {
    state.localScenarios = {};
  }
}

function persistLocalScenariosMap() {
  try {
    localStorage.setItem(LOCAL_SCENARIOS_KEY, JSON.stringify(state.localScenarios));
  } catch (_e) {
    // ignore storage quota errors
  }
}

function slugifyName(name) {
  const cleaned = String(name || "")
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, "_")
    .replace(/^_+|_+$/g, "");
  return cleaned || "custom_scenario";
}

function setStatus(text) {
  el("sim-status").textContent = text;
}

function showBuilderFeedback(msg, isError = false) {
  const box = el("builder-save-feedback");
  if (!box) return;
  box.textContent = msg;
  box.classList.toggle("is-error", isError);
  box.classList.remove("hidden");
}

function hideBuilderFeedback() {
  const box = el("builder-save-feedback");
  if (box) box.classList.add("hidden");
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// ── Global Slim Number Stepper Handler (Simulation Setup + Builder Tables) ──

document.addEventListener("click", (e) => {
  const btn = e.target.closest(".step-btn");
  if (!btn) return;

  let input = null;
  if (btn.dataset.stepTarget) {
    input = el(btn.dataset.stepTarget);
  } else if (btn.parentElement) {
    input = btn.parentElement.querySelector('input[type="number"]');
  }
  if (!input || input.disabled) return;

  const delta = Number(btn.dataset.step ?? btn.dataset.stepDelta ?? input.step ?? 1);
  const stepStr = String(Math.abs(delta));
  const decimals = stepStr.includes(".") ? stepStr.split(".")[1].length : 0;

  let next = (Number(input.value) || 0) + delta;
  if (input.min !== "" && !Number.isNaN(Number(input.min))) {
    next = Math.max(Number(input.min), next);
  }
  if (input.max !== "" && !Number.isNaN(Number(input.max))) {
    next = Math.min(Number(input.max), next);
  }
  input.value = decimals > 0 ? next.toFixed(decimals) : String(Math.round(next));
  input.dispatchEvent(new Event("input", { bubbles: true }));
});

// ── Theme Switcher (Default / Dark [Black & Greens] / Light) ───────────

function setAppTheme(themeName) {
  const valid = ["default", "dark", "light"].includes(themeName) ? themeName : "default";
  state.theme = valid;
  document.documentElement.setAttribute("data-theme", valid);
  try {
    localStorage.setItem("intercept-theme", valid);
  } catch (_e) {
    // ignore
  }

  document.querySelectorAll("[data-theme-pick]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.themePick === valid);
  });

  scene.setTheme(valid);
  heroPlot.setTheme(valid);
}

document.querySelectorAll("[data-theme-pick]").forEach((btn) => {
  btn.addEventListener("click", () => setAppTheme(btn.dataset.themePick));
});

// ── Gliding Navigation & Smooth View Transitions ──────────────────────

const VIEWS = {
  landing: el("view-landing"),
  console: el("view-console"),
  guide: el("view-guide"),
};

function updateNavGlider() {
  const activeTab = document.querySelector(`.nav-tab[data-nav="${state.currentView}"]`);
  const glider = el("nav-glider");
  if (!activeTab || !glider) return;
  const x = activeTab.offsetLeft - 4;
  const scale = activeTab.offsetWidth / 100;
  glider.style.transform = `translate3d(${x}px, 0, 0) scaleX(${scale})`;
}

function navigateTo(viewName, options = {}) {
  if (!VIEWS[viewName]) return;

  if (viewName !== "console" && state.playing) {
    stopPlayback();
  }

  state.currentView = viewName;

  document.querySelectorAll(".nav-tab[data-nav]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.nav === viewName);
  });
  updateNavGlider();

  el("toggle-builder-btn").classList.toggle("hidden", viewName !== "console");

  Object.entries(VIEWS).forEach(([key, node]) => {
    if (key === viewName) {
      node.hidden = false;
      node.classList.remove("active");
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          node.classList.add("active");
        });
      });
    } else {
      node.classList.remove("active");
      node.hidden = true;
    }
  });

  if (viewName === "landing") {
    requestAnimationFrame(() => heroPlot.draw());
  } else if (viewName === "console") {
    requestAnimationFrame(() => {
      scene.resize();
      if (!state.consoleInitialized) {
        state.consoleInitialized = true;
        previewSelectedScenarioStatic();
      }
      if (options.objective) {
        el("objective-select").value = options.objective;
      }
      if (options.openBuilder) {
        setBuilderOpen(true);
      }
      if (options.autoRun) {
        el("run-btn").click();
      }
    });
  } else if (viewName === "guide") {
    if (options.sectionId) {
      requestAnimationFrame(() => {
        const target = document.getElementById(options.sectionId);
        if (target) {
          target.scrollIntoView({ behavior: "smooth", block: "start" });
          setActiveTocLink(options.sectionId);
        }
      });
    }
  }
}

document.querySelectorAll(".nav-tab[data-nav]").forEach((btn) => {
  btn.addEventListener("click", () => navigateTo(btn.dataset.nav));
});

el("brand-home-btn").addEventListener("click", () => navigateTo("landing"));
el("cta-open-console").addEventListener("click", () => navigateTo("console"));
el("cta-open-guide").addEventListener("click", () => navigateTo("guide"));
el("cta-open-builder").addEventListener("click", () =>
  navigateTo("console", { openBuilder: true })
);
el("guide-to-console-btn").addEventListener("click", () => navigateTo("console"));

document.querySelectorAll("[data-goto-guide]").forEach((btn) => {
  btn.addEventListener("click", () =>
    navigateTo("guide", { sectionId: btn.dataset.gotoGuide })
  );
});

document.querySelectorAll("[data-launch-objective]").forEach((btn) => {
  btn.addEventListener("click", () =>
    navigateTo("console", {
      objective: btn.dataset.launchObjective,
      autoRun: true,
    })
  );
});

document.querySelectorAll("[data-hero-mode]").forEach((pill) => {
  pill.addEventListener("click", () => {
    document.querySelectorAll("[data-hero-mode]").forEach((p) => p.classList.remove("active"));
    pill.classList.add("active");
    heroPlot.setMode(pill.dataset.heroMode);
  });
});

window.addEventListener("resize", updateNavGlider);
if (document.fonts && document.fonts.ready) {
  document.fonts.ready.then(() => {
    updateNavGlider();
    heroPlot.draw();
  });
}

// ── System & ML Guide Initialization ──────────────────────────────────

function setActiveTocLink(domId) {
  document.querySelectorAll(".toc-link").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.target === domId);
  });
}

function initGuideView() {
  el("guide-content-root").innerHTML = renderGuideHTML();
  const toc = el("guide-toc");
  toc.innerHTML = GUIDE_SECTIONS.map(
    (sec, idx) =>
      `<button type="button" class="toc-link ${idx === 0 ? "active" : ""}" data-target="guide-${sec.id}">${escapeHtml(sec.title)}</button>`
  ).join("");

  toc.addEventListener("click", (e) => {
    const btn = e.target.closest(".toc-link");
    if (!btn) return;
    const target = document.getElementById(btn.dataset.target);
    if (target) {
      target.scrollIntoView({ behavior: "smooth", block: "start" });
      setActiveTocLink(btn.dataset.target);
    }
  });

  const guideScroller = el("view-guide");
  guideScroller.addEventListener("scroll", () => {
    let current = `guide-${GUIDE_SECTIONS[0].id}`;
    for (const sec of GUIDE_SECTIONS) {
      const node = document.getElementById(`guide-${sec.id}`);
      if (node && node.getBoundingClientRect().top <= 160) {
        current = `guide-${sec.id}`;
      }
    }
    setActiveTocLink(current);
  });
}

// ── 3D Console & Telemetry Logic ──────────────────────────────────────

function updateKPIs(metrics, reward = null) {
  if (!metrics) return;
  el("kpi-defence").textContent = `${(metrics.defence_score * 100).toFixed(1)}%`;
  el("kpi-leak").textContent = `${(metrics.leak_rate * 100).toFixed(1)}%`;
  el("kpi-val").textContent = `${(metrics.value_destroyed_pct * 100).toFixed(1)}%`;
  el("kpi-cost").textContent = metrics.interceptor_cost_total.toFixed(1);
  el("kpi-fk").textContent = `${metrics.interceptors_fired} / ${metrics.threats_destroyed}`;
  el("kpi-reward").textContent = reward !== null ? reward.toFixed(1) : "—";
}

function updateSitesHUD(sites) {
  const container = el("site-list");
  if (!sites || sites.length === 0) {
    container.textContent = "No defended sites defined";
    return;
  }
  container.innerHTML = sites
    .map((s) => {
      const hits = s.hits || 0;
      const badge =
        hits > 0
          ? `<span class="badge-hit">Hit ×${hits}</span>`
          : `<span class="badge-intact">Intact</span>`;
      const rawType = String(s.type || "BASE").toLowerCase().replace(/_/g, " ");
      const niceType = rawType.charAt(0).toUpperCase() + rawType.slice(1);
      return `
        <div class="site-row">
          <div class="site-meta">
            <span class="site-title">${escapeHtml(s.name || s.id)}</span>
            <span class="site-sub">${escapeHtml(niceType)} · Value ${Math.round(s.value ?? 500)}</span>
          </div>
          ${badge}
        </div>
      `;
    })
    .join("");
}

function updateLaunchers(launchers) {
  const container = el("launcher-list");
  if (!launchers || launchers.length === 0) {
    container.textContent = "No launchers in scenario";
    return;
  }
  container.innerHTML = launchers
    .map((l) => {
      const mag = l.mag ?? l.magazine ?? 0;
      const cap = l.cap ?? l.magazine ?? 0;
      const ready = l.ready ?? true;
      const pct = cap > 0 ? Math.round((mag / cap) * 100) : 0;
      const stateText = ready ? "Ready" : "Reload";
      return `
        <div class="launcher-row">
          <span><strong>${escapeHtml(l.id)}</strong> · ${stateText}</span>
          <span class="mono">${mag}/${cap}</span>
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
  while (
    state.renderedEventCount < events.length &&
    events[state.renderedEventCount].time <= t + 0.01
  ) {
    const ev = events[state.renderedEventCount++];
    fresh.push(ev);
    const cls =
      ev.type === "kill" ? "ev-kill" :
      ev.type === "leak" ? "ev-leak" :
      ev.type === "launch" ? "ev-launch" :
      ev.type === "miss" ? "ev-miss" : "";
    const detail = ev.threat_id || ev.target_id || "";
    const siteTag = ev.site_name ? ` → ${ev.site_name}` : "";
    const label = ev.type.charAt(0).toUpperCase() + ev.type.slice(1);
    const line = document.createElement("div");
    line.className = cls;
    line.textContent = `[${ev.time.toFixed(1)}s] ${label} ${detail}${siteTag}`;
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
  updateSitesHUD(frame.sites);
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

function syncDeleteButtonVisibility() {
  const selected = el("scenario-select").value;
  const entry = state.scenarios.find((s) => s.filename === selected);
  el("delete-scenario-btn").classList.toggle("hidden", !(entry && entry.is_custom));
}

// ── Instant 0ms Client-Side 3D Preview Compiler ───────────────────────

function payloadToPreviewScenario(payload) {
  const sites = (payload.sites || []).map((s, idx) => ({
    id: s.id || `S${idx + 1}`,
    name: s.name || `Site ${idx + 1}`,
    type: String(s.type || "BASE").toUpperCase(),
    position: [Number(s.position?.[0]) || 0, Number(s.position?.[1]) || 0, 0],
    value: Number(s.value) >= 0 ? Number(s.value) : 500,
  }));
  const sitesById = Object.fromEntries(sites.map((s) => [s.id, s]));

  const launchers = (payload.launchers || []).map((l, idx) => ({
    id: l.id || `L${idx + 1}`,
    position: [Number(l.position?.[0]) || 0, Number(l.position?.[1]) || 0, 0],
    magazine: Number(l.magazine) || 0,
    reload_time: Number(l.reload_time) ?? 4,
    engagement_range: Number(l.engagement_range) || 150,
  }));

  const radars = (payload.radars || []).map((r, idx) => ({
    id: r.id || `R${idx + 1}`,
    position: [Number(r.position?.[0]) || 0, Number(r.position?.[1]) || 0, 0],
    max_range: Number(r.max_range) || 300,
    detection_probability: Number(r.detection_probability) || 0.95,
    max_tracks: Number(r.max_tracks) || 25,
  }));

  const wavesByTime = new Map();
  (payload.attackers || []).forEach((grp, grpIdx) => {
    const ttype = String(grp.type || "CRUISE").toUpperCase();
    const count = Math.max(0, Number(grp.count) || 0);
    if (count <= 0) return;

    const alt = THREAT_ALTITUDES[ttype] ?? 2;
    const spawnTime = Math.max(0, Number(grp.spawn_time) || 0);
    const targetId = grp.target_site && grp.target_site !== "AUTO" ? grp.target_site : null;

    let targets = [];
    if (targetId && sitesById[targetId]) {
      targets = [{ sid: targetId, pos: sitesById[targetId].position, cnt: count }];
    } else if (sites.length > 0) {
      const sorted = [...sites].sort((a, b) => b.value - a.value);
      const baseN = Math.floor(count / sorted.length);
      const rem = count % sorted.length;
      sorted.forEach((sObj, sIdx) => {
        const cHere = baseN + (sIdx < rem ? 1 : 0);
        if (cHere > 0) targets.push({ sid: sObj.id, pos: sObj.position, cnt: cHere });
      });
    } else if (launchers.length > 0) {
      targets = [{ sid: null, pos: launchers[0].position, cnt: count }];
    } else {
      targets = [{ sid: null, pos: [0, 0, 0], cnt: count }];
    }

    targets.forEach((tgt, subIdx) => {
      const distKm =
        Number(grp.distance_km) ||
        (ttype === "ICBM" ? 240 : ttype === "DRONE" ? 95 : 140);
      const bKey = String(grp.bearing || "AUTO").toUpperCase();
      const deg =
        bKey in BEARING_DEGREES
          ? BEARING_DEGREES[bKey]
          : (grpIdx * 137.5 + subIdx * 55) % 360;
      const rad = (deg * Math.PI) / 180;
      const origin = [
        Math.round((tgt.pos[0] + distKm * Math.cos(rad)) * 10) / 10,
        Math.round((tgt.pos[1] + distKm * Math.sin(rad)) * 10) / 10,
        alt,
      ];
      if (!wavesByTime.has(spawnTime)) wavesByTime.set(spawnTime, []);
      wavesByTime.get(spawnTime).push({
        type: ttype,
        count: tgt.cnt,
        origin,
        destination: tgt.pos,
        target_site: tgt.sid || undefined,
      });
    });
  });

  const waves = [...wavesByTime.entries()]
    .sort((a, b) => a[0] - b[0])
    .map(([time, threats]) => ({ time, threats }));

  return {
    name: payload.name,
    duration: payload.duration,
    salvo_size: payload.salvo_size,
    doctrine: payload.doctrine,
    interceptor_config: payload.interceptor,
    sites,
    launchers,
    radars,
    waves,
  };
}

async function previewSelectedScenarioStatic() {
  const selected = el("scenario-select").value;
  if (!selected || state.builderOpen) return;

  if (state.localScenarios[selected]) {
    const compiled = payloadToPreviewScenario(state.localScenarios[selected]);
    scene.loadScenarioAssets(compiled, { showWaveVectors: true });
    updateSitesHUD(compiled.sites.map((s) => ({ ...s, hits: 0 })));
    updateLaunchers(compiled.launchers);
    return;
  }

  try {
    const detail = await fetchScenarioDetail(selected);
    scene.loadScenarioAssets(detail, { showWaveVectors: true });
    updateSitesHUD((detail.sites || []).map((s) => ({ ...s, hits: 0 })));
    updateLaunchers(detail.launchers || []);
  } catch (_err) {
    // non-fatal
  }
}

async function loadMetadata(selectFilename = null) {
  loadLocalScenariosMap();

  const [catRes, scRes, polRes] = await Promise.all([
    fetchCatalog().catch(() => null),
    fetchScenarios(),
    fetchPolicies(),
  ]);

  if (catRes && Array.isArray(catRes.site_types)) {
    for (const st of catRes.site_types) {
      state.siteTypeDefaults[st.type] = st.default_value;
    }
  }

  const serverList = (scRes.scenarios || []).map((s) => ({
    ...s,
    is_custom: Boolean(s.is_custom) || !["basic_icbm.yaml", "cruise_swarm.yaml", "drone_wave.yaml", "mixed_salvo.yaml"].includes(s.filename),
  }));
  const serverFilenames = new Set(serverList.map((s) => s.filename));

  // Merge any locally saved custom scenarios not yet written to disk
  for (const [fname, payload] of Object.entries(state.localScenarios)) {
    if (!serverFilenames.has(fname)) {
      const totalT = (payload.attackers || []).reduce((a, g) => a + (Number(g.count) || 0), 0);
      serverList.push({
        filename: fname,
        name: payload.name || fname,
        duration: payload.duration || 300,
        launchers: (payload.launchers || []).length,
        radars: (payload.radars || []).length,
        threats: totalT,
        is_custom: true,
        is_local_only: true,
      });
    }
  }

  state.scenarios = serverList;
  const scSel = el("scenario-select");
  const prevVal = selectFilename || scSel.value;
  scSel.innerHTML = state.scenarios
    .map((s) => {
      const customBadge = s.is_custom ? " [Custom]" : "";
      const tTag = s.threats !== undefined ? `, ${s.threats}T` : "";
      return `<option value="${escapeHtml(s.filename)}">${escapeHtml(s.filename)}${customBadge} (${s.launchers}L${tTag})</option>`;
    })
    .join("");

  if (prevVal && state.scenarios.some((s) => s.filename === prevVal)) {
    scSel.value = prevVal;
  }
  syncDeleteButtonVisibility();

  const curPol = el("policy-select").value || "greedy_cost_effective";
  const curCmp = el("compare-policy-select").value || "nearest_threat_first";
  const polOptions = polRes.policies
    .map((p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.label)}</option>`)
    .join("");
  el("policy-select").innerHTML = polOptions;
  el("compare-policy-select").innerHTML = polOptions;
  if (polRes.policies.some((p) => p.id === curPol)) el("policy-select").value = curPol;
  if (polRes.policies.some((p) => p.id === curCmp)) el("compare-policy-select").value = curCmp;

  setStatus(`Ready · ${state.scenarios.length} scenarios, ${polRes.policies.length} policies`);
}

function playSimResult(data) {
  state.simData = data;
  scene.loadScenarioAssets(data.scenario, { showWaveVectors: false });
  el("scrubber").max = String(Math.max(0, data.frames.length - 1));
  el("scrubber").disabled = false;
  el("play-btn").disabled = false;
  showFrame(0, true);
  setStatus(`${data.scenario.name} · ${data.policy} · ${data.frames.length} frames`);
  startPlayback();
}

// ── Tabular Custom Scenario Builder Logic ─────────────────────────────

function numStepperHTML(role, idx, val, { step = 1, min = "", max = "", title = "" } = {}) {
  const minAttr = min !== "" ? `min="${min}"` : "";
  const maxAttr = max !== "" ? `max="${max}"` : "";
  return `
    <div class="num-stepper" title="${escapeHtml(title)}">
      <button type="button" class="step-btn" data-step-delta="${-step}" tabindex="-1" aria-label="Decrease">−</button>
      <input type="number" data-role="${role}" data-idx="${idx}" value="${val}" step="${step}" ${minAttr} ${maxAttr} />
      <button type="button" class="step-btn" data-step-delta="${step}" tabindex="-1" aria-label="Increase">+</button>
    </div>
  `;
}

function collectBuilderPayload() {
  const maxRange = Math.max(20, Number(el("b-ic-range").value) || 160);
  return {
    name: (el("b-name").value || "custom_scenario").trim(),
    description: `Custom scenario (${state.builder.sites.length} sites, ${state.builder.launchers.length} launchers)`,
    duration: Math.max(10, Number(el("b-duration").value) || 300),
    salvo_size: Math.max(1, Math.min(5, Number(el("b-salvo").value) || 2)),
    doctrine: el("b-doctrine").value || "shoot_look_shoot",
    interceptor: {
      speed: Math.max(50, Number(el("b-ic-speed").value) || 1800),
      cost: Math.max(0, Number(el("b-ic-cost").value) ?? 2.0),
      kill_probability: Math.max(0.05, Math.min(0.99, Number(el("b-ic-pk").value) || 0.75)),
      seeker_range: 15.0,
      max_range: maxRange,
    },
    sites: state.builder.sites.map((s, idx) => ({
      id: s.id || `S${idx + 1}`,
      name: s.name || `${s.type} S${idx + 1}`,
      type: s.type || "BASE",
      position: [Number(s.x) || 0, Number(s.y) || 0, 0],
      value: Number(s.value) >= 0 ? Number(s.value) : (state.siteTypeDefaults[s.type] ?? 500),
    })),
    launchers: state.builder.launchers.map((l, idx) => ({
      id: l.id || `L${idx + 1}`,
      position: [Number(l.x) || 0, Number(l.y) || 0, 0],
      magazine: Math.max(0, Number(l.magazine) || 0),
      reload_time: Math.max(0, Number(l.reload_time) ?? 4),
      engagement_range: Math.max(10, Number(l.engagement_range) || 150),
    })),
    radars: state.builder.radars.map((r, idx) => ({
      id: r.id || `R${idx + 1}`,
      position: [Number(r.x) || 0, Number(r.y) || 0, 0],
      max_range: Math.max(20, Number(r.max_range) || 300),
      detection_probability: Math.max(0.05, Math.min(1, Number(r.detection_probability) || 0.95)),
      max_tracks: Math.max(1, Number(r.max_tracks) || 25),
    })),
    attackers: state.builder.attackers
      .filter((a) => (Number(a.count) || 0) > 0)
      .map((a) => ({
        type: a.type,
        count: Math.max(0, Number(a.count) || 0),
        target_site: a.target_site || "AUTO",
        bearing: a.bearing || "AUTO",
        distance_km: Math.max(10, Number(a.distance_km) || 140),
        spawn_time: Math.max(0, Number(a.spawn_time) || 0),
      })),
    overwrite: true,
  };
}

function syncBuilderTo3DInstant() {
  const totalAttackers = state.builder.attackers.reduce(
    (acc, a) => acc + (Number(a.count) || 0),
    0
  );
  const totalValue = state.builder.sites.reduce(
    (acc, s) => acc + (Number(s.value) || 0),
    0
  );
  el("builder-summary-note").textContent =
    `${state.builder.sites.length} sites (val ${totalValue}) · ${totalAttackers} attackers · ${state.builder.launchers.length} launchers · ${state.builder.radars.length} radars`;

  if (!state.builderOpen) return;
  stopPlayback();

  const compiled = payloadToPreviewScenario(collectBuilderPayload());
  scene.loadScenarioAssets(compiled, { showWaveVectors: true });
  updateSitesHUD(compiled.sites.map((s) => ({ ...s, hits: 0 })));
  updateLaunchers(compiled.launchers);
}

function startMapPick(description, onPicked) {
  const banner = el("map-pick-banner");
  el("map-pick-label").textContent = `Click anywhere on the 3D grid to place ${description}`;
  banner.classList.remove("hidden");
  scene.enableMapPick((simPos) => {
    banner.classList.add("hidden");
    onPicked(simPos[0], simPos[1]);
    renderBuilderLists();
    syncBuilderTo3DInstant();
  });
}

function renderBuilderSites() {
  const tbody = el("builder-sites-list");
  const typeOptions = Object.keys(SITE_TYPE_LABELS);
  tbody.innerHTML = state.builder.sites
    .map((s, idx) => {
      const opts = typeOptions
        .map(
          (t) =>
            `<option value="${t}" ${s.type === t ? "selected" : ""}>${SITE_TYPE_LABELS[t]}</option>`
        )
        .join("");
      return `
        <tr>
          <td><select data-role="site-type" data-idx="${idx}">${opts}</select></td>
          <td><input type="text" data-role="site-name" data-idx="${idx}" value="${escapeHtml(s.name)}" placeholder="Site name" /></td>
          <td>${numStepperHTML("site-val", idx, s.value, { step: 50, min: 0, max: 10000, title: "Strategic site value" })}</td>
          <td>${numStepperHTML("site-x", idx, s.x, { step: 5, min: -340, max: 340, title: "East/West X coordinate (km)" })}</td>
          <td>${numStepperHTML("site-y", idx, s.y, { step: 5, min: -340, max: 340, title: "North/South Y coordinate (km)" })}</td>
          <td style="text-align:center"><button type="button" class="btn-pick" data-role="site-pick" data-idx="${idx}" title="Click on 3D grid to place">Map</button></td>
          <td style="text-align:center"><button type="button" class="btn btn-icon" data-role="site-del" data-idx="${idx}" title="Remove site">×</button></td>
        </tr>
      `;
    })
    .join("");
}

function renderBuilderAttackers() {
  const tbody = el("builder-attackers-list");
  tbody.innerHTML = state.builder.attackers
    .map((a, idx) => {
      const tOpts = THREAT_TYPES.map(
        (t) => `<option value="${t}" ${a.type === t ? "selected" : ""}>${t}</option>`
      ).join("");
      const siteOpts = [
        `<option value="AUTO" ${a.target_site === "AUTO" ? "selected" : ""}>All sites (auto)</option>`,
        ...state.builder.sites.map(
          (s) =>
            `<option value="${escapeHtml(s.id)}" ${a.target_site === s.id ? "selected" : ""}>${escapeHtml(s.id)} · ${escapeHtml(s.name)}</option>`
        ),
      ].join("");
      const bOpts = BEARINGS.map(
        (b) => `<option value="${b}" ${a.bearing === b ? "selected" : ""}>${b}</option>`
      ).join("");
      return `
        <tr>
          <td><select data-role="att-type" data-idx="${idx}">${tOpts}</select></td>
          <td>${numStepperHTML("att-count", idx, a.count, { step: 1, min: 0, max: 200, title: "Number of attackers in group" })}</td>
          <td><select data-role="att-target" data-idx="${idx}">${siteOpts}</select></td>
          <td><select data-role="att-bearing" data-idx="${idx}">${bOpts}</select></td>
          <td>${numStepperHTML("att-dist", idx, a.distance_km, { step: 10, min: 20, max: 1000, title: "Spawn distance from site (km)" })}</td>
          <td>${numStepperHTML("att-time", idx, a.spawn_time, { step: 5, min: 0, max: 3600, title: "Wave spawn time (seconds)" })}</td>
          <td style="text-align:center"><button type="button" class="btn btn-icon" data-role="att-del" data-idx="${idx}" title="Remove group">×</button></td>
        </tr>
      `;
    })
    .join("");
}

function renderBuilderLaunchers() {
  const tbody = el("builder-launchers-list");
  tbody.innerHTML = state.builder.launchers
    .map(
      (l, idx) => `
      <tr>
        <td><input type="text" data-role="lch-id" data-idx="${idx}" value="${escapeHtml(l.id)}" title="Launcher ID" /></td>
        <td>${numStepperHTML("lch-x", idx, l.x, { step: 5, min: -340, max: 340, title: "X coordinate (km)" })}</td>
        <td>${numStepperHTML("lch-y", idx, l.y, { step: 5, min: -340, max: 340, title: "Y coordinate (km)" })}</td>
        <td>${numStepperHTML("lch-mag", idx, l.magazine, { step: 1, min: 0, max: 500, title: "Interceptor magazine ammo" })}</td>
        <td>${numStepperHTML("lch-rld", idx, l.reload_time, { step: 1, min: 0, max: 120, title: "Reload delay (seconds)" })}</td>
        <td>${numStepperHTML("lch-rng", idx, l.engagement_range, { step: 10, min: 10, max: 800, title: "Engagement range (km)" })}</td>
        <td style="text-align:center"><button type="button" class="btn-pick" data-role="lch-pick" data-idx="${idx}" title="Click on 3D grid to place">Map</button></td>
        <td style="text-align:center"><button type="button" class="btn btn-icon" data-role="lch-del" data-idx="${idx}" title="Remove launcher">×</button></td>
      </tr>
    `
    )
    .join("");
}

function renderBuilderRadars() {
  const tbody = el("builder-radars-list");
  tbody.innerHTML = state.builder.radars
    .map(
      (r, idx) => `
      <tr>
        <td><input type="text" data-role="rad-id" data-idx="${idx}" value="${escapeHtml(r.id)}" title="Radar ID" /></td>
        <td>${numStepperHTML("rad-x", idx, r.x, { step: 5, min: -340, max: 340, title: "X coordinate (km)" })}</td>
        <td>${numStepperHTML("rad-y", idx, r.y, { step: 5, min: -340, max: 340, title: "Y coordinate (km)" })}</td>
        <td>${numStepperHTML("rad-rng", idx, r.max_range, { step: 20, min: 20, max: 1500, title: "Maximum radar range (km)" })}</td>
        <td>${numStepperHTML("rad-pd", idx, r.detection_probability, { step: 0.02, min: 0.1, max: 1.0, title: "Detection probability Pd" })}</td>
        <td>${numStepperHTML("rad-trk", idx, r.max_tracks, { step: 5, min: 1, max: 300, title: "Simultaneous track capacity" })}</td>
        <td style="text-align:center"><button type="button" class="btn-pick" data-role="rad-pick" data-idx="${idx}" title="Click on 3D grid to place">Map</button></td>
        <td style="text-align:center"><button type="button" class="btn btn-icon" data-role="rad-del" data-idx="${idx}" title="Remove radar">×</button></td>
      </tr>
    `
    )
    .join("");
}

function renderBuilderLists() {
  renderBuilderSites();
  renderBuilderAttackers();
  renderBuilderLaunchers();
  renderBuilderRadars();
}

function setBuilderOpen(open) {
  state.builderOpen = open;
  el("builder-drawer").classList.toggle("hidden", !open);
  el("workspace").classList.toggle("builder-open", open);
  el("toggle-builder-btn").textContent = open ? "← Simulation Setup" : "+ Custom Scenario";
  hideBuilderFeedback();
  if (!open) {
    scene.cancelMapPick();
    el("map-pick-banner").classList.add("hidden");
  }
  requestAnimationFrame(() => {
    scene.resize();
    if (open) {
      renderBuilderLists();
      syncBuilderTo3DInstant();
    } else {
      previewSelectedScenarioStatic();
    }
  });
}

async function loadExistingScenarioIntoBuilder(filename) {
  let detail = null;
  if (state.localScenarios[filename]) {
    detail = {
      ...payloadToPreviewScenario(state.localScenarios[filename]),
      is_custom: true,
    };
  } else {
    detail = await fetchScenarioDetail(filename);
  }

  el("b-name").value = detail.is_custom ? detail.name : `${detail.name}_custom`;
  el("b-duration").value = detail.duration ?? 300;
  el("b-salvo").value = detail.salvo_size ?? 2;
  el("b-doctrine").value = detail.doctrine ?? "shoot_look_shoot";
  if (detail.interceptor_config) {
    el("b-ic-speed").value = detail.interceptor_config.speed ?? 1500;
    el("b-ic-cost").value = detail.interceptor_config.cost ?? 2.0;
    el("b-ic-pk").value = detail.interceptor_config.kill_probability ?? 0.75;
    el("b-ic-range").value = detail.interceptor_config.max_range ?? 160;
  }

  state.builder.sites = (detail.sites || []).map((s, idx) => ({
    id: s.id || `S${idx + 1}`,
    type: (s.type || "BASE").toUpperCase(),
    name: s.name || `Site ${idx + 1}`,
    value: s.value ?? 500,
    x: s.position?.[0] ?? 0,
    y: s.position?.[1] ?? 0,
  }));

  state.builder.launchers = (detail.launchers || []).map((l, idx) => ({
    id: l.id || `L${idx + 1}`,
    x: l.position?.[0] ?? 0,
    y: l.position?.[1] ?? 0,
    magazine: l.magazine ?? 8,
    reload_time: l.reload_time ?? 5,
    engagement_range: l.engagement_range ?? 150,
  }));

  state.builder.radars = (detail.radars || []).map((r, idx) => ({
    id: r.id || `R${idx + 1}`,
    x: r.position?.[0] ?? 0,
    y: r.position?.[1] ?? 0,
    max_range: r.max_range ?? 300,
    detection_probability: r.detection_probability ?? 0.95,
    max_tracks: r.max_tracks ?? 25,
  }));

  const groups = [];
  for (const w of detail.waves || []) {
    const tSec = Number(w.time) || 0;
    for (const t of w.threats || []) {
      const orig = t.origin || [100, 100, 2];
      const dest = t.destination || [0, 0, 0];
      const dist = Math.max(20, Math.round(Math.hypot(orig[0] - dest[0], orig[1] - dest[1])));
      groups.push({
        type: t.type || "CRUISE",
        count: t.count ?? 1,
        target_site: t.target_site || "AUTO",
        bearing: "AUTO",
        distance_km: dist,
        spawn_time: tSec,
      });
    }
  }
  state.builder.attackers = groups.length
    ? groups
    : [{ type: "CRUISE", count: 4, target_site: "AUTO", bearing: "NE", distance_km: 130, spawn_time: 0 }];

  setBuilderOpen(true);
}

function handleBuilderFieldEvent(e) {
  const t = e.target;
  const role = t.dataset?.role;
  const idx = Number(t.dataset?.idx);

  if (role && !Number.isNaN(idx)) {
    if (role === "site-type" && state.builder.sites[idx]) {
      const s = state.builder.sites[idx];
      const prevDefault = state.siteTypeDefaults[s.type] ?? 500;
      s.type = t.value;
      const newDefault = state.siteTypeDefaults[t.value] ?? 500;
      if (Number(s.value) === prevDefault) s.value = newDefault;
      renderBuilderSites();
      renderBuilderAttackers();
    } else if (role === "site-name" && state.builder.sites[idx]) {
      state.builder.sites[idx].name = t.value;
      renderBuilderAttackers();
    } else if (role === "site-val" && state.builder.sites[idx]) {
      state.builder.sites[idx].value = Number(t.value);
    } else if (role === "site-x" && state.builder.sites[idx]) {
      state.builder.sites[idx].x = Number(t.value);
    } else if (role === "site-y" && state.builder.sites[idx]) {
      state.builder.sites[idx].y = Number(t.value);
    } else if (role === "att-type" && state.builder.attackers[idx]) {
      state.builder.attackers[idx].type = t.value;
      if (t.value === "ICBM" && state.builder.attackers[idx].distance_km < 180) {
        state.builder.attackers[idx].distance_km = 230;
        renderBuilderAttackers();
      }
    } else if (role === "att-count" && state.builder.attackers[idx]) {
      state.builder.attackers[idx].count = Number(t.value);
    } else if (role === "att-target" && state.builder.attackers[idx]) {
      state.builder.attackers[idx].target_site = t.value;
    } else if (role === "att-bearing" && state.builder.attackers[idx]) {
      state.builder.attackers[idx].bearing = t.value;
    } else if (role === "att-dist" && state.builder.attackers[idx]) {
      state.builder.attackers[idx].distance_km = Number(t.value);
    } else if (role === "att-time" && state.builder.attackers[idx]) {
      state.builder.attackers[idx].spawn_time = Number(t.value);
    } else if (role === "lch-id" && state.builder.launchers[idx]) {
      state.builder.launchers[idx].id = t.value;
    } else if (role === "lch-x" && state.builder.launchers[idx]) {
      state.builder.launchers[idx].x = Number(t.value);
    } else if (role === "lch-y" && state.builder.launchers[idx]) {
      state.builder.launchers[idx].y = Number(t.value);
    } else if (role === "lch-mag" && state.builder.launchers[idx]) {
      state.builder.launchers[idx].magazine = Number(t.value);
    } else if (role === "lch-rld" && state.builder.launchers[idx]) {
      state.builder.launchers[idx].reload_time = Number(t.value);
    } else if (role === "lch-rng" && state.builder.launchers[idx]) {
      state.builder.launchers[idx].engagement_range = Number(t.value);
    } else if (role === "rad-id" && state.builder.radars[idx]) {
      state.builder.radars[idx].id = t.value;
    } else if (role === "rad-x" && state.builder.radars[idx]) {
      state.builder.radars[idx].x = Number(t.value);
    } else if (role === "rad-y" && state.builder.radars[idx]) {
      state.builder.radars[idx].y = Number(t.value);
    } else if (role === "rad-rng" && state.builder.radars[idx]) {
      state.builder.radars[idx].max_range = Number(t.value);
    } else if (role === "rad-pd" && state.builder.radars[idx]) {
      state.builder.radars[idx].detection_probability = Number(t.value);
    } else if (role === "rad-trk" && state.builder.radars[idx]) {
      state.builder.radars[idx].max_tracks = Number(t.value);
    }
  }
  syncBuilderTo3DInstant();
}

el("builder-drawer").addEventListener("input", handleBuilderFieldEvent);
el("builder-drawer").addEventListener("change", handleBuilderFieldEvent);

el("builder-drawer").addEventListener("click", (e) => {
  const btn = e.target.closest("[data-role]");
  if (!btn || btn.tagName !== "BUTTON") return;
  const role = btn.dataset.role;
  const idx = Number(btn.dataset.idx);
  if (Number.isNaN(idx)) return;

  if (role === "site-del") {
    state.builder.sites.splice(idx, 1);
    renderBuilderLists();
    syncBuilderTo3DInstant();
  } else if (role === "site-pick") {
    const s = state.builder.sites[idx];
    startMapPick(`site ${s.name || s.id}`, (x, y) => {
      s.x = x;
      s.y = y;
    });
  } else if (role === "att-del") {
    state.builder.attackers.splice(idx, 1);
    renderBuilderAttackers();
    syncBuilderTo3DInstant();
  } else if (role === "lch-del") {
    state.builder.launchers.splice(idx, 1);
    renderBuilderLaunchers();
    syncBuilderTo3DInstant();
  } else if (role === "lch-pick") {
    const l = state.builder.launchers[idx];
    startMapPick(`launcher ${l.id}`, (x, y) => {
      l.x = x;
      l.y = y;
    });
  } else if (role === "rad-del") {
    state.builder.radars.splice(idx, 1);
    renderBuilderRadars();
    syncBuilderTo3DInstant();
  } else if (role === "rad-pick") {
    const r = state.builder.radars[idx];
    startMapPick(`radar ${r.id}`, (x, y) => {
      r.x = x;
      r.y = y;
    });
  }
});

el("add-site-btn").addEventListener("click", () => {
  const usedNums = state.builder.sites.map((s) => Number(String(s.id).replace(/\D/g, "")) || 0);
  const n = Math.max(0, ...usedNums) + 1;
  const types = Object.keys(SITE_TYPE_LABELS);
  const stype = types[(n - 1) % types.length];
  state.builder.sites.push({
    id: `S${n}`,
    type: stype,
    name: `${SITE_TYPE_LABELS[stype]} ${n}`,
    value: state.siteTypeDefaults[stype] ?? 500,
    x: (n % 2 === 0 ? 1 : -1) * 25 * Math.ceil(n / 2),
    y: 25,
  });
  renderBuilderLists();
  syncBuilderTo3DInstant();
});

el("add-attacker-btn").addEventListener("click", () => {
  state.builder.attackers.push({
    type: "CRUISE",
    count: 3,
    target_site: "AUTO",
    bearing: "AUTO",
    distance_km: 140,
    spawn_time: 0,
  });
  renderBuilderAttackers();
  syncBuilderTo3DInstant();
});

el("add-launcher-btn").addEventListener("click", () => {
  const usedNums = state.builder.launchers.map((l) => Number(String(l.id).replace(/\D/g, "")) || 0);
  const n = Math.max(0, ...usedNums) + 1;
  state.builder.launchers.push({
    id: `L${n}`,
    x: (n - 1) * 25 - 20,
    y: -15,
    magazine: 10,
    reload_time: 4,
    engagement_range: 150,
  });
  renderBuilderLaunchers();
  syncBuilderTo3DInstant();
});

el("add-radar-btn").addEventListener("click", () => {
  const usedNums = state.builder.radars.map((r) => Number(String(r.id).replace(/\D/g, "")) || 0);
  const n = Math.max(0, ...usedNums) + 1;
  state.builder.radars.push({
    id: `R${n}`,
    x: (n - 1) * 30,
    y: 20,
    max_range: 320,
    detection_probability: 0.95,
    max_tracks: 25,
  });
  renderBuilderRadars();
  syncBuilderTo3DInstant();
});

el("reset-builder-btn").addEventListener("click", () => {
  state.builder = createDefaultBuilderState();
  el("b-name").value = "custom_sector_alpha";
  el("b-duration").value = "300";
  el("b-salvo").value = "2";
  el("b-doctrine").value = "shoot_look_shoot";
  el("b-ic-speed").value = "1800";
  el("b-ic-cost").value = "2.0";
  el("b-ic-pk").value = "0.75";
  el("b-ic-range").value = "160";
  renderBuilderLists();
  syncBuilderTo3DInstant();
  showBuilderFeedback("Reset builder template to default assets");
});

el("toggle-builder-btn").addEventListener("click", () => {
  if (state.currentView !== "console") {
    navigateTo("console", { openBuilder: true });
  } else {
    setBuilderOpen(!state.builderOpen);
  }
});
el("open-builder-btn").addEventListener("click", () => setBuilderOpen(true));
el("close-builder-btn").addEventListener("click", () => setBuilderOpen(false));

el("edit-scenario-btn").addEventListener("click", async () => {
  const filename = el("scenario-select").value;
  if (!filename) return;
  try {
    await loadExistingScenarioIntoBuilder(filename);
    setStatus(`Loaded ${filename} into builder`);
  } catch (err) {
    setStatus(`Error: ${err.message}`);
  }
});

el("cancel-pick-btn").addEventListener("click", () => {
  scene.cancelMapPick();
  el("map-pick-banner").classList.add("hidden");
});

async function persistBuilderScenario() {
  const payload = collectBuilderPayload();
  const fallbackName = `${slugifyName(payload.name)}.yaml`;
  try {
    const saved = await saveCustomScenario(payload);
    // Remove from local-only fallback once confirmed on disk
    if (state.localScenarios[saved.filename]) {
      delete state.localScenarios[saved.filename];
      persistLocalScenariosMap();
    }
    await loadMetadata(saved.filename);
    showBuilderFeedback(
      `Saved "${saved.filename}" — now active in Simulation setup and ready to test`
    );
    setStatus(`Saved custom scenario ${saved.filename}`);
    return { filename: saved.filename, payload, onServer: true };
  } catch (err) {
    // Cache locally so the user never loses work even if an older server process wasn't restarted
    state.localScenarios[fallbackName] = payload;
    persistLocalScenariosMap();
    await loadMetadata(fallbackName);
    const hint = String(err.message).includes("405")
      ? `Saved "${fallbackName}" in browser — restart run.bat server once to enable disk YAML saving & execution`
      : `Saved locally (${err.message})`;
    showBuilderFeedback(hint, true);
    setStatus(hint);
    return { filename: fallbackName, payload, onServer: false };
  }
}

el("save-scenario-btn").addEventListener("click", async () => {
  el("save-scenario-btn").disabled = true;
  try {
    await persistBuilderScenario();
  } finally {
    el("save-scenario-btn").disabled = false;
  }
});

el("run-custom-btn").addEventListener("click", async () => {
  stopPlayback();
  el("run-custom-btn").disabled = true;
  setStatus("Saving & running custom scenario...");
  try {
    const { filename, payload, onServer } = await persistBuilderScenario();
    const data = await runSimulation({
      scenario_name: filename,
      custom_scenario: onServer ? undefined : payload,
      policy: el("policy-select").value,
      objective: el("objective-select").value,
      doctrine: payload.doctrine,
      salvo_size: payload.salvo_size,
      seed: Number(el("seed-input").value) || 42,
      dt: 0.25,
      frame_stride: 4,
    });
    setBuilderOpen(false);
    playSimResult(data);
  } catch (err) {
    const msg = String(err.message).includes("405") || String(err.message).includes("404")
      ? "Please restart run.bat server once so FastAPI loads the custom scenario endpoints"
      : `Run failed: ${err.message}`;
    showBuilderFeedback(msg, true);
    setStatus(msg);
  } finally {
    el("run-custom-btn").disabled = false;
  }
});

el("delete-scenario-btn").addEventListener("click", async () => {
  const filename = el("scenario-select").value;
  if (!filename) return;
  try {
    if (state.localScenarios[filename]) {
      delete state.localScenarios[filename];
      persistLocalScenariosMap();
    }
    await deleteCustomScenario(filename).catch(() => null);
    await loadMetadata("mixed_salvo.yaml");
    await previewSelectedScenarioStatic();
    setStatus(`Deleted ${filename}`);
  } catch (err) {
    setStatus(`Delete error: ${err.message}`);
  }
});

el("scenario-select").addEventListener("change", () => {
  syncDeleteButtonVisibility();
  previewSelectedScenarioStatic();
});

// ── Standard Simulation, Compare & Training Controls ───────────────────

el("run-btn").addEventListener("click", async () => {
  stopPlayback();
  el("run-btn").disabled = true;
  setStatus("Running simulation...");
  try {
    const selected = el("scenario-select").value;
    const localPayload = state.localScenarios[selected];
    const data = await runSimulation({
      scenario_name: selected,
      custom_scenario: localPayload || undefined,
      policy: el("policy-select").value,
      objective: el("objective-select").value,
      doctrine: el("doctrine-select").value || null,
      seed: Number(el("seed-input").value) || 42,
      dt: 0.25,
      frame_stride: 4,
    });
    playSimResult(data);
  } catch (err) {
    setStatus(`Error: ${err.message}`);
  } finally {
    el("run-btn").disabled = false;
  }
});

el("compare-btn").addEventListener("click", async () => {
  const box = el("compare-output");
  box.classList.remove("hidden");
  box.textContent = "Running comparison...";
  try {
    const selected = el("scenario-select").value;
    const payload = {
      scenario_name: selected,
      policy_a: el("policy-select").value,
      policy_b: el("compare-policy-select").value,
      objective: el("objective-select").value,
      seed: Number(el("seed-input").value) || 42,
    };
    if (state.builderOpen) {
      payload.custom_scenario = collectBuilderPayload();
    } else if (state.localScenarios[selected]) {
      payload.custom_scenario = state.localScenarios[selected];
    }
    const res = await comparePolicies(payload);
    const a = res.a;
    const b = res.b;
    box.innerHTML =
      `<div><strong>A · ${escapeHtml(a.policy)}</strong><br/>Defence ${(a.summary.defence_score * 100).toFixed(1)}% · Cost ${a.summary.interceptor_cost_total.toFixed(1)} · Reward ${a.composite_reward.toFixed(1)}</div>` +
      `<div style="margin-top:8px;"><strong>B · ${escapeHtml(b.policy)}</strong><br/>Defence ${(b.summary.defence_score * 100).toFixed(1)}% · Cost ${b.summary.interceptor_cost_total.toFixed(1)} · Reward ${b.composite_reward.toFixed(1)}</div>`;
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
        statusEl.textContent = `Completed · ${updated.checkpoint}`;
        el("train-btn").disabled = false;
        await loadMetadata();
      } else if (updated.status === "failed") {
        clearInterval(poll);
        statusEl.textContent = `Failed · ${updated.error}`;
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

// ── Bootstrap ──────────────────────────────────────────────────────────

initGuideView();

let savedTheme = "default";
try {
  savedTheme = localStorage.getItem("intercept-theme") || "default";
} catch (_e) {
  savedTheme = "default";
}
setAppTheme(savedTheme);

requestAnimationFrame(() => {
  updateNavGlider();
  heroPlot.draw();
});

loadMetadata().catch((err) => setStatus(`API error: ${err.message}`));
