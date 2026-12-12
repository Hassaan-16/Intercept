import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const THREAT_COLORS = {
  ICBM: 0xf43f5e,
  CRUISE: 0xf59e0b,
  DRONE: 0xa3e635,
  FIGHTER: 0xfb7185,
};

/**
 * Coordinates conversion: simulation uses (X=East, Y=North, Z=Up) in km.
 * Three.js uses (X=East, Y=Up, Z=South). Scale 1 unit = 1 km.
 */
function toThree(pos) {
  return new THREE.Vector3(pos[0], pos[2], -pos[1]);
}

export class SceneManager {
  constructor(container) {
    this.container = container;
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x0b0e13);
    this.scene.fog = new THREE.FogExp2(0x0b0e13, 0.0011);

    const w = Math.max(container.clientWidth, 1);
    const h = Math.max(container.clientHeight, 1);
    this.camera = new THREE.PerspectiveCamera(48, w / h, 0.5, 4000);
    this.camera.position.set(180, 170, 260);

    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setSize(w, h);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    container.appendChild(this.renderer.domElement);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.06;
    this.controls.maxDistance = 1200;

    this._setupLights();
    this._setupGround();

    this.staticGroup = new THREE.Group();
    this.dynamicGroup = new THREE.Group();
    this.trailsGroup = new THREE.Group();
    this.fxGroup = new THREE.Group();
    this.scene.add(this.staticGroup, this.trailsGroup, this.dynamicGroup, this.fxGroup);

    this._trailMap = new Map();
    this._activeFx = [];

    this._onResize = () => this.resize();
    window.addEventListener("resize", this._onResize);
    this._animate();
  }

  _setupLights() {
    this.scene.add(new THREE.AmbientLight(0xdbeafe, 0.65));
    const dir = new THREE.DirectionalLight(0xffffff, 0.9);
    dir.position.set(200, 300, 150);
    this.scene.add(dir);
  }

  _setupGround() {
    const grid = new THREE.GridHelper(600, 30, 0x263244, 0x161f2c);
    this.scene.add(grid);

    const plane = new THREE.Mesh(
      new THREE.PlaneGeometry(600, 600),
      new THREE.MeshBasicMaterial({ color: 0x0d1219, side: THREE.DoubleSide })
    );
    plane.rotation.x = -Math.PI / 2;
    plane.position.y = -0.2;
    this.scene.add(plane);
  }

  loadScenarioAssets(scenario) {
    this._clearGroup(this.staticGroup);
    this._clearGroup(this.dynamicGroup);
    this._clearGroup(this.trailsGroup);
    this._clearGroup(this.fxGroup);
    this._trailMap.clear();
    this._activeFx = [];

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

      const ringGeo = new THREE.RingGeometry(l.engagement_range - 0.8, l.engagement_range, 48);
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
  }

  renderFrame(frame, prevFrameEvents = []) {
    this._clearGroup(this.dynamicGroup);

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
      if (child.geometry) child.geometry.dispose();
      if (child.material) {
        if (Array.isArray(child.material)) child.material.forEach((m) => m.dispose());
        else child.material.dispose();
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
