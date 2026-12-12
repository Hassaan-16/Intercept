/**
 * Interactive 2D tactical radar & Weapon-Target Assignment plot for the Landing Hero.
 * Demonstrates real WTA re-assignment across the objective presets without any decorative filler.
 */

const MODE_SOLUTIONS = {
  balanced: {
    label: "Balanced (α=0.6, β=0.3, γ=0.1)",
    assignments: [
      { from: "L1", to: "T1", pk: 0.78 },
      { from: "L2", to: "T2", pk: 0.84 },
      { from: "L3", to: "T3", pk: 0.81 },
    ],
    stats: { prevented: "94.2%", cost: "6.0", lossDestroyed: "200" },
    note: "Engages HQ-bound ICBM, Airstrip cruise missile, and Base fighter; withholds fire on distant low-damage drone.",
  },
  maximise_defence: {
    label: "Maximise defence (α=1.0, β=0.1, γ=0.0)",
    assignments: [
      { from: "L1", to: "T1", pk: 0.78 },
      { from: "L3", to: "T1", pk: 0.71 },
      { from: "L2", to: "T2", pk: 0.84 },
      { from: "L2", to: "T4", pk: 0.91 },
    ],
    stats: { prevented: "98.6%", cost: "8.0", lossDestroyed: "150" },
    note: "Cross-commits two batteries onto the HQ ballistic track (93.6% combined Pk) and clears all inbound leakers.",
  },
  minimise_cost: {
    label: "Minimise cost (α=0.3, β=1.0, γ=0.0)",
    assignments: [
      { from: "L1", to: "T1", pk: 0.78 },
      { from: "L2", to: "T2", pk: 0.84 },
    ],
    stats: { prevented: "81.5%", cost: "4.0", lossDestroyed: "140" },
    note: "Commits only high-exchange shots protecting Headquarters and Airstrip; preserves 85% of sector magazine.",
  },
  maximise_attacker_loss: {
    label: "Maximise attacker loss (α=0.2, β=0.1, γ=1.0)",
    assignments: [
      { from: "L1", to: "T1", pk: 0.78 },
      { from: "L3", to: "T3", pk: 0.81 },
      { from: "L2", to: "T2", pk: 0.84 },
    ],
    stats: { prevented: "94.2%", cost: "6.0", lossDestroyed: "200" },
    note: "Prioritises highest-value airframes (ICBM val 100, Fighter val 60, Cruise val 40) ignoring low-value UAS.",
  },
};

const SITES = [
  { id: "S1", label: "Command HQ", val: 1000, x: 0.48, y: 0.56 },
  { id: "S2", label: "Alpha Airstrip", val: 600, x: 0.72, y: 0.64 },
  { id: "S3", label: "West Base", val: 500, x: 0.25, y: 0.67 },
];

const LAUNCHERS = [
  { id: "L1", x: 0.46, y: 0.66, r: 0.36 },
  { id: "L2", x: 0.68, y: 0.54, r: 0.33 },
  { id: "L3", x: 0.30, y: 0.55, r: 0.33 },
];

const THREATS = [
  { id: "T1", label: "T1 · ICBM", sub: "7000 m/s → HQ", colorKey: "danger", x: 0.43, y: 0.17, tx: 0.48, ty: 0.56 },
  { id: "T2", label: "T2 · Cruise", sub: "300 m/s → Airstrip", colorKey: "warn", x: 0.84, y: 0.24, tx: 0.72, ty: 0.64 },
  { id: "T3", label: "T3 · Fighter", sub: "600 m/s → Base", colorKey: "fighter", x: 0.16, y: 0.25, tx: 0.25, ty: 0.67 },
  { id: "T4", label: "T4 · Drone", sub: "80 m/s → Airstrip", colorKey: "drone", x: 0.88, y: 0.48, tx: 0.72, ty: 0.64 },
];

