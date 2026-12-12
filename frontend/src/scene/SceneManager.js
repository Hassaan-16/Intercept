import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const THREAT_COLORS = {
  ICBM: 0xf43f5e,
  CRUISE: 0xf59e0b,
  DRONE: 0xa3e635,
  FIGHTER: 0xfb7185,
};

const SITE_COLOR_INTACT = 0xeab308;
const SITE_COLOR_HIT = 0xf43f5e;

/**
 * Coordinates conversion: simulation uses (X=East, Y=North, Z=Up) in km.
 * Three.js uses (X=East, Y=Up, Z=South). Scale 1 unit = 1 km.
 */
function toThree(pos) {
  return new THREE.Vector3(pos[0], pos[2] || 0, -pos[1]);
}

function makeTextSprite(label, sublabel = "", accentHex = "#eab308") {
  const canvas = document.createElement("canvas");
  canvas.width = 320;
  canvas.height = 80;
  const ctx = canvas.getContext("2d");

  ctx.fillStyle = "rgba(11, 14, 19, 0.86)";
  ctx.strokeStyle = accentHex;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.roundRect(6, 6, 308, 68, 6);
  ctx.fill();
  ctx.stroke();

  ctx.font = "bold 22px Consolas, monospace";
  ctx.fillStyle = "#e6edf5";
  ctx.fillText(label.slice(0, 22), 18, 36);

  if (sublabel) {
    ctx.font = "17px Consolas, monospace";
    ctx.fillStyle = accentHex;
    ctx.fillText(sublabel.slice(0, 28), 18, 60);
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  const mat = new THREE.SpriteMaterial({ map: tex, transparent: true, depthTest: false });
  const sprite = new THREE.Sprite(mat);
  sprite.scale.set(28, 7, 1);
  return sprite;
}

export class SceneManager {
  constructor(container) {
    this.container = container;
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x0b0e13);
    this.scene.fog = new THREE.FogExp2(0x0b0e13, 0.00095);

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
    this.controls.maxDistance = 1400;

    this._setupLights();
    this._setupGround();

    this.staticGroup = new THREE.Group();
    this.previewVectorsGroup = new THREE.Group();
    this.dynamicGroup = new THREE.Group();
    this.trailsGroup = new THREE.Group();
    this.fxGroup = new THREE.Group();
    this.scene.add(
      this.staticGroup,
      this.previewVectorsGroup,
      this.trailsGroup,
      this.dynamicGroup,
      this.fxGroup
    );

    this._trailMap = new Map();
    this._siteRings = new Map();
    this._activeFx = [];

    // Interactive map picker state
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
    this.scene.add(new THREE.AmbientLight(0xdbeafe, 0.68));
    const dir = new THREE.DirectionalLight(0xffffff, 0.92);
    dir.position.set(200, 320, 160);
    this.scene.add(dir);
  }

  _setupGround() {
    const grid = new THREE.GridHelper(700, 35, 0x263244, 0x161f2c);
    this.scene.add(grid);

    const plane = new THREE.Mesh(
      new THREE.PlaneGeometry(700, 700),
      new THREE.MeshBasicMaterial({ color: 0x0d1219, side: THREE.DoubleSide })
    );
    plane.rotation.x = -Math.PI / 2;
    plane.position.y = -0.2;
    this.scene.add(plane);
  }

  _createPickCursor() {
    const group = new THREE.Group();
    const ring = new THREE.Mesh(
      new THREE.RingGeometry(4.5, 6.2, 32),
      new THREE.MeshBasicMaterial({
        color: 0x38bdf8,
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
      new THREE.MeshBasicMaterial({ color: 0x38bdf8, wireframe: true })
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
      if (Math.hypot(dx, dy) > 6) return; // Was an orbit camera drag, ignore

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
      color: SITE_COLOR_INTACT,
      roughness: 0.35,
      metalness: 0.35,
    });
    const matDark = new THREE.MeshStandardMaterial({
      color: 0x334155,
      roughness: 0.6,
      metalness: 0.2,
    });

    if (stype === "AIRSTRIP") {
      // Runway strip + centerline + control tower
      const runway = new THREE.Mesh(new THREE.BoxGeometry(18, 0.6, 5), matDark);
      runway.position.y = 0.3;
      group.add(runway);

      const stripe = new THREE.Mesh(
        new THREE.BoxGeometry(15, 0.7, 0.5),
        new THREE.MeshBasicMaterial({ color: SITE_COLOR_INTACT })
      );
      stripe.position.y = 0.35;
      group.add(stripe);

      const tower = new THREE.Mesh(new THREE.BoxGeometry(2.4, 6.5, 2.4), matMain);
      tower.position.set(-5, 3.25, -4);
      group.add(tower);
    } else if (stype === "HEADQUARTERS") {
      // Stepped hexagonal citadel + command spire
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
      const hall = new THREE.Mesh(new THREE.BoxGeometry(7, 4, 5), matDark);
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
      // Standard BASE compound
      const main = new THREE.Mesh(new THREE.BoxGeometry(7.5, 3.6, 7.5), matMain);
      main.position.y = 1.8;
      group.add(main);

      const dome = new THREE.Mesh(new THREE.SphereGeometry(2.6, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2), matDark);
      dome.position.y = 3.6;
      group.add(dome);
    }

    // Perimeter protection ring
    const ringMat = new THREE.MeshBasicMaterial({
      color: SITE_COLOR_INTACT,
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.55,
    });
    const ring = new THREE.Mesh(new THREE.RingGeometry(10.5, 11.8, 36), ringMat);
    ring.rotation.x = -Math.PI / 2;
    ring.position.y = 0.25;
    group.add(ring);
    this._siteRings.set(site.id, ringMat);

    // Floating identification badge
    const shortType = stype.slice(0, 4);
    const label = makeTextSprite(
      `${site.name || site.id}`,
      `${shortType} · VAL ${Math.round(site.value ?? 500)}`
    );
    label.position.set(0, 15, 0);
    group.add(label);

    return group;
  }

  loadScenarioAssets(scenario, { showWaveVectors = false } = {}) {
    this._clearGroup(this.staticGroup);
    this._clearGroup(this.previewVectorsGroup);
    this._clearGroup(this.dynamicGroup);
    this._clearGroup(this.trailsGroup);
    this._clearGroup(this.fxGroup);
    this._trailMap.clear();
    this._siteRings.clear();
    this._activeFx = [];

    // Defended Sites (HQ, Airstrip, Base, etc.)
    for (const s of scenario.sites || []) {
      const p = toThree(s.position);
      const siteGroup = this._buildSiteMesh(s);
      siteGroup.position.copy(p);
      this.staticGroup.add(siteGroup);
    }

    // Radar sites + subtle wireframe range domes
    for (const r of scenario.radars || []) {
      const p = toThree(r.position);
      const base = new THREE.Mesh(
        new THREE.CylinderGeometry(3, 4.5, 4, 8),
        new THREE.MeshStandardMaterial({ color: 0x60a5fa, roughness: 0.4, metalness: 0.4 })
      );
      base.position.copy(p).add(new THREE.Vector3(0, 2, 0));
      this.staticGroup.add(base);

      const domeGeo = new THREE.SphereGeometry(r.max_range, 24, 12, 0, Math.PI * 2, 0, Math.PI / 2);
      const dome = new THREE.LineSegments(
        new THREE.WireframeGeometry(domeGeo),
        new THREE.LineBasicMaterial({ color: 0x3b82f6, transparent: true, opacity: 0.12 })
      );
      dome.position.copy(p);
      this.staticGroup.add(dome);
    }

    // Launchers + ground engagement ring
    for (const l of scenario.launchers || []) {
      const p = toThree(l.position);
      const box = new THREE.Mesh(
        new THREE.BoxGeometry(6, 4, 6),
        new THREE.MeshStandardMaterial({ color: 0x34d399, roughness: 0.35, metalness: 0.3 })
      );
      box.position.copy(p).add(new THREE.Vector3(0, 2, 0));
      this.staticGroup.add(box);

      const ringGeo = new THREE.RingGeometry(
        Math.max(1, l.engagement_range - 0.8),
        l.engagement_range,
        48
      );
      const ring = new THREE.Mesh(
        ringGeo,
        new THREE.MeshBasicMaterial({
          color: 0x34d399,
          side: THREE.DoubleSide,
          transparent: true,
          opacity: 0.22,
        })
      );
      ring.rotation.x = -Math.PI / 2;
      ring.position.set(p.x, 0.2, p.z);
      this.staticGroup.add(ring);
    }

    // Optional builder preview: show incoming wave origins & target vectors
    if (showWaveVectors && Array.isArray(scenario.waves)) {
      for (const w of scenario.waves) {
        for (const t of w.threats || []) {
          if (!t.origin || !t.destination || (t.count ?? 1) <= 0) continue;
          const orig = toThree(t.origin);
          const dest = toThree(t.destination);
          const color = THREAT_COLORS[t.type] ?? 0xf43f5e;

          const marker = new THREE.Mesh(
            new THREE.OctahedronGeometry(3.4),
            new THREE.MeshBasicMaterial({ color, wireframe: true })
          );
          marker.position.copy(orig);
          this.previewVectorsGroup.add(marker);

          const pts = [];
          if (t.type === "ICBM") {
            const steps = 20;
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
              opacity: 0.55,
            })
          );
          line.computeLineDistances();
          this.previewVectorsGroup.add(line);
        }
      }
    }
  }

  renderFrame(frame, prevFrameEvents = []) {
    this._clearGroup(this.previewVectorsGroup);
    this._clearGroup(this.dynamicGroup);

    // Update defended site ring colour when struck
    for (const s of frame.sites || []) {
      const ringMat = this._siteRings.get(s.id);
      if (ringMat) {
        ringMat.color.setHex(s.hits > 0 ? SITE_COLOR_HIT : SITE_COLOR_INTACT);
        ringMat.opacity = s.hits > 0 ? 0.85 : 0.55;
      }
    }

    // Threats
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

    // Interceptors
    for (const i of frame.interceptors || []) {
      const p = toThree(i.pos);
      const color = i.seeker ? 0xe0f2fe : 0x38bdf8;
      const mesh = new THREE.Mesh(
        new THREE.SphereGeometry(i.seeker ? 2.2 : 1.7, 10, 10),
        new THREE.MeshBasicMaterial({ color })
      );
      mesh.position.copy(p);
      this.dynamicGroup.add(mesh);
      this._appendTrail(i.id, p, 0x38bdf8);
    }

    // Burst markers for kills / leaks
    for (const ev of prevFrameEvents) {
      if ((ev.type === "kill" || ev.type === "leak") && ev.position) {
        this.spawnBurst(toThree(ev.position), ev.type === "kill" ? 0x34d399 : 0xf43f5e);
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
        new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.45 })
      );
      this.dynamicGroup.add(line);
    }
  }

  spawnBurst(position, color) {
    const mesh = new THREE.Mesh(
      new THREE.SphereGeometry(1, 12, 12),
      new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.85, wireframe: true })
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
