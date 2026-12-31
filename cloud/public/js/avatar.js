// A 3D signing avatar driven by recorded joint positions (see cloud/export_motions.py).
//
// Each motion frame holds 48 joints: L_shoulder, L_elbow, L_wrist, R_shoulder, R_elbow,
// R_wrist, then 21 joints per hand (MediaPipe hand order). Units are metres-like, x to the
// viewer's right, y up, z towards the viewer. The figure's head and torso are fixed; arms,
// hands and fingers follow the recording. Needs the "three" import map in the page.
import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

const HAND_PARENT = [-1, 0, 1, 2, 3, 0, 5, 6, 7, 0, 9, 10, 11, 0, 13, 14, 15, 0, 17, 18, 19];
const KNUCKLES = [5, 9, 13, 17];
const TIPS = [4, 8, 12, 16, 20];
const THUMB = [1, 2, 3, 4];
const JOINTS = { lShoulder: 0, lElbow: 1, lWrist: 2, rShoulder: 3, rElbow: 4, rWrist: 5, lHand: 6, rHand: 27 };
const COLORS = {
  skin: 0xd9a884, cloth: 0x4a5ad8, clothDark: 0x3b48b5, hair: 0x27170f, eyeWhite: 0xf4f1ec, iris: 0x2a1f1a,
  mouth: 0xb0605a, nail: 0xe8c3ad,
};
// Finger bone radii from the knuckle outwards: proximal, middle, distal (thumb a little thicker).
const PHALANX = [0.0115, 0.0098, 0.0086];
const THUMB_PHALANX = [0.014, 0.0118, 0.0098];

const UP = new THREE.Vector3(0, 1, 0);
const tmpA = new THREE.Vector3();
const tmpB = new THREE.Vector3();
const tmpDir = new THREE.Vector3();
const tmpMatrix = new THREE.Matrix4();

function material(color, roughness = 0.55, extra = {}) {
  return new THREE.MeshStandardMaterial({ color, roughness, metalness: 0.0, ...extra });
}

/** A unit cylinder (optionally tapered) stretched between two points. */
class Bone {
  constructor(parent, radiusStart, radiusEnd, mat) {
    this.radiusStart = radiusStart;
    this.radiusEnd = radiusEnd;
    this.mesh = new THREE.Mesh(radiusEnd === radiusStart ? Bone.straight : Bone.tapered, mat);
    parent.add(this.mesh);
  }

  set(a, b) {
    tmpDir.subVectors(b, a);
    const length = tmpDir.length();
    if (length < 1e-5) { this.mesh.visible = false; return; }
    this.mesh.visible = true;
    this.mesh.position.addVectors(a, b).multiplyScalar(0.5);
    this.mesh.quaternion.setFromUnitVectors(UP, tmpDir.normalize());
    this.mesh.scale.set(this.radiusStart, length, this.radiusStart);
  }
}
Bone.straight = new THREE.CylinderGeometry(1, 1, 1, 16, 1);
Bone.tapered = new THREE.CylinderGeometry(0.82, 1, 1, 16, 1);   // narrower towards the fingertip

class Joint {
  constructor(parent, radius, mat) {
    this.mesh = new THREE.Mesh(Joint.geometry, mat);
    this.mesh.scale.setScalar(radius);
    parent.add(this.mesh);
  }

