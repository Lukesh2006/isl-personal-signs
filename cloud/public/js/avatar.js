// A 3D signing avatar driven by recorded joint positions (see cloud/export_motions.py).
//
// Each motion frame holds 48 joints: L_shoulder, L_elbow, L_wrist, R_shoulder, R_elbow,
// R_wrist, then 21 joints per hand (MediaPipe hand order). Units are metres-like, x to the
// viewer's right, y up, z towards the viewer. The figure's head and torso are fixed; arms,
// hands and fingers follow the recording.
import * as THREE from "https://unpkg.com/three@0.160.0/build/three.module.js";

const HAND_PARENT = [-1, 0, 1, 2, 3, 0, 5, 6, 7, 0, 9, 10, 11, 0, 13, 14, 15, 0, 17, 18, 19];
const KNUCKLES = [5, 9, 13, 17];
const JOINTS = { lShoulder: 0, lElbow: 1, lWrist: 2, rShoulder: 3, rElbow: 4, rWrist: 5, lHand: 6, rHand: 27 };
const COLORS = { skin: 0xd8a27c, skinDark: 0xb9835f, cloth: 0x4b5bd6, clothDark: 0x3443b8, hair: 0x2a1b13, eye: 0x1b1b24, mouth: 0xa85a5a };

const UP = new THREE.Vector3(0, 1, 0);
const tmpA = new THREE.Vector3();
const tmpB = new THREE.Vector3();
const tmpDir = new THREE.Vector3();
const tmpQuat = new THREE.Quaternion();
const tmpMatrix = new THREE.Matrix4();

function material(color, roughness = 0.6) {
  return new THREE.MeshStandardMaterial({ color, roughness, metalness: 0.05 });
}

/** A unit cylinder that can be stretched between two points (spheres at the joints round it off). */
class Bone {
  constructor(parent, radius, mat) {
    this.radius = radius;
    this.mesh = new THREE.Mesh(Bone.geometry, mat);
    this.mesh.castShadow = true;
    parent.add(this.mesh);
  }

  set(a, b) {
    tmpDir.subVectors(b, a);
    const length = tmpDir.length();
    if (length < 1e-5) { this.mesh.visible = false; return; }
    this.mesh.visible = true;
    this.mesh.position.addVectors(a, b).multiplyScalar(0.5);
    this.mesh.quaternion.setFromUnitVectors(UP, tmpDir.normalize());
    this.mesh.scale.set(this.radius, length, this.radius);
  }
}
Bone.geometry = new THREE.CylinderGeometry(1, 1, 1, 14, 1);

class Joint {
  constructor(parent, radius, mat) {
    this.mesh = new THREE.Mesh(Joint.geometry, mat);
    this.mesh.scale.setScalar(radius);
    this.mesh.castShadow = true;
    parent.add(this.mesh);
  }

  set(p) { this.mesh.position.copy(p); }
}
Joint.geometry = new THREE.SphereGeometry(1, 18, 14);

/** The avatar's rest pose: arms down, fingers relaxed. */
function restPose() {
  const frame = new Array(48 * 3).fill(0);
  const put = (index, x, y, z) => { frame[index * 3] = x; frame[index * 3 + 1] = y; frame[index * 3 + 2] = z; };
  for (const [side, sign, base] of [["L", 1, JOINTS.lHand], ["R", -1, JOINTS.rHand]]) {
    const shoulder = side === "L" ? JOINTS.lShoulder : JOINTS.rShoulder;
    put(shoulder, sign * 0.19, 0.5, 0);
    put(shoulder + 1, sign * 0.25, 0.23, 0.02);          // elbow
    put(shoulder + 2, sign * 0.27, -0.02, 0.09);         // wrist
    const wx = sign * 0.27, wy = -0.02, wz = 0.09;
    put(base, wx, wy, wz);
    const fingers = [[1, -0.045, 0.02], [5, -0.025, 0.065], [9, 0, 0.07], [13, 0.022, 0.065], [17, 0.042, 0.055]];
    for (const [first, dx, reach] of fingers) {
      const steps = first === 1 ? [0.4, 0.7, 0.9, 1.0] : [0.45, 0.7, 0.88, 1.0];
      const bend = first === 1 ? 0.02 : 0.035;
      steps.forEach((s, i) => put(base + first + i, wx + sign * dx * (0.6 + 0.4 * s), wy - reach * (s + 0.55), wz + bend * s * 2));
    }
  }
  return frame;
}

