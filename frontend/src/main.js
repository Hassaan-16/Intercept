import {
  comparePolicies,
  deleteCustomScenario,
  fetchCatalog,
  fetchPolicies,
  fetchScenarioDetail,
  fetchScenarios,
  getTrainingJob,
  previewCustomScenario,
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

const BEARINGS = ["AUTO", "N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const THREAT_TYPES = ["ICBM", "CRUISE", "DRONE", "FIGHTER"];

const state = {
  currentView: "landing",
  theme: "default",
  scenarios: [],
  siteTypeDefaults: { ...DEFAULT_SITE_VALUES },
  simData: null,
  frameIdx: 0,
  playing: false,
  timer: null,
  speed: 1,
  renderedEventCount: 0,
  builderOpen: false,
  previewDebounce: null,
  consoleInitialized: false,
  builder: {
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
  },
};

function setStatus(text) {
  el("sim-status").textContent = text;
}

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

// ── Theme Switcher (Default / Dark / Light) ───────────────────────────

function setAppTheme(themeName) {
  const valid = ["default", "dark", "light"].includes(themeName) ? themeName : "default";
  state.theme = valid;
  document.documentElement.setAttribute("data-theme", valid);
  try {
    localStorage.setItem("intercept-theme", valid);
  } catch (_e) {
    // ignore storage quota errors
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

  // Show "+ Custom Scenario" shortcut in topbar only while inside 3D Console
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

// Landing Hero interactive objective mode pills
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

  // Update active TOC item as the user scrolls the guide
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
      const pct = l.cap > 0 ? Math.round((l.mag / l.cap) * 100) : 0;
      const stateText = l.ready ? "Ready" : "Reload";
      return `
        <div class="launcher-row">
          <span><strong>${escapeHtml(l.id)}</strong> · ${stateText}</span>
          <span class="mono">${l.mag}/${l.cap}</span>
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

async function previewSelectedScenarioStatic() {
  const selected = el("scenario-select").value;
  if (!selected || state.builderOpen) return;
  try {
    const detail = await fetchScenarioDetail(selected);
    scene.loadScenarioAssets(detail, { showWaveVectors: true });
    updateSitesHUD((detail.sites || []).map((s) => ({ ...s, hits: 0 })));
  } catch (_err) {
    // non-fatal
  }
}

async function loadMetadata(selectFilename = null) {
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

  state.scenarios = scRes.scenarios || [];
  const scSel = el("scenario-select");
  const prevVal = selectFilename || scSel.value;
  scSel.innerHTML = state.scenarios
    .map((s) => {
      const customBadge = s.is_custom ? " (custom)" : "";
      return `<option value="${escapeHtml(s.filename)}">${escapeHtml(s.filename)}${customBadge} · ${s.launchers}L, ${s.threats ?? "?"}T</option>`;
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

// ── Custom Scenario Builder Logic ──────────────────────────────────────

function collectBuilderPayload() {
  return {
    name: (el("b-name").value || "custom_scenario").trim(),
    description: `Custom scenario (${state.builder.sites.length} sites, ${state.builder.launchers.length} launchers)`,
    duration: Number(el("b-duration").value) || 300,
    salvo_size: Math.max(1, Math.min(5, Number(el("b-salvo").value) || 2)),
    doctrine: el("b-doctrine").value || "shoot_look_shoot",
    interceptor: {
      speed: Number(el("b-ic-speed").value) || 1500,
      cost: 2.0,
      kill_probability: Math.max(0.05, Math.min(0.99, Number(el("b-ic-pk").value) || 0.75)),
      seeker_range: 15.0,
      max_range: 160.0,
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
        distance_km: Math.max(15, Number(a.distance_km) || 140),
        spawn_time: Math.max(0, Number(a.spawn_time) || 0),
      })),
    overwrite: true,
  };
}

function scheduleLiveBuilderPreview() {
  const totalAttackers = state.builder.attackers.reduce(
    (acc, a) => acc + (Number(a.count) || 0),
    0
  );
  const totalValue = state.builder.sites.reduce(
    (acc, s) => acc + (Number(s.value) || 0),
    0
  );
  el("builder-summary-note").textContent =
    `${state.builder.sites.length} sites (value ${totalValue}) · ${totalAttackers} attackers · ${state.builder.launchers.length}L / ${state.builder.radars.length}R`;

  if (!state.builderOpen) return;
  if (state.previewDebounce) clearTimeout(state.previewDebounce);
  state.previewDebounce = setTimeout(async () => {
    try {
      stopPlayback();
      const preview = await previewCustomScenario(collectBuilderPayload());
      scene.loadScenarioAssets(preview, { showWaveVectors: true });
      updateSitesHUD((preview.sites || []).map((s) => ({ ...s, hits: 0 })));
    } catch (_err) {
      // ignore transient typing validation errors
    }
  }, 180);
}

function startMapPick(description, onPicked) {
  const banner = el("map-pick-banner");
  el("map-pick-label").textContent = `Click 3D grid to place ${description}`;
  banner.classList.remove("hidden");
  scene.enableMapPick((simPos) => {
    banner.classList.add("hidden");
    onPicked(simPos[0], simPos[1]);
    renderBuilderLists();
    scheduleLiveBuilderPreview();
  });
}

function renderBuilderSites() {
  const container = el("builder-sites-list");
  const typeOptions = Object.keys(SITE_TYPE_LABELS);
  container.innerHTML = state.builder.sites
    .map((s, idx) => {
      const opts = typeOptions
        .map(
          (t) =>
            `<option value="${t}" ${s.type === t ? "selected" : ""}>${SITE_TYPE_LABELS[t]}</option>`
        )
        .join("");
      return `
        <div class="b-card" data-idx="${idx}">
          <div class="b-grid-site">
            <select data-role="site-type" data-idx="${idx}">${opts}</select>
            <input type="text" data-role="site-name" data-idx="${idx}" value="${escapeHtml(s.name)}" placeholder="Site name" />
            <input type="number" data-role="site-val" data-idx="${idx}" value="${s.value}" min="0" step="50" title="Strategic value" />
            <button type="button" class="btn btn-icon" data-role="site-del" data-idx="${idx}" title="Remove site" aria-label="Remove site">×</button>
          </div>
          <div class="b-grid-coords">
            <input type="number" data-role="site-x" data-idx="${idx}" value="${s.x}" step="5" title="X (East km)" placeholder="X km" />
            <input type="number" data-role="site-y" data-idx="${idx}" value="${s.y}" step="5" title="Y (North km)" placeholder="Y km" />
            <button type="button" class="btn-pick" data-role="site-pick" data-idx="${idx}" title="Click on 3D map to place">Pick on map</button>
          </div>
        </div>
      `;
    })
    .join("");
}

function renderBuilderAttackers() {
  const container = el("builder-attackers-list");
  container.innerHTML = state.builder.attackers
    .map((a, idx) => {
      const tOpts = THREAT_TYPES.map(
        (t) => `<option value="${t}" ${a.type === t ? "selected" : ""}>${t}</option>`
      ).join("");
      const siteOpts = [
        `<option value="AUTO" ${a.target_site === "AUTO" ? "selected" : ""}>Target: All sites</option>`,
        ...state.builder.sites.map(
          (s) =>
            `<option value="${escapeHtml(s.id)}" ${a.target_site === s.id ? "selected" : ""}>Target: ${escapeHtml(s.id)} (${escapeHtml(s.name)})</option>`
        ),
      ].join("");
      const bOpts = BEARINGS.map(
        (b) =>
          `<option value="${b}" ${a.bearing === b ? "selected" : ""}>Bearing: ${b}</option>`
      ).join("");
      return `
        <div class="b-card">
          <div class="b-grid-attacker-top">
            <select data-role="att-type" data-idx="${idx}">${tOpts}</select>
            <input type="number" data-role="att-count" data-idx="${idx}" value="${a.count}" min="0" max="200" title="Number of attackers" />
            <select data-role="att-target" data-idx="${idx}">${siteOpts}</select>
            <button type="button" class="btn btn-icon" data-role="att-del" data-idx="${idx}" title="Remove group" aria-label="Remove group">×</button>
          </div>
          <div class="b-grid-attacker-bot">
            <select data-role="att-bearing" data-idx="${idx}">${bOpts}</select>
            <input type="number" data-role="att-dist" data-idx="${idx}" value="${a.distance_km}" min="20" max="1000" step="10" title="Spawn distance (km)" placeholder="Dist km" />
            <input type="number" data-role="att-time" data-idx="${idx}" value="${a.spawn_time}" min="0" max="3600" step="5" title="Wave time (T+seconds)" placeholder="T+s" />
          </div>
        </div>
      `;
    })
    .join("");
}

function renderBuilderLaunchers() {
  const container = el("builder-launchers-list");
  container.innerHTML = state.builder.launchers
    .map(
      (l, idx) => `
      <div class="b-card">
        <div class="b-grid-launcher">
          <input type="text" data-role="lch-id" data-idx="${idx}" value="${escapeHtml(l.id)}" title="Launcher ID" />
          <input type="number" data-role="lch-x" data-idx="${idx}" value="${l.x}" step="5" title="X km" />
          <input type="number" data-role="lch-y" data-idx="${idx}" value="${l.y}" step="5" title="Y km" />
          <input type="number" data-role="lch-mag" data-idx="${idx}" value="${l.magazine}" min="0" max="200" title="Magazine capacity" />
          <input type="number" data-role="lch-rld" data-idx="${idx}" value="${l.reload_time}" min="0" max="60" step="1" title="Reload delay (s)" />
          <input type="number" data-role="lch-rng" data-idx="${idx}" value="${l.engagement_range}" min="10" max="600" step="10" title="Engagement range (km)" />
          <button type="button" class="btn-pick" data-role="lch-pick" data-idx="${idx}" title="Place on 3D map">Pick</button>
          <button type="button" class="btn btn-icon" data-role="lch-del" data-idx="${idx}" title="Remove launcher" aria-label="Remove launcher">×</button>
        </div>
      </div>
    `
    )
    .join("");
}

function renderBuilderRadars() {
  const container = el("builder-radars-list");
  container.innerHTML = state.builder.radars
    .map(
      (r, idx) => `
      <div class="b-card">
        <div class="b-grid-radar">
          <input type="text" data-role="rad-id" data-idx="${idx}" value="${escapeHtml(r.id)}" title="Radar ID" />
          <input type="number" data-role="rad-x" data-idx="${idx}" value="${r.x}" step="5" title="X km" />
          <input type="number" data-role="rad-y" data-idx="${idx}" value="${r.y}" step="5" title="Y km" />
          <input type="number" data-role="rad-rng" data-idx="${idx}" value="${r.max_range}" min="20" max="1500" step="20" title="Max range (km)" />
          <input type="number" data-role="rad-pd" data-idx="${idx}" value="${r.detection_probability}" min="0.1" max="1" step="0.02" title="Detection probability" />
          <input type="number" data-role="rad-trk" data-idx="${idx}" value="${r.max_tracks}" min="1" max="200" title="Max tracks" />
          <button type="button" class="btn-pick" data-role="rad-pick" data-idx="${idx}" title="Place on 3D map">Pick</button>
          <button type="button" class="btn btn-icon" data-role="rad-del" data-idx="${idx}" title="Remove radar" aria-label="Remove radar">×</button>
        </div>
      </div>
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
  el("toggle-builder-btn").textContent = open ? "Close builder" : "+ Custom Scenario";
  if (!open) {
    scene.cancelMapPick();
    el("map-pick-banner").classList.add("hidden");
  }
  requestAnimationFrame(() => {
    scene.resize();
    if (open) {
      renderBuilderLists();
      scheduleLiveBuilderPreview();
    }
  });
}

async function loadExistingScenarioIntoBuilder(filename) {
  const detail = await fetchScenarioDetail(filename);
  el("b-name").value = detail.is_custom ? detail.name : `${detail.name}_custom`;
  el("b-duration").value = detail.duration ?? 300;
  el("b-salvo").value = detail.salvo_size ?? 2;
  el("b-doctrine").value = detail.doctrine ?? "shoot_look_shoot";
  if (detail.interceptor_config) {
    el("b-ic-speed").value = detail.interceptor_config.speed ?? 1500;
    el("b-ic-pk").value = detail.interceptor_config.kill_probability ?? 0.75;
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

el("builder-drawer").addEventListener("input", (e) => {
  const t = e.target;
  const role = t.dataset.role;
  const idx = Number(t.dataset.idx);

  if (role && !Number.isNaN(idx)) {
    if (role === "site-type") {
      const s = state.builder.sites[idx];
      const prevDefault = state.siteTypeDefaults[s.type] ?? 500;
      s.type = t.value;
      const newDefault = state.siteTypeDefaults[t.value] ?? 500;
      if (Number(s.value) === prevDefault) s.value = newDefault;
      renderBuilderSites();
      renderBuilderAttackers();
    } else if (role === "site-name") {
      state.builder.sites[idx].name = t.value;
      renderBuilderAttackers();
    } else if (role === "site-val") {
      state.builder.sites[idx].value = Number(t.value);
    } else if (role === "site-x") {
      state.builder.sites[idx].x = Number(t.value);
    } else if (role === "site-y") {
      state.builder.sites[idx].y = Number(t.value);
    } else if (role === "att-type") {
      state.builder.attackers[idx].type = t.value;
      if (t.value === "ICBM" && state.builder.attackers[idx].distance_km < 180) {
        state.builder.attackers[idx].distance_km = 230;
        renderBuilderAttackers();
      }
    } else if (role === "att-count") {
      state.builder.attackers[idx].count = Number(t.value);
    } else if (role === "att-target") {
      state.builder.attackers[idx].target_site = t.value;
    } else if (role === "att-bearing") {
      state.builder.attackers[idx].bearing = t.value;
    } else if (role === "att-dist") {
      state.builder.attackers[idx].distance_km = Number(t.value);
    } else if (role === "att-time") {
      state.builder.attackers[idx].spawn_time = Number(t.value);
    } else if (role === "lch-id") {
      state.builder.launchers[idx].id = t.value;
    } else if (role === "lch-x") {
      state.builder.launchers[idx].x = Number(t.value);
    } else if (role === "lch-y") {
      state.builder.launchers[idx].y = Number(t.value);
    } else if (role === "lch-mag") {
      state.builder.launchers[idx].magazine = Number(t.value);
    } else if (role === "lch-rld") {
      state.builder.launchers[idx].reload_time = Number(t.value);
    } else if (role === "lch-rng") {
      state.builder.launchers[idx].engagement_range = Number(t.value);
    } else if (role === "rad-id") {
      state.builder.radars[idx].id = t.value;
    } else if (role === "rad-x") {
      state.builder.radars[idx].x = Number(t.value);
    } else if (role === "rad-y") {
      state.builder.radars[idx].y = Number(t.value);
    } else if (role === "rad-rng") {
      state.builder.radars[idx].max_range = Number(t.value);
    } else if (role === "rad-pd") {
      state.builder.radars[idx].detection_probability = Number(t.value);
    } else if (role === "rad-trk") {
      state.builder.radars[idx].max_tracks = Number(t.value);
    }
  }
  scheduleLiveBuilderPreview();
});

el("builder-drawer").addEventListener("click", (e) => {
  const btn = e.target.closest("[data-role]");
  if (!btn) return;
  const role = btn.dataset.role;
  const idx = Number(btn.dataset.idx);
  if (Number.isNaN(idx)) return;

  if (role === "site-del") {
    state.builder.sites.splice(idx, 1);
    renderBuilderLists();
    scheduleLiveBuilderPreview();
  } else if (role === "site-pick") {
    const s = state.builder.sites[idx];
    startMapPick(`site ${s.name || s.id}`, (x, y) => {
      s.x = x;
      s.y = y;
    });
  } else if (role === "att-del") {
    state.builder.attackers.splice(idx, 1);
    renderBuilderAttackers();
    scheduleLiveBuilderPreview();
  } else if (role === "lch-del") {
    state.builder.launchers.splice(idx, 1);
    renderBuilderLaunchers();
    scheduleLiveBuilderPreview();
  } else if (role === "lch-pick") {
    const l = state.builder.launchers[idx];
    startMapPick(`launcher ${l.id}`, (x, y) => {
      l.x = x;
      l.y = y;
    });
  } else if (role === "rad-del") {
    state.builder.radars.splice(idx, 1);
    renderBuilderRadars();
    scheduleLiveBuilderPreview();
  } else if (role === "rad-pick") {
    const r = state.builder.radars[idx];
    startMapPick(`radar ${r.id}`, (x, y) => {
      r.x = x;
      r.y = y;
    });
  }
});

el("add-site-btn").addEventListener("click", () => {
  const n = state.builder.sites.length + 1;
  const types = Object.keys(SITE_TYPE_LABELS);
  const stype = types[(n - 1) % types.length];
  state.builder.sites.push({
    id: `S${n}`,
    type: stype,
    name: `${SITE_TYPE_LABELS[stype]} ${n}`,
    value: state.siteTypeDefaults[stype] ?? 500,
    x: (n % 2 === 0 ? 1 : -1) * 25 * Math.ceil(n / 2),
    y: 20,
  });
  renderBuilderLists();
  scheduleLiveBuilderPreview();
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
  scheduleLiveBuilderPreview();
});

el("add-launcher-btn").addEventListener("click", () => {
  const n = state.builder.launchers.length + 1;
  state.builder.launchers.push({
    id: `L${n}`,
    x: (n - 1) * 25 - 20,
    y: 0,
    magazine: 10,
    reload_time: 4,
    engagement_range: 150,
  });
  renderBuilderLaunchers();
  scheduleLiveBuilderPreview();
});

el("add-radar-btn").addEventListener("click", () => {
  const n = state.builder.radars.length + 1;
  state.builder.radars.push({
    id: `R${n}`,
    x: 0,
    y: (n - 1) * 25,
    max_range: 320,
    detection_probability: 0.95,
    max_tracks: 25,
  });
  renderBuilderRadars();
  scheduleLiveBuilderPreview();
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

el("save-scenario-btn").addEventListener("click", async () => {
  el("save-scenario-btn").disabled = true;
  try {
    const saved = await saveCustomScenario(collectBuilderPayload());
    await loadMetadata(saved.filename);
    setStatus(`Saved custom scenario ${saved.filename}`);
  } catch (err) {
    setStatus(`Save error: ${err.message}`);
  } finally {
    el("save-scenario-btn").disabled = false;
  }
});

el("run-custom-btn").addEventListener("click", async () => {
  stopPlayback();
  el("run-custom-btn").disabled = true;
  setStatus("Running custom scenario...");
  try {
    const customPayload = collectBuilderPayload();
    const data = await runSimulation({
      scenario_name: el("scenario-select").value || "mixed_salvo.yaml",
      custom_scenario: customPayload,
      policy: el("policy-select").value,
      objective: el("objective-select").value,
      doctrine: customPayload.doctrine,
      salvo_size: customPayload.salvo_size,
      seed: Number(el("seed-input").value) || 42,
      dt: 0.25,
      frame_stride: 4,
    });
    playSimResult(data);
  } catch (err) {
    setStatus(`Error: ${err.message}`);
  } finally {
    el("run-custom-btn").disabled = false;
  }
});

el("delete-scenario-btn").addEventListener("click", async () => {
  const filename = el("scenario-select").value;
  if (!filename) return;
  try {
    await deleteCustomScenario(filename);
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
    const data = await runSimulation({
      scenario_name: el("scenario-select").value,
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
    const payload = {
      scenario_name: el("scenario-select").value,
      policy_a: el("policy-select").value,
      policy_b: el("compare-policy-select").value,
      objective: el("objective-select").value,
      seed: Number(el("seed-input").value) || 42,
    };
    if (state.builderOpen) {
      payload.custom_scenario = collectBuilderPayload();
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
