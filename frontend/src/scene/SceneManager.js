import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const THREAT_COLORS = {
  ICBM: 0xf43f5e,
  CRUISE: 0xf59e0b,
  DRONE: 0xa3e635,
  FIGHTER: 0xfb7185,
};

const SCENE_THEMES = {
  default: {
    bg: 0x0b0e13,
    plane: 0x0d1219,
    gridCenter: 0x263244,
    gridLine: 0x161f2c,
    siteIntact: 0xeab308,
    siteHit: 0xf43f5e,
    launcher: 0x34d399,
    radar: 0x60a5fa,
    interceptor: 0x38bdf8,
    seeker: 0xe0f2fe,
    pickColor: 0x38bdf8,
    spriteBg: "rgba(11, 14, 19, 0.92)",
    spriteText: "#edf2f7",
    spriteSite: "#facc15",
    spriteLauncher: "#34d399",
    spriteRadar: "#60a5fa",
  },
  dark: {
    // True black + military green + olive green + radar phosphor green
    bg: 0x040704,
    plane: 0x070d07,
    gridCenter: 0x39d353,
    gridLine: 0x182b17,
    siteIntact: 0xb5c952,
    siteHit: 0xfb7185,
    launcher: 0x76a832,
    radar: 0x39d353,
    interceptor: 0x4ade80,
    seeker: 0xd9f99d,
    pickColor: 0x39d353,
    spriteBg: "rgba(6, 12, 6, 0.94)",
    spriteText: "#ebf7e8",
    spriteSite: "#c7db63",
    spriteLauncher: "#94c947",
    spriteRadar: "#39d353",
  },
  light: {
    bg: 0xeef2f6,
    plane: 0xe4eaf1,
    gridCenter: 0xaab8ca,
    gridLine: 0xcbd5e1,
    siteIntact: 0xb45309,
    siteHit: 0xbe123c,
    launcher: 0x166534,
    radar: 0x0369a1,
    interceptor: 0x0284c7,
    seeker: 0x0f172a,
    pickColor: 0x0369a1,
    spriteBg: "rgba(255, 255, 255, 0.95)",
    spriteText: "#0f172a",
    spriteSite: "#854d0e",
    spriteLauncher: "#166534",
    spriteRadar: "#0369a1",
  },
};

function toThree(pos) {
  return new THREE.Vector3(
    Number(pos?.[0]) || 0,
    Number(pos?.[2]) || 0,
    -(Number(pos?.[1]) || 0)
  );
}