export class SigningAvatar {
  constructor(container, { small = false } = {}) {
    this.container = container;
    this.scene = new THREE.Scene();
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.domElement.style.width = "100%";
    this.renderer.domElement.style.height = "100%";
    this.renderer.domElement.style.display = "block";
    container.append(this.renderer.domElement);
    this.camera = new THREE.PerspectiveCamera(small ? 40 : 34, 1, 0.1, 10);
    this.camera.position.set(0, 0.42, small ? 1.9 : 2.15);
    this.camera.lookAt(0, 0.33, 0);

    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x404866, 0.9));
    const key = new THREE.DirectionalLight(0xffffff, 1.4);
    key.position.set(1.2, 2.2, 2.4);
    this.scene.add(key);
    const rim = new THREE.DirectionalLight(0x9fb4ff, 0.8);
    rim.position.set(-1.6, 1.0, -1.5);
    this.scene.add(rim);

    this.figure = new THREE.Group();
    this.scene.add(this.figure);
    this._buildBody();
    this.current = Float32Array.from(restPose());
    this._apply(this.current);

    this.motion = null;
    this.playing = false;
    this._raf = null;
    this.resize();
    this._onResize = () => this.resize();
    window.addEventListener("resize", this._onResize);
    this.render();
  }

  _buildBody() {
    const skin = material(COLORS.skin), cloth = material(COLORS.cloth, 0.8);
    // torso
    const torso = new THREE.Mesh(new THREE.CapsuleGeometry(0.2, 0.34, 6, 18), cloth);
    torso.position.set(0, 0.17, 0);
    torso.scale.set(1.12, 1, 0.58);
    this.figure.add(torso);
    // neck and head
    const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.06, 0.14, 16), skin);
    neck.position.set(0, 0.55, 0);
    this.figure.add(neck);
    const head = new THREE.Mesh(new THREE.SphereGeometry(0.125, 32, 24), skin);
    head.position.set(0, 0.73, 0);
    head.scale.set(0.92, 1.05, 0.95);
    this.figure.add(head);
    const hair = new THREE.Mesh(new THREE.SphereGeometry(0.133, 32, 20, 0, Math.PI * 2, 0, Math.PI * 0.55), material(COLORS.hair, 0.9));
    hair.position.set(0, 0.74, -0.012);
    hair.scale.set(0.94, 1.0, 0.98);
    this.figure.add(hair);
    for (const sx of [-1, 1]) {
      const eye = new THREE.Mesh(new THREE.SphereGeometry(0.014, 12, 10), material(COLORS.eye, 0.3));
      eye.position.set(sx * 0.045, 0.745, 0.108);
      this.figure.add(eye);
      const brow = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.007, 0.01), material(COLORS.hair));
      brow.position.set(sx * 0.045, 0.775, 0.108);
      brow.rotation.z = sx * -0.15;
      this.figure.add(brow);
    }
    const mouth = new THREE.Mesh(new THREE.TorusGeometry(0.022, 0.006, 8, 16, Math.PI), material(COLORS.mouth, 0.5));
    mouth.position.set(0, 0.69, 0.112);
    mouth.rotation.set(0, 0, Math.PI);
    this.figure.add(mouth);

    // arms: short sleeve (cloth) upper arm, skin forearm
    this.bones = {};
    this.joints = {};
    for (const side of ["l", "r"]) {
      this.bones[side + "Upper"] = new Bone(this.figure, 0.052, cloth);
      this.bones[side + "Fore"] = new Bone(this.figure, 0.042, skin);
      this.joints[side + "Shoulder"] = new Joint(this.figure, 0.062, cloth);
      this.joints[side + "Elbow"] = new Joint(this.figure, 0.046, skin);
      this.joints[side + "Wrist"] = new Joint(this.figure, 0.036, skin);
      // hand: palm bones thicker, finger bones thin, small joint spheres, a flat palm pad
      this.bones[side + "Hand"] = HAND_PARENT.map((parent, index) => (parent < 0 ? null : new Bone(this.figure, KNUCKLES.includes(index) ? 0.02 : 0.0115, skin)));
      this.joints[side + "Hand"] = HAND_PARENT.map((parent, index) => new Joint(this.figure, index === 0 ? 0.03 : (KNUCKLES.includes(index) ? 0.019 : 0.0125), skin));
      const palm = new THREE.Mesh(new THREE.SphereGeometry(1, 16, 12), skin);
      this.figure.add(palm);
      this.joints[side + "Palm"] = palm;
    }
  }

  _vec(frame, index, target) { return target.set(frame[index * 3], frame[index * 3 + 1], frame[index * 3 + 2]); }

  _apply(frame) {
    for (const [side, shoulder, hand] of [["l", JOINTS.lShoulder, JOINTS.lHand], ["r", JOINTS.rShoulder, JOINTS.rHand]]) {
      const s = this._vec(frame, shoulder, new THREE.Vector3());
      const e = this._vec(frame, shoulder + 1, new THREE.Vector3());
      const w = this._vec(frame, hand, new THREE.Vector3());  // the hand's wrist joint carries the arm
      this.joints[side + "Shoulder"].set(s);
      this.joints[side + "Elbow"].set(e);
      this.joints[side + "Wrist"].set(w);
      this.bones[side + "Upper"].set(s, e);
      this.bones[side + "Fore"].set(e, w);
      const points = [];
      for (let j = 0; j < 21; j++) points.push(this._vec(frame, hand + j, new THREE.Vector3()));
      points.forEach((p, j) => {
        this.joints[side + "Hand"][j].set(p);
        if (HAND_PARENT[j] >= 0) this.bones[side + "Hand"][j].set(points[HAND_PARENT[j]], p);
      });
      // palm pad: oriented by wrist->middle knuckle (y) and index->pinky knuckle (x)
      const palm = this.joints[side + "Palm"];
      const centre = tmpA.copy(points[0]).add(points[5]).add(points[9]).add(points[13]).add(points[17]).multiplyScalar(0.2);
      const yAxis = tmpB.subVectors(points[9], points[0]);
      const xAxis = tmpDir.subVectors(points[5], points[17]);
      const length = yAxis.length();
      const span = xAxis.length();
      if (length > 1e-4 && span > 1e-4) {
        yAxis.normalize();
        const zAxis = new THREE.Vector3().crossVectors(xAxis, yAxis).normalize();
        xAxis.crossVectors(yAxis, zAxis).normalize();
        tmpMatrix.makeBasis(xAxis, yAxis, zAxis);
        palm.quaternion.setFromRotationMatrix(tmpMatrix);
        palm.position.copy(centre);
        // a flat pad a little wider than the knuckle span and a bit shorter than wrist-to-knuckle
        palm.scale.set(span * 0.62, length * 0.52, 0.014);
        palm.visible = true;
      } else {
        palm.visible = false;
      }
    }
  }

  resize() {
    const width = Math.max(1, this.container.clientWidth);
    const height = Math.max(1, this.container.clientHeight);
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    this.render();
  }

  render() { this.renderer.render(this.scene, this.camera); }

  /** Blend from the current pose to `frame` over `seconds`. */
  _blend(frame, seconds) {
    return new Promise((resolve) => {
      const from = Float32Array.from(this.current);
      const start = performance.now();
      const step = () => {
        const k = Math.min(1, (performance.now() - start) / (seconds * 1000));
        const e = k * k * (3 - 2 * k);
        for (let i = 0; i < from.length; i++) this.current[i] = from[i] + (frame[i] - from[i]) * e;
        this._apply(this.current);
        this.render();
        if (k < 1 && this.playing) this._raf = requestAnimationFrame(step);
        else resolve();
      };
      step();
    });
  }

  /** Play one motion ({fps, frames}) at `rate`x speed; resolves when it ends (or stop() is called). */
  async play(motion, { rate = 1 } = {}) {
    this.stop();
    this.playing = true;
    const frames = motion.frames;
    await this._blend(frames[0], 0.35);
    if (!this.playing) return;
    await new Promise((resolve) => {
      const start = performance.now();
      const total = frames.length;
      const step = () => {
        if (!this.playing) { resolve(); return; }
        const t = ((performance.now() - start) / 1000) * rate * motion.fps;
        const index = Math.min(total - 1, Math.floor(t));
        const next = Math.min(total - 1, index + 1);
        const k = Math.min(1, t - index);
        const a = frames[index], b = frames[next];
        for (let i = 0; i < a.length; i++) this.current[i] = a[i] + (b[i] - a[i]) * k;
        this._apply(this.current);
        this.render();
        if (t >= total - 1) { resolve(); return; }
        this._raf = requestAnimationFrame(step);
      };
      step();
    });
  }

  /** Return to the rest pose. */
  async rest() {
    this.stop();
    this.playing = true;
    await this._blend(Float32Array.from(restPose()), 0.5);
    this.playing = false;
  }

  stop() {
    this.playing = false;
    if (this._raf) cancelAnimationFrame(this._raf);
    this._raf = null;
  }

  dispose() {
    this.stop();
    window.removeEventListener("resize", this._onResize);
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }
}

const motionCache = new Map();
let indexPromise = null;

/** Which signs have an avatar motion (names only). */
export function motionIndex() {
  if (!indexPromise) {
    indexPromise = fetch("/motions/index.json").then((r) => (r.ok ? r.json() : { signs: {} })).catch(() => ({ signs: {} }));
  }
  return indexPromise;
}

export async function loadMotion(label) {
  if (!motionCache.has(label)) {
    motionCache.set(label, fetch(`/motions/${encodeURIComponent(label)}.json`).then((r) => {
      if (!r.ok) throw new Error("no motion");
      return r.json();
    }).then((motion) => ({ ...motion, frames: motion.frames.map((f) => Float32Array.from(f)) })));
    motionCache.get(label).catch(() => motionCache.delete(label));
  }
  return motionCache.get(label);
}