  set(p) { this.mesh.position.copy(p); }
}
Joint.geometry = new THREE.SphereGeometry(1, 20, 16);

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
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.05;
    this.renderer.domElement.style.width = "100%";
    this.renderer.domElement.style.height = "100%";
    this.renderer.domElement.style.display = "block";
    container.append(this.renderer.domElement);
    this.camera = new THREE.PerspectiveCamera(small ? 38 : 32, 1, 0.1, 10);
    this.camera.position.set(0, 0.46, small ? 1.95 : 2.25);
    this.camera.lookAt(0, 0.36, 0);

    // Soft studio lighting: an environment for reflections plus a key and a rim light.
    try {
      const pmrem = new THREE.PMREMGenerator(this.renderer);
      this.scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
      pmrem.dispose();
    } catch (_) { /* environment maps unsupported: lights below still work */ }
    this.scene.add(new THREE.HemisphereLight(0xffffff, 0x3a3f66, 0.55));
    const key = new THREE.DirectionalLight(0xfff2e6, 1.6);
    key.position.set(1.3, 2.4, 2.2);
    this.scene.add(key);
    const fill = new THREE.DirectionalLight(0xdfe6ff, 0.5);
    fill.position.set(-1.8, 0.8, 1.5);
    this.scene.add(fill);
    const rim = new THREE.DirectionalLight(0x9fb4ff, 0.9);
    rim.position.set(-1.2, 1.4, -2.0);
    this.scene.add(rim);

    this.figure = new THREE.Group();
    this.scene.add(this.figure);
    this._buildBody();
    this.current = Float32Array.from(restPose());
    this._apply(this.current);

    this.playing = false;
    this._raf = null;
    this.resize();
    this._onResize = () => this.resize();
    window.addEventListener("resize", this._onResize);
    this.render();
  }

  _buildBody() {
    const skin = material(COLORS.skin, 0.5);
    const cloth = material(COLORS.cloth, 0.85);
    const hairMat = material(COLORS.hair, 0.7);
    const add = (geometry, mat, x, y, z, scale = [1, 1, 1]) => {
      const mesh = new THREE.Mesh(geometry, mat);
      mesh.position.set(x, y, z);
      mesh.scale.set(...scale);
      this.figure.add(mesh);
      return mesh;
    };
    // torso: chest, waist and a collar
    add(new THREE.CapsuleGeometry(0.2, 0.3, 8, 24), cloth, 0, 0.2, 0, [1.14, 1, 0.6]);
    add(new THREE.CapsuleGeometry(0.17, 0.2, 8, 24), cloth, 0, -0.02, 0.005, [1.08, 1, 0.6]);
    add(new THREE.TorusGeometry(0.07, 0.018, 10, 28), material(COLORS.clothDark, 0.8), 0, 0.515, 0.01, [1, 1, 0.75]).rotation.x = Math.PI / 2;
    // neck and head
    add(new THREE.CylinderGeometry(0.052, 0.06, 0.15, 20), skin, 0, 0.56, 0);
    add(new THREE.SphereGeometry(0.125, 36, 28), skin, 0, 0.735, 0, [0.92, 1.06, 0.95]);
    for (const sx of [-1, 1]) add(new THREE.SphereGeometry(0.03, 14, 12), skin, sx * 0.117, 0.725, 0.0, [0.5, 1, 0.9]);  // ears
    // hair: a cap that stays above the brows and reaches lower at the back, a swept fringe
    // with a little lift on top, and sideburns
    const glossyHair = material(COLORS.hair, 0.45, { metalness: 0.05 });
    const cap = add(new THREE.SphereGeometry(0.138, 40, 28, 0, Math.PI * 2, 0, Math.PI * 0.44), glossyHair, 0, 0.752, -0.012, [0.97, 1.0, 1.0]);
    cap.rotation.x = -0.28;   // front edge up, back edge down
    add(new THREE.SphereGeometry(0.12, 36, 24, 0, Math.PI * 2, 0, Math.PI * 0.66), glossyHair, 0, 0.732, -0.03, [0.99, 1.0, 0.82]);  // back and nape
    const fringe = [[-0.055, 0.812, 0.086, 0.42, 1.0], [0.0, 0.828, 0.09, 0.18, 1.15], [0.05, 0.816, 0.084, -0.28, 1.0], [-0.092, 0.8, 0.06, 0.7, 0.8], [0.09, 0.802, 0.058, -0.6, 0.8]];
    for (const [x, y, z, tilt, size] of fringe) {
      const lock = add(new THREE.SphereGeometry(0.046, 20, 14), glossyHair, x, y, z, [1.45 * size, 0.42 * size, 0.8 * size]);
      lock.rotation.set(0.3, 0, tilt);
    }
    for (const sx of [-1, 1]) add(new THREE.SphereGeometry(0.022, 14, 10), glossyHair, sx * 0.116, 0.712, 0.028, [0.45, 1.5, 0.8]);  // sideburns
    // face: eyes (white + iris), brows, nose, mouth
    for (const sx of [-1, 1]) {
      add(new THREE.SphereGeometry(0.018, 16, 12), material(COLORS.eyeWhite, 0.3), sx * 0.046, 0.748, 0.102, [1, 0.8, 0.6]);
      add(new THREE.SphereGeometry(0.009, 12, 10), material(COLORS.iris, 0.25), sx * 0.046, 0.748, 0.114);
      const brow = add(new THREE.BoxGeometry(0.042, 0.007, 0.012), hairMat, sx * 0.047, 0.782, 0.105);
      brow.rotation.z = sx * -0.12;
    }
    add(new THREE.SphereGeometry(0.014, 14, 10), skin, 0, 0.718, 0.118, [0.8, 1.2, 0.9]);
    const mouth = add(new THREE.TorusGeometry(0.024, 0.0055, 8, 20, Math.PI), material(COLORS.mouth, 0.45), 0, 0.692, 0.112);
    mouth.rotation.set(0, 0, Math.PI);

    // arms: short sleeve (cloth) upper arm, skin forearm, shoulder caps
    this.bones = {};
    this.joints = {};
    for (const side of ["l", "r"]) {
      this.bones[side + "Upper"] = new Bone(this.figure, 0.053, 0.053, cloth);
      this.bones[side + "Fore"] = new Bone(this.figure, 0.041, 0.041, skin);
      this.joints[side + "Shoulder"] = new Joint(this.figure, 0.066, cloth);
      this.joints[side + "Elbow"] = new Joint(this.figure, 0.045, skin);
      this.joints[side + "Wrist"] = new Joint(this.figure, 0.034, skin);
      // hand: palm bones under a rounded palm, tapered finger segments, round fingertips
      this.bones[side + "Hand"] = HAND_PARENT.map((parent, index) => {
        if (parent < 0) return null;
        if (KNUCKLES.includes(index)) return new Bone(this.figure, 0.019, 0.019, skin);
        const chain = THUMB.includes(index) ? THUMB_PHALANX : PHALANX;
        const step = THUMB.includes(index) ? index - 2 : (index - 1) % 4 - 1;   // 0 proximal, 1 middle, 2 distal
        const radius = chain[Math.max(0, Math.min(2, step))];
        return new Bone(this.figure, radius, radius * 0.82, skin);
      });
      this.joints[side + "Hand"] = HAND_PARENT.map((parent, index) => {
        if (index === 0) return new Joint(this.figure, 0.03, skin);
        if (KNUCKLES.includes(index)) return new Joint(this.figure, 0.018, skin);
        if (TIPS.includes(index)) return new Joint(this.figure, THUMB.includes(index) ? 0.0098 : 0.0084, material(COLORS.nail, 0.4));
        const chain = THUMB.includes(index) ? THUMB_PHALANX : PHALANX;
        const step = THUMB.includes(index) ? index - 1 : (index - 1) % 4;
        return new Joint(this.figure, chain[Math.max(0, Math.min(2, step))] * 1.02, skin);
      });
      const palm = new THREE.Mesh(new THREE.SphereGeometry(1, 20, 14), skin);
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
      // palm: a rounded pad oriented by wrist->middle knuckle (y) and index->pinky knuckle (x)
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
        palm.scale.set(span * 0.64, length * 0.56, 0.017);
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

  /** Play frames [first, last] of a motion at `rate`x speed; resolves at the last frame (or when stop() is called). */
  _playFrames(motion, first, last, rate) {
    const frames = motion.frames;
    return new Promise((resolve) => {
      const start = performance.now();
      const span = last - first;
      const step = () => {
        if (!this.playing) { resolve(); return; }
        const t = Math.min(span, ((performance.now() - start) / 1000) * rate * motion.fps);
        const index = first + Math.floor(t);
        const next = Math.min(last, index + 1);
        const k = Math.min(1, t - Math.floor(t));
        const a = frames[index], b = frames[next];
        for (let i = 0; i < a.length; i++) this.current[i] = a[i] + (b[i] - a[i]) * k;
        this._apply(this.current);
        this.render();
        if (t >= span) { resolve(); return; }
        this._raf = requestAnimationFrame(step);
      };
      step();
    });
  }

  /** Play one motion ({fps, frames}) at `rate`x speed; resolves when it ends (or stop() is called). */
  async play(motion, { rate = 1, blend = 0.22, trim = false } = {}) {
    this.stop();
    this.playing = true;
    const [first, last] = trim ? activeRange(motion) : [0, motion.frames.length - 1];
    await this._blend(motion.frames[first], blend);
    if (!this.playing) return;
    await this._playFrames(motion, first, last, rate);
  }

  /**
   * Play several motions back to back as one continuous signing: the idle lead-in and lead-out of each take
   * are cut and the hands blend straight from the end of one sign into the start of the next.
   * `onWord(index)` is called as each sign starts. Resolves after the last sign (the pose is left there).
   */
  async playSequence(motions, { rate = 1, onWord = null } = {}) {
    this.stop();
    this.playing = true;
    for (let index = 0; index < motions.length && this.playing; index++) {
      const motion = motions[index];
      const [first, last] = activeRange(motion);
      if (onWord) onWord(index);
      await this._blend(motion.frames[first], (index === 0 ? 0.22 : 0.16) / rate);
      if (!this.playing) return;
      await this._playFrames(motion, first, last, rate);
    }
  }

  /** Return to the rest pose. */
  async rest() {
    this.stop();
    this.playing = true;
    await this._blend(Float32Array.from(restPose()), 0.45);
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
const REST = restPose();
const WRISTS = [JOINTS.lWrist, JOINTS.rWrist];
const TRIM_MARGIN = 2; // frames kept before the first and after the last active frame (80 ms at 25 fps)

/**
 * The frames of a motion in which the signer is actually signing: the dataset takes start and end with the
 * hands resting, so a wrist's distance from the rest pose tells idle frames from active ones.
 * Returns [first, last] (cached on the motion).
 */
export function activeRange(motion) {
  if (motion.active) return motion.active;
  const frames = motion.frames;
  // Takes framed at chest height (ISL-Connect): the hands are out of the picture before and after the
  // sign, so the frames in which a hand was actually tracked (state 2) are the sign.
  const states = motion.hand_state || [];
  if (states.length === frames.length) {
    const tracked = states.map((pair) => pair[0] === 2 || pair[1] === 2);
    const count = tracked.filter(Boolean).length;
    if (count > 0 && count < frames.length) {
      const first = tracked.indexOf(true), last = tracked.lastIndexOf(true);
      motion.active = [Math.max(0, first - TRIM_MARGIN), Math.min(frames.length - 1, last + TRIM_MARGIN)];
      return motion.active;
    }
  }
  const activity = frames.map((frame) => {
    let most = 0;
    for (const joint of WRISTS) {
      const dx = frame[joint * 3] - REST[joint * 3], dy = frame[joint * 3 + 1] - REST[joint * 3 + 1], dz = frame[joint * 3 + 2] - REST[joint * 3 + 2];
      most = Math.max(most, Math.sqrt(dx * dx + dy * dy + dz * dz));
    }
    return most;
  });
  const peak = Math.max(...activity), floor = Math.min(...activity);
  const threshold = floor + 0.3 * (peak - floor);
  let first = activity.findIndex((value) => value > threshold);
  let last = activity.length - 1 - [...activity].reverse().findIndex((value) => value > threshold);
  if (first < 0 || last < first) { first = 0; last = frames.length - 1; }
  motion.active = [Math.max(0, first - TRIM_MARGIN), Math.min(frames.length - 1, last + TRIM_MARGIN)];
  return motion.active;
}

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