function makeTextSprite(
  label,
  sublabel = "",
  themePal = SCENE_THEMES.default,
  borderColor = null,
  compact = false
) {
  const canvas = document.createElement("canvas");
  canvas.width = compact ? 280 : 360;
  canvas.height = compact ? 74 : 88;
  const ctx = canvas.getContext("2d");
  const stroke = borderColor || themePal.spriteSite;

  ctx.fillStyle = themePal.spriteBg;
  ctx.strokeStyle = stroke;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.roundRect(4, 4, canvas.width - 8, canvas.height - 8, 8);
  ctx.fill();
  ctx.stroke();

  ctx.font = compact
    ? "500 20px 'IBM Plex Sans', Inter, Segoe UI, sans-serif"
    : "500 23px 'IBM Plex Sans', Inter, Segoe UI, sans-serif";
  ctx.fillStyle = themePal.spriteText;
  ctx.fillText(label.slice(0, 24), 14, compact ? 31 : 38);

  if (sublabel) {
    ctx.font = compact
      ? "500 16px 'IBM Plex Mono', Consolas, monospace"
      : "500 18px 'IBM Plex Mono', Consolas, monospace";
    ctx.fillStyle = stroke;
    ctx.fillText(sublabel.slice(0, 28), 14, compact ? 55 : 66);
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  const mat = new THREE.SpriteMaterial({
    map: tex,
    transparent: true,
    depthTest: false,
  });
  const sprite = new THREE.Sprite(mat);
  sprite.scale.set(compact ? 23 : 30, compact ? 6.1 : 7.5, 1);
  return sprite;
}

export class SceneManager {
  constructor(container) {
    this.container = container;
    this.themeName = "default";
    this.theme = SCENE_THEMES.default;
    this._lastScenario = null;
    this._lastShowVectors = false;

    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(this.theme.bg);
    this.scene.fog = new THREE.FogExp2(this.theme.bg, 0.00085);

    const w = Math.max(container.clientWidth, 1);
    const h = Math.max(container.clientHeight, 1);
    this.camera = new THREE.PerspectiveCamera(48, w / h, 0.5, 4500);
    this.camera.position.set(180, 175, 265);

    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setSize(w, h);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    container.appendChild(this.renderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.06;
    this.controls.maxDistance = 1500;

    this.groundGroup = new THREE.Group();
    this.staticGroup = new THREE.Group();
    this.previewVectorsGroup = new THREE.Group();
    this.dynamicGroup = new THREE.Group();
    this.trailsGroup = new THREE.Group();
    this.fxGroup = new THREE.Group();
    this.scene.add(
      this.groundGroup,
      this.staticGroup,
      this.previewVectorsGroup,
      this.trailsGroup,
      this.dynamicGroup,
      this.fxGroup
    );

    this._setupLights();
    this._setupGround();

    this._trailMap = new Map();
    this._siteRings = new Map();
    this._activeFx = [];

    this._raycaster = new THREE.Raycaster();
    this._groundMathPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    this._pickCallback = null;
    this._pointerDownPos = null;
    this._pickCursorMesh = this._createPickCursor();
    this.scene.add(this._pickCursorMesh);
    this._bindPointerPicking();

    this._onResize = () => this.resize();
    window.addEventListener("resize", this._onResize);
    this._animate();
  }

  _setupLights() {
    this.scene.add(new THREE.AmbientLight(0xffffff, 0.75));
    const dir = new THREE.DirectionalLight(0xffffff, 0.88);
    dir.position.set(200, 320, 160);
    this.scene.add(dir);
  }

  _setupGround() {
    this._clearGroup(this.groundGroup);
    const grid = new THREE.GridHelper(
      700,
      35,
      this.theme.gridCenter,
      this.theme.gridLine
    );
    this.groundGroup.add(grid);

    const plane = new THREE.Mesh(
      new THREE.PlaneGeometry(700, 700),
      new THREE.MeshBasicMaterial({ color: this.theme.plane, side: THREE.DoubleSide })
    );
    plane.rotation.x = -Math.PI / 2;
    plane.position.y = -0.2;
    this.groundGroup.add(plane);
  }

  setTheme(themeName) {
    const next = SCENE_THEMES[themeName] ? themeName : "default";
    this.themeName = next;
    this.theme = SCENE_THEMES[next];

    this.scene.background = new THREE.Color(this.theme.bg);
    this.scene.fog = new THREE.FogExp2(this.theme.bg, 0.00085);
    this._setupGround();

    if (this._pickCursorMesh) {
      this._pickCursorMesh.children.forEach((c) => {
        if (c.material) c.material.color.setHex(this.theme.pickColor);
      });
    }

    if (this._lastScenario) {
      this.loadScenarioAssets(this._lastScenario, {
        showWaveVectors: this._lastShowVectors,
      });
    }
  }

  _createPickCursor() {
    const group = new THREE.Group();
    const ring = new THREE.Mesh(
      new THREE.RingGeometry(4.5, 6.2, 32),
      new THREE.MeshBasicMaterial({
        color: this.theme.pickColor,
        side: THREE.DoubleSide,
        transparent: true,
        opacity: 0.85,
      })
    );
    ring.rotation.x = -Math.PI / 2;
    ring.position.y = 0.35;
    group.add(ring);

    const pin = new THREE.Mesh(
      new THREE.ConeGeometry(2.2, 7, 12),
      new THREE.MeshBasicMaterial({ color: this.theme.pickColor, wireframe: true })
    );
    pin.rotation.x = Math.PI;
    pin.position.y = 4.2;
    group.add(pin);

    group.visible = false;
    return group;
  }

  _eventToGroundPoint(clientX, clientY) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2(
      ((clientX - rect.left) / Math.max(rect.width, 1)) * 2 - 1,
      -((clientY - rect.top) / Math.max(rect.height, 1)) * 2 + 1
    );
    this._raycaster.setFromCamera(ndc, this.camera);
    const target = new THREE.Vector3();
    const hit = this._raycaster.ray.intersectPlane(this._groundMathPlane, target);
    if (!hit) return null;
    const clampedX = Math.max(-340, Math.min(340, target.x));
    const clampedZ = Math.max(-340, Math.min(340, target.z));
    return new THREE.Vector3(clampedX, 0, clampedZ);
  }

  _bindPointerPicking() {
    const dom = this.renderer.domElement;
    dom.addEventListener("pointermove", (e) => {
      if (!this._pickCallback) return;
      const pt = this._eventToGroundPoint(e.clientX, e.clientY);
      if (pt) {
        this._pickCursorMesh.position.copy(pt);
        this._pickCursorMesh.visible = true;
      }
    });

    dom.addEventListener("pointerdown", (e) => {
      if (!this._pickCallback || e.button !== 0) return;
      this._pointerDownPos = { x: e.clientX, y: e.clientY };
    });

    dom.addEventListener("pointerup", (e) => {
      if (!this._pickCallback || !this._pointerDownPos || e.button !== 0) return;
      const dx = e.clientX - this._pointerDownPos.x;
      const dy = e.clientY - this._pointerDownPos.y;
      this._pointerDownPos = null;
      if (Math.hypot(dx, dy) > 6) return;

      const pt = this._eventToGroundPoint(e.clientX, e.clientY);
      if (!pt) return;
      const simPos = [Math.round(pt.x), Math.round(-pt.z), 0];
      const cb = this._pickCallback;
      this.cancelMapPick();
      cb(simPos);
    });
  }

  enableMapPick(callback) {
    this._pickCallback = callback;
    this.renderer.domElement.style.cursor = "crosshair";
  }

  cancelMapPick() {
    this._pickCallback = null;
    this._pickCursorMesh.visible = false;
    this.renderer.domElement.style.cursor = "";
  }

  _buildSiteMesh(site) {
    const group = new THREE.Group();
    const stype = String(site.type || "BASE").toUpperCase();
    const matMain = new THREE.MeshStandardMaterial({
      color: this.theme.siteIntact,
      roughness: 0.38,
      metalness: 0.3,
    });
    const matSecondary = new THREE.MeshStandardMaterial({
      color:
        this.themeName === "dark"
          ? 0x243b21
          : this.themeName === "light"
          ? 0x64748b
          : 0x334155,
      roughness: 0.6,
      metalness: 0.2,
    });

    if (stype === "AIRSTRIP") {
      const runway = new THREE.Mesh(new THREE.BoxGeometry(18, 0.6, 5), matSecondary);
      runway.position.y = 0.3;
      group.add(runway);

      const stripe = new THREE.Mesh(
        new THREE.BoxGeometry(15, 0.7, 0.5),
        new THREE.MeshBasicMaterial({ color: this.theme.siteIntact })
      );
      stripe.position.y = 0.35;
      group.add(stripe);

      const tower = new THREE.Mesh(new THREE.BoxGeometry(2.4, 6.5, 2.4), matMain);
      tower.position.set(-5, 3.25, -4);
      group.add(tower);
    } else if (stype === "HEADQUARTERS") {
      const base = new THREE.Mesh(new THREE.CylinderGeometry(6.5, 7.5, 3.2, 6), matMain);
      base.position.y = 1.6;
      group.add(base);

      const upper = new THREE.Mesh(new THREE.CylinderGeometry(3.8, 4.6, 3.0, 6), matMain);
      upper.position.y = 4.6;
      group.add(upper);

      const spire = new THREE.Mesh(new THREE.CylinderGeometry(0.35, 0.6, 5.5, 8), matMain);
      spire.position.y = 8.5;
      group.add(spire);
    } else if (stype === "POWER_PLANT") {
      const hall = new THREE.Mesh(new THREE.BoxGeometry(7, 4, 5), matSecondary);
      hall.position.set(-2, 2, 0);
      group.add(hall);

      const tower = new THREE.Mesh(new THREE.CylinderGeometry(2.2, 3.4, 7.5, 14), matMain);
      tower.position.set(3.5, 3.75, 0);
      group.add(tower);
    } else if (stype === "CITY") {
      const specs = [
        [-2.8, 10, -2.2],
        [2.4, 7.5, -1.8],
        [-0.5, 12.5, 2.0],
        [3.0, 6.0, 2.6],
      ];
      for (const [ox, h, oz] of specs) {
        const b = new THREE.Mesh(new THREE.BoxGeometry(2.8, h, 2.8), matMain);
        b.position.set(ox, h / 2, oz);
        group.add(b);
      }
    } else if (stype === "DEPOT") {
      for (const ox of [-2.8, 2.8]) {
        for (const oz of [-2.4, 2.4]) {
          const bunker = new THREE.Mesh(new THREE.BoxGeometry(4.2, 2.4, 3.2), matMain);
          bunker.position.set(ox, 1.2, oz);
          group.add(bunker);
        }
      }
    } else {
      const main = new THREE.Mesh(new THREE.BoxGeometry(7.5, 3.6, 7.5), matMain);
      main.position.y = 1.8;
      group.add(main);

      const dome = new THREE.Mesh(
        new THREE.SphereGeometry(2.6, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2),
        matSecondary
      );
      dome.position.y = 3.6;
      group.add(dome);
    }

    const ringMat = new THREE.MeshBasicMaterial({
      color: this.theme.siteIntact,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.65,
    });
    const ring = new THREE.Mesh(new THREE.RingGeometry(10.5, 11.8, 36), ringMat);
    ring.rotation.x = -Math.PI / 2;
    ring.position.y = 0.25;
    group.add(ring);
    this._siteRings.set(site.id, ringMat);

    const niceType = stype.charAt(0) + stype.slice(1).toLowerCase().replace(/_/g, " ");
    const label = makeTextSprite(
      `${site.name || site.id}`,
      `${niceType} · Val ${Math.round(site.value ?? 500)}`,
      this.theme,
      this.theme.spriteSite,
      false
    );
    label.position.set(0, 15.5, 0);
    group.add(label);

    return group;
  }

  loadScenarioAssets(scenario, { showWaveVectors = false } = {}) {
    this._lastScenario = scenario;
    this._lastShowVectors = showWaveVectors;

    this._clearGroup(this.staticGroup);
    this._clearGroup(this.previewVectorsGroup);
    this._clearGroup(this.dynamicGroup);
    this._clearGroup(this.trailsGroup);
    this._clearGroup(this.fxGroup);
    this._trailMap.clear();
    this._siteRings.clear();
    this._activeFx = [];

    // 1. Defended Sites
    for (const s of scenario.sites || []) {
      const p = toThree(s.position);
      const siteGroup = this._buildSiteMesh(s);
      siteGroup.position.copy(p);
      this.staticGroup.add(siteGroup);
    }

    // 2. Radars + range domes + floating 3D radar label
    for (const r of scenario.radars || []) {
      const p = toThree(r.position);
      const rRange = Math.max(10, Number(r.max_range) || 300);

      const base = new THREE.Mesh(
        new THREE.CylinderGeometry(3.2, 4.8, 4.4, 8),
        new THREE.MeshStandardMaterial({
          color: this.theme.radar,
          roughness: 0.4,
          metalness: 0.35,
        })
      );
      base.position.copy(p).add(new THREE.Vector3(0, 2.2, 0));
      this.staticGroup.add(base);

      const dish = new THREE.Mesh(
        new THREE.SphereGeometry(2.6, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2),
        new THREE.MeshBasicMaterial({ color: this.theme.radar, wireframe: true })
      );
      dish.position.copy(p).add(new THREE.Vector3(0, 4.6, 0));
      this.staticGroup.add(dish);

      const domeGeo = new THREE.SphereGeometry(rRange, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2);
      const dome = new THREE.LineSegments(
        new THREE.WireframeGeometry(domeGeo),
        new THREE.LineBasicMaterial({
          color: this.theme.radar,
          transparent: true,
          opacity: this.themeName === "dark" ? 0.16 : this.themeName === "light" ? 0.18 : 0.12,
        })
      );
      dome.position.copy(p);
      this.staticGroup.add(dome);

      const rLabel = makeTextSprite(
        `Radar ${r.id || "R"}`,
        `${Math.round(rRange)} km · ${r.max_tracks ?? 25} trk`,
        this.theme,
        this.theme.spriteRadar,
        true
      );
      rLabel.position.copy(p).add(new THREE.Vector3(0, 10.5, 0));
      this.staticGroup.add(rLabel);
    }

    // 3. Launchers + engagement rings + floating 3D launcher label
    for (const l of scenario.launchers || []) {
      const p = toThree(l.position);
      const eRange = Math.max(5, Number(l.engagement_range) || 150);

      const box = new THREE.Mesh(
        new THREE.BoxGeometry(6, 4, 6),
        new THREE.MeshStandardMaterial({
          color: this.theme.launcher,
          roughness: 0.35,
          metalness: 0.3,
        })
      );
      box.position.copy(p).add(new THREE.Vector3(0, 2, 0));
      this.staticGroup.add(box);

      const ringGeo = new THREE.RingGeometry(Math.max(1, eRange - 0.9), eRange, 48);
      const ring = new THREE.Mesh(
        ringGeo,
        new THREE.MeshBasicMaterial({
          color: this.theme.launcher,
          side: THREE.DoubleSide,
          transparent: true,
          opacity: this.themeName === "dark" ? 0.32 : this.themeName === "light" ? 0.32 : 0.24,
        })
      );
      ring.rotation.x = -Math.PI / 2;
      ring.position.set(p.x, 0.2, p.z);
      this.staticGroup.add(ring);

      const lLabel = makeTextSprite(
        `Launcher ${l.id || "L"}`,
        `${l.magazine ?? 0} ammo · ${Math.round(eRange)} km`,
        this.theme,
        this.theme.spriteLauncher,
        true
      );
      lLabel.position.copy(p).add(new THREE.Vector3(0, 9.5, 0));
      this.staticGroup.add(lLabel);
    }

    // 4. Live Attacker Wave Previews (formation airframes + vector lines + wave badge)
    if (showWaveVectors && Array.isArray(scenario.waves)) {
      for (const w of scenario.waves) {
        const waveTime = Number(w.time) || 0;
        for (const t of w.threats || []) {
          const count = Number(t.count) || 0;
          if (!t.origin || !t.destination || count <= 0) continue;
          const orig = toThree(t.origin);
          const dest = toThree(t.destination);
          const color = THREAT_COLORS[t.type] ?? 0xf43f5e;
          const hexStr = `#${color.toString(16).padStart(6, "0")}`;

          // Render individual airframe formation markers up to 20 so count changes show live in 3D
          const visibleCount = Math.min(count, 20);
          const dirXZ = new THREE.Vector2(dest.x - orig.x, dest.z - orig.z);
          if (dirXZ.lengthSq() < 1e-4) dirXZ.set(1, 0);
          dirXZ.normalize();
          const perpXZ = new THREE.Vector2(-dirXZ.y, dirXZ.x);

          for (let m = 0; m < visibleCount; m++) {
            const rank = Math.floor((m + 1) / 2);
            const side = m % 2 === 1 ? 1 : -1;
            const offsetX = m === 0 ? 0 : perpXZ.x * side * rank * 4.5 - dirXZ.x * rank * 3.2;
            const offsetZ = m === 0 ? 0 : perpXZ.y * side * rank * 4.5 - dirXZ.y * rank * 3.2;

            const marker = new THREE.Mesh(
              new THREE.OctahedronGeometry(t.type === "ICBM" ? 3.2 : 2.5),
              new THREE.MeshBasicMaterial({ color })
            );
            marker.position.set(orig.x + offsetX, orig.y, orig.z + offsetZ);
            this.previewVectorsGroup.add(marker);
          }

          const targetTag = t.target_site ? ` → ${t.target_site}` : "";
          const waveBadge = makeTextSprite(
            `${count}× ${t.type}${targetTag}`,
            `T+${waveTime}s`,
            this.theme,
            hexStr,
            true
          );
          waveBadge.position.copy(orig).add(new THREE.Vector3(0, 10, 0));
          this.previewVectorsGroup.add(waveBadge);

          const pts = [];
          if (t.type === "ICBM") {
            const steps = 24;
            for (let k = 0; k <= steps; k++) {
              const f = k / steps;
              const x = orig.x + (dest.x - orig.x) * f;
              const z = orig.z + (dest.z - orig.z) * f;
              const arcH = Math.max(orig.y, 50);
              const y = orig.y * (1 - f) + dest.y * f + 4 * arcH * f * (1 - f);
              pts.push(new THREE.Vector3(x, y, z));
            }
          } else {
            pts.push(orig, dest);
          }

          const lineGeo = new THREE.BufferGeometry().setFromPoints(pts);
          const line = new THREE.Line(
            lineGeo,
            new THREE.LineDashedMaterial({
              color,
              dashSize: 6,
              gapSize: 4,
              transparent: true,
              opacity: this.themeName === "light" ? 0.75 : 0.62,
            })
          );
          line.computeLineDistances();
          this.previewVectorsGroup.add(line);
        }
      }
    }
  }

  renderFrame(frame, prevFrameEvents = []) {
    this._lastShowVectors = false;
    this._clearGroup(this.previewVectorsGroup);
    this._clearGroup(this.dynamicGroup);

    for (const s of frame.sites || []) {
      const ringMat = this._siteRings.get(s.id);
      if (ringMat) {
        ringMat.color.setHex(s.hits > 0 ? this.theme.siteHit : this.theme.siteIntact);
        ringMat.opacity = s.hits > 0 ? 0.9 : 0.65;
      }
    }

    for (const t of frame.threats || []) {
      const p = toThree(t.pos);
      const color = THREAT_COLORS[t.type] ?? 0xf43f5e;
      const radius = t.type === "ICBM" ? 3.2 : t.type === "FIGHTER" ? 2.6 : 2.1;
      const mesh = new THREE.Mesh(
        new THREE.OctahedronGeometry(radius),
        new THREE.MeshBasicMaterial({ color })
      );
      mesh.position.copy(p);
      this.dynamicGroup.add(mesh);
      this._appendTrail(t.id, p, color);
    }

    for (const i of frame.interceptors || []) {
      const p = toThree(i.pos);
      const color = i.seeker ? this.theme.seeker : this.theme.interceptor;
      const mesh = new THREE.Mesh(
        new THREE.SphereGeometry(i.seeker ? 2.2 : 1.7, 10, 10),
        new THREE.MeshBasicMaterial({ color })
      );
      mesh.position.copy(p);
      this.dynamicGroup.add(mesh);
      this._appendTrail(i.id, p, this.theme.interceptor);
    }

    for (const ev of prevFrameEvents) {
      if ((ev.type === "kill" || ev.type === "leak") && ev.position) {
        this.spawnBurst(
          toThree(ev.position),
          ev.type === "kill" ? this.theme.interceptor : this.theme.siteHit
        );
      }
    }
  }

  resetTrails() {
    this._clearGroup(this.trailsGroup);
    this._trailMap.clear();
  }

  _appendTrail(id, point, color) {
    let pts = this._trailMap.get(id);
    if (!pts) {
      pts = [];
      this._trailMap.set(id, pts);
    }
    const last = pts[pts.length - 1];
    if (!last || last.distanceTo(point) > 1.0) {
      pts.push(point.clone());
      if (pts.length > 60) pts.shift();
    }
    if (pts.length >= 2) {
      const geo = new THREE.BufferGeometry().setFromPoints(pts);
      const line = new THREE.Line(
        geo,
        new THREE.LineBasicMaterial({
          color,
          transparent: true,
          opacity: this.themeName === "light" ? 0.65 : 0.52,
        })
      );
      this.dynamicGroup.add(line);
    }
  }

  spawnBurst(position, color) {
    const mesh = new THREE.Mesh(
      new THREE.SphereGeometry(1, 12, 12),
      new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.88, wireframe: true })
    );
    mesh.position.copy(position);
    this.fxGroup.add(mesh);
    this._activeFx.push({ mesh, age: 0, maxAge: 28 });
  }

  _clearGroup(group) {
    while (group.children.length > 0) {
      const child = group.children[0];
      group.remove(child);
      if (child.children && child.children.length > 0) {
        this._clearGroup(child);
      }
      if (child.geometry) child.geometry.dispose();
      if (child.material) {
        const mats = Array.isArray(child.material) ? child.material : [child.material];
        for (const m of mats) {
          if (m.map) m.map.dispose();
          m.dispose();
        }
      }
    }
  }

  resize() {
    const w = Math.max(this.container.clientWidth, 1);
    const h = Math.max(this.container.clientHeight, 1);
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    this.renderer.setSize(w, h);
  }

  _animate() {
    requestAnimationFrame(() => this._animate());
    this.controls.update();

    for (let i = this._activeFx.length - 1; i >= 0; i--) {
      const fx = this._activeFx[i];
      fx.age += 1;
      const scale = 1 + fx.age * 0.45;
      fx.mesh.scale.set(scale, scale, scale);
      fx.mesh.material.opacity = Math.max(0, 1 - fx.age / fx.maxAge);
      if (fx.age >= fx.maxAge) {
        this.fxGroup.remove(fx.mesh);
        fx.mesh.geometry.dispose();
        fx.mesh.material.dispose();
        this._activeFx.splice(i, 1);
      }
    }

    this.renderer.render(this.scene, this.camera);
  }
}
