// Per-frame features in the browser, the same 278 numbers as personal_signs/landmarks.py:
//   [0:99]    33 body pose points (x, y, z)
//   [99:162]  21 left-hand points   [162:225] 21 right-hand points
//   [225:277] 52 face-expression scores   [277] 1 when a face was found
// Missing parts stay 0. Keep this file in step with landmarks.py.
import {
  FilesetResolver, PoseLandmarker, HandLandmarker, FaceLandmarker,
} from "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/vision_bundle.mjs";

const WASM = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm";
const MODELS = "https://storage.googleapis.com/mediapipe-models";
const POSE_MODEL = `${MODELS}/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task`;
const HAND_MODEL = `${MODELS}/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task`;
const FACE_MODEL = `${MODELS}/face_landmarker/face_landmarker/float16/latest/face_landmarker.task`;

export const FEATURE_COUNT = 278;
const LANDMARK_VALUE_COUNT = 225;
const FACE_PRESENT_INDEX = 277;
const LEFT_HAND_OFFSET = 99;
const RIGHT_HAND_OFFSET = 162;

let detectorsPromise = null;

async function create(vision, delegate) {
  const base = (path) => ({ baseOptions: { modelAssetPath: path, delegate }, runningMode: "IMAGE" });
  const [pose, hand, face] = await Promise.all([
    PoseLandmarker.createFromOptions(vision, { ...base(POSE_MODEL), numPoses: 1 }),
    HandLandmarker.createFromOptions(vision, { ...base(HAND_MODEL), numHands: 2 }),
    FaceLandmarker.createFromOptions(vision, { ...base(FACE_MODEL), numFaces: 1, outputFaceBlendshapes: true }),
  ]);
  return { pose, hand, face, delegate };
}

/** Load the three MediaPipe models once (about 20 MB, cached by the browser afterwards). */
export function loadDetectors() {
  if (!detectorsPromise) {
    detectorsPromise = (async () => {
      const vision = await FilesetResolver.forVisionTasks(WASM);
      try {
        return await create(vision, "GPU");
      } catch (error) {
        console.warn("GPU not available for MediaPipe, using the CPU", error);
        return create(vision, "CPU");
      }
    })();
    detectorsPromise.catch(() => { detectorsPromise = null; });
  }
  return detectorsPromise;
}

// Same box as landmarks._head_crop: around nose, eyes and ears, taller than wide.
function headCrop(width, height, pose) {
  if (!pose || pose.length <= 8) return { x: 0, y: 0, w: width, h: Math.max(1, Math.floor(height * 0.45)) };
  const head = [0, 2, 5, 7, 8].map((i) => pose[i]);
  const xs = head.map((p) => p.x * width);
  const ys = head.map((p) => p.y * height);
  const cx = pose[0].x * width;
  const cy = pose[0].y * height + 0.04 * height;
  const spanX = Math.max(...xs) - Math.min(...xs);
  const spanY = Math.max(...ys) - Math.min(...ys);
  const boxW = Math.max(0.30 * width, 2.5 * spanX, 1.7 * spanY, 96);
  const boxH = Math.max(1.50 * boxW, 2.5 * spanY, 160);
  const x1 = Math.max(0, Math.trunc(cx - boxW / 2)), x2 = Math.min(width, Math.trunc(cx + boxW / 2));
  const y1 = Math.max(0, Math.trunc(cy - boxH / 2)), y2 = Math.min(height, Math.trunc(cy + boxH / 2));
  return { x: x1, y: y1, w: Math.max(0, x2 - x1), h: Math.max(0, y2 - y1) };
}

const cropCanvas = document.createElement("canvas");
cropCanvas.width = cropCanvas.height = 256;
const cropContext = cropCanvas.getContext("2d");

/** 278 features for one image (ImageBitmap, canvas or video frame). */
export async function frameFeatures(image) {
  const { pose, hand, face } = await loadDetectors();
  const values = new Float32Array(FEATURE_COUNT);
  const width = image.width || image.videoWidth;
  const height = image.height || image.videoHeight;

  const poseResult = pose.detect(image);
  const posePoints = poseResult.landmarks && poseResult.landmarks[0];
  if (posePoints) {
    posePoints.slice(0, 33).forEach((p, i) => { values[i * 3] = p.x; values[i * 3 + 1] = p.y; values[i * 3 + 2] = p.z; });
  }

  const handResult = hand.detect(image);
  (handResult.landmarks || []).slice(0, 2).forEach((points, handIndex) => {
    let slot = handIndex;
    const side = handResult.handedness && handResult.handedness[handIndex] && handResult.handedness[handIndex][0];
    if (side) slot = side.categoryName.toLowerCase() === "left" ? 0 : 1;
    const offset = slot === 0 ? LEFT_HAND_OFFSET : RIGHT_HAND_OFFSET;
    points.slice(0, 21).forEach((p, i) => {
      const start = offset + i * 3;
      values[start] = p.x; values[start + 1] = p.y; values[start + 2] = p.z;
    });
  });

  let faceResult = face.detect(image);
  if (!faceResult.faceBlendshapes || !faceResult.faceBlendshapes.length) {
    // In full-body framing the face is often too small: crop the head, enlarge, retry.
    const box = headCrop(width, height, posePoints);
    if (box.w > 0 && box.h > 0) {
      cropContext.imageSmoothingEnabled = true;
      cropContext.imageSmoothingQuality = "high";
      cropContext.clearRect(0, 0, 256, 256);
      cropContext.drawImage(image, box.x, box.y, box.w, box.h, 0, 0, 256, 256);
      faceResult = face.detect(cropCanvas);
    }
  }
  if (faceResult.faceBlendshapes && faceResult.faceBlendshapes.length) {
    faceResult.faceBlendshapes[0].categories.slice(0, 52).forEach((c, i) => { values[LANDMARK_VALUE_COUNT + i] = c.score; });
    values[FACE_PRESENT_INDEX] = 1;
  }
  return values;
}

/** Round to 5 decimals so requests stay small. */
export function packFrames(frames) {
  return frames.map((frame) => Array.from(frame, (v) => Math.round(v * 1e5) / 1e5));
}

/** Evenly spaced positions, like numpy.linspace(0, total - 1, count).astype(int). */
export function evenIndices(total, count) {
  if (count === 1) return [0];
  return Array.from({ length: count }, (_, i) => Math.trunc((i * (total - 1)) / (count - 1)));
}