function paletteForTheme(theme) {
  if (theme === "light") {
    return {
      bg: "#ffffff",
      grid: "rgba(15, 23, 42, 0.07)",
      ring: "rgba(3, 105, 161, 0.16)",
      launcherRing: "rgba(21, 128, 61, 0.22)",
      text: "#0f172a",
      muted: "#526071",
      accent: "#0369a1",
      launcher: "#166534",
      site: "#854d0e",
      danger: "#9f1239",
      warn: "#9a3412",
      fighter: "#881337",
      drone: "#3f6212",
      trackBg: "rgba(245, 247, 250, 0.92)",
      trackBorder: "rgba(15, 23, 42, 0.14)",
    };
  }
  if (theme === "dark") {
    return {
      bg: "#18181a",
      grid: "rgba(242, 242, 243, 0.06)",
      ring: "rgba(242, 242, 243, 0.10)",
      launcherRing: "rgba(76, 195, 138, 0.22)",
      text: "#f2f2f3",
      muted: "#94949c",
      accent: "#52a8ff",
      launcher: "#4cc38a",
      site: "#eab308",
      danger: "#e5484d",
      warn: "#f59e0b",
      fighter: "#fb7185",
      drone: "#a3e635",
      trackBg: "rgba(18, 18, 19, 0.88)",
      trackBorder: "rgba(242, 242, 243, 0.14)",
    };
  }
  return {
    bg: "#11161e",
    grid: "rgba(230, 237, 245, 0.06)",
    ring: "rgba(56, 189, 248, 0.13)",
    launcherRing: "rgba(52, 211, 153, 0.22)",
    text: "#edf2f7",
    muted: "#8fa0b5",
    accent: "#38bdf8",
    launcher: "#34d399",
    site: "#eab308",
    danger: "#f43f5e",
    warn: "#f59e0b",
    fighter: "#fb7185",
    drone: "#a3e635",
    trackBg: "rgba(11, 14, 19, 0.88)",
    trackBorder: "rgba(230, 237, 245, 0.14)",
  };
}

export class HeroEngagementPlot {
  constructor(canvas, readoutEls) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.readoutEls = readoutEls;
    this.mode = "balanced";
    this.theme = "default";
    this.animProgress = 1;
    this._raf = null;

    this._onResize = () => this.draw();
    window.addEventListener("resize", this._onResize);
  }

  setTheme(theme) {
    this.theme = theme;
    this.draw();
  }

  setMode(mode) {
    if (!MODE_SOLUTIONS[mode]) return;
    this.mode = mode;
    this.animProgress = 0;
    this._updateReadouts();
    this._animateTransition();
  }

  _updateReadouts() {
    const sol = MODE_SOLUTIONS[this.mode];
    if (!sol || !this.readoutEls) return;
    if (this.readoutEls.prevented) this.readoutEls.prevented.textContent = sol.stats.prevented;
    if (this.readoutEls.cost) this.readoutEls.cost.textContent = sol.stats.cost;
    if (this.readoutEls.loss) this.readoutEls.loss.textContent = sol.stats.lossDestroyed;
    if (this.readoutEls.note) this.readoutEls.note.textContent = sol.note;
  }

  _animateTransition() {
    if (this._raf) cancelAnimationFrame(this._raf);
    const start = performance.now();
    const duration = 380;
    const tick = (now) => {
      const raw = Math.min(1, (now - start) / duration);
      // cubic-bezier(0.22, 1, 0.36, 1) approximation
      this.animProgress = 1 - Math.pow(1 - raw, 3);
      this.draw();
      if (raw < 1) {
        this._raf = requestAnimationFrame(tick);
      }
    };
    this._raf = requestAnimationFrame(tick);
  }

  draw() {
    if (!this.canvas) return;
    const rect = this.canvas.getBoundingClientRect();
    if (rect.width < 10 || rect.height < 10) return;

    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    this.canvas.width = Math.round(rect.width * dpr);
    this.canvas.height = Math.round(rect.height * dpr);

    const ctx = this.ctx;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const w = rect.width;
    const h = rect.height;
    const pal = paletteForTheme(this.theme);

    ctx.fillStyle = pal.bg;
    ctx.fillRect(0, 0, w, h);

    // Subtle orthogonal coordinate grid (40px)
    ctx.strokeStyle = pal.grid;
    ctx.lineWidth = 1;
    const step = 40;
    ctx.beginPath();
    for (let x = step; x < w; x += step) {
      ctx.moveTo(x + 0.5, 0);
      ctx.lineTo(x + 0.5, h);
    }
    for (let y = step; y < h; y += step) {
      ctx.moveTo(0, y + 0.5);
      ctx.lineTo(w, y + 0.5);
    }
    ctx.stroke();

    // Sector radar sweep arcs centered around HQ
    const cx = w * 0.48;
    const cy = h * 0.60;
    ctx.strokeStyle = pal.ring;
    for (const rFrac of [0.22, 0.40, 0.58]) {
      ctx.beginPath();
      ctx.arc(cx, cy, Math.min(w, h) * rFrac, Math.PI * 1.05, Math.PI * 1.95);
      ctx.stroke();
    }

    // Launcher engagement envelopes
    ctx.strokeStyle = pal.launcherRing;
    ctx.setLineDash([4, 4]);
    for (const l of LAUNCHERS) {
      ctx.beginPath();
      ctx.arc(l.x * w, l.y * h, l.r * Math.min(w, h), 0, Math.PI * 2);
      ctx.stroke();
    }
    ctx.setLineDash([]);

    // Threat projected trajectories (thin dashed)
    for (const t of THREATS) {
      const col = pal[t.colorKey];
      ctx.strokeStyle = col;
      ctx.globalAlpha = 0.28;
      ctx.setLineDash([3, 4]);
      ctx.beginPath();
      ctx.moveTo(t.x * w, t.y * h);
      ctx.lineTo(t.tx * w, t.ty * h);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.globalAlpha = 1;
    }

    // Active WTA assignment vectors for selected objective mode
    const sol = MODE_SOLUTIONS[this.mode] || MODE_SOLUTIONS.balanced;
    for (const pair of sol.assignments) {
      const l = LAUNCHERS.find((item) => item.id === pair.from);
      const t = THREATS.find((item) => item.id === pair.to);
      if (!l || !t) continue;

      const x1 = l.x * w;
      const y1 = l.y * h;
      const ix = (t.x * 0.72 + t.tx * 0.28) * w;
      const iy = (t.y * 0.72 + t.ty * 0.28) * h;
      const curX = x1 + (ix - x1) * this.animProgress;
      const curY = y1 + (iy - y1) * this.animProgress;

      ctx.strokeStyle = pal.accent;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(x1, y1);
      ctx.lineTo(curX, curY);
      ctx.stroke();

      // Intercept reticle at predicted intercept point
      if (this.animProgress > 0.65) {
        ctx.strokeStyle = pal.accent;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(ix, iy, 6, 0, Math.PI * 2);
        ctx.stroke();

        ctx.font = "500 11px 'IBM Plex Mono', Consolas, monospace";
        ctx.fillStyle = pal.accent;
        ctx.fillText(`Pk ${pair.pk.toFixed(2)}`, ix + 10, iy + 4);
      }
    }
    ctx.lineWidth = 1;

    // Defended sites (squares with amber perimeter)
    for (const s of SITES) {
      const sx = s.x * w;
      const sy = s.y * h;
      ctx.fillStyle = pal.site;
      ctx.fillRect(sx - 5, sy - 5, 10, 10);
      ctx.strokeStyle = pal.site;
      ctx.strokeRect(sx - 9, sy - 9, 18, 18);

      ctx.font = "500 12px 'IBM Plex Sans', Inter, sans-serif";
      ctx.fillStyle = pal.text;
      ctx.fillText(s.label, sx - 28, sy + 24);
      ctx.font = "400 11px 'IBM Plex Mono', Consolas, monospace";
      ctx.fillStyle = pal.muted;
      ctx.fillText(`Val ${s.val}`, sx - 22, sy + 38);
    }

    // Launchers (triangles / batteries)
    for (const l of LAUNCHERS) {
      const lx = l.x * w;
      const ly = l.y * h;
      ctx.fillStyle = pal.launcher;
      ctx.beginPath();
      ctx.moveTo(lx, ly - 6);
      ctx.lineTo(lx + 6, ly + 5);
      ctx.lineTo(lx - 6, ly + 5);
      ctx.closePath();
      ctx.fill();

      ctx.font = "500 11px 'IBM Plex Mono', Consolas, monospace";
      ctx.fillStyle = pal.launcher;
      ctx.fillText(l.id, lx + 9, ly + 4);
    }

    // Threat markers + crisp callout tags
    for (const t of THREATS) {
      const tx = t.x * w;
      const ty = t.y * h;
      const col = pal[t.colorKey];

      ctx.fillStyle = col;
      ctx.beginPath();
      ctx.moveTo(tx, ty - 6);
      ctx.lineTo(tx + 6, ty);
      ctx.lineTo(tx, ty + 6);
      ctx.lineTo(tx - 6, ty);
      ctx.closePath();
      ctx.fill();

      const boxW = 128;
      const boxH = 36;
      const bx = tx + 10 + boxW > w - 8 ? tx - boxW - 10 : tx + 10;
      const by = ty - 18;

      ctx.fillStyle = pal.trackBg;
      ctx.strokeStyle = pal.trackBorder;
      ctx.beginPath();
      ctx.roundRect(bx, by, boxW, boxH, 6);
      ctx.fill();
      ctx.stroke();

      ctx.font = "500 12px 'IBM Plex Mono', Consolas, monospace";
      ctx.fillStyle = pal.text;
      ctx.fillText(t.label, bx + 8, by + 15);
      ctx.font = "400 11px 'IBM Plex Sans', Inter, sans-serif";
      ctx.fillStyle = pal.muted;
      ctx.fillText(t.sub, bx + 8, by + 30);
    }
  }
}
