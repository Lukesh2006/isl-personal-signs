// Continuous signing: cut the live stream of feature frames into separate signs.
//
// A sign starts when the hands are visible and moving, and ends when they pause
// (or leave the picture) for a moment, or after a maximum length. Each finished
// segment is handed back as a list of frames for /api/recognize. No DOM or
// MediaPipe here, so this file can be tested on its own.

const LANDMARK_VALUE_COUNT = 225;
const LEFT_HAND = 99;
const RIGHT_HAND = 162;

export const LIVE_DEFAULTS = {
  intervalMs: 90,      // how often a frame is analysed (MediaPipe decides the real rate)
  startMs: 140,        // movement must last this long before a sign starts
  minMs: 450,          // shorter segments are ignored (a twitch, a hand coming up)
  maxMs: 3200,         // a segment is cut here even if the hands keep moving
  gapMs: 300,          // a pause this long ends the sign
  motionStart: 0.10,   // mean landmark movement per second that counts as "moving"
  motionStop: 0.045,   // below this the hands count as paused
  preRollFrames: 2,    // frames kept from just before the movement started
  minHandsRatio: 0.5,  // a segment needs hands in at least this share of its frames
  cooldownMs: 120,     // ignore new movement for this long after a segment ends
};

/** True when at least one hand was tracked (12+ of its 21 points) in this frame. */
export function handsSeen(features) {
  for (const offset of [LEFT_HAND, RIGHT_HAND]) {
    let points = 0;
    for (let i = 0; i < 21; i++) {
      const base = offset + i * 3;
      if (Math.abs(features[base]) > 1e-5 || Math.abs(features[base + 1]) > 1e-5) points++;
    }
    if (points >= 12) return true;
  }
  return false;
}

/** Mean movement of the landmarks seen in both frames, per second. */
export function motionRate(current, previous, seconds) {
  let total = 0, count = 0;
  for (let point = 0; point < LANDMARK_VALUE_COUNT; point += 3) {
    const seenNow = Math.abs(current[point]) > 1e-5 || Math.abs(current[point + 1]) > 1e-5;
    const seenBefore = Math.abs(previous[point]) > 1e-5 || Math.abs(previous[point + 1]) > 1e-5;
    if (!seenNow || !seenBefore) continue;
    total += Math.abs(current[point] - previous[point]) + Math.abs(current[point + 1] - previous[point + 1]);
    count += 2;
  }
  if (!count || seconds <= 0) return 0;
  return total / count / seconds;
}

export class Segmenter {
  constructor(options = {}) {
    this.options = { ...LIVE_DEFAULTS, ...options };
    this.reset();
  }

  reset() {
    this.state = "idle";
    this.previous = null;      // {features, t}
    this.smoothMotion = 0;
    this.preRoll = [];         // recent frames while idle
    this.frames = [];          // frames of the sign being made
    this.movingSince = null;
    this.lastMovingAt = 0;
    this.startedAt = 0;
    this.cooldownUntil = 0;
  }

  /**
   * Feed one analysed frame. Returns one of:
   *   {type: "start", t}                          a sign has begun
   *   {type: "segment", frames, startedAt, endedAt, handsRatio}
   *   {type: "cancel", reason}                    movement too short / no hands
   *   null                                        nothing happened
   */
  push(features, t) {
    const o = this.options;
    const hands = handsSeen(features);
    const raw = this.previous ? motionRate(features, this.previous.features, (t - this.previous.t) / 1000) : 0;
    this.smoothMotion = this.previous ? 0.4 * this.smoothMotion + 0.6 * raw : raw;
    this.previous = { features, t };
    const moving = hands && this.smoothMotion >= o.motionStart;
    const paused = !hands || this.smoothMotion < o.motionStop;
    const frame = { features, t, hands };

    if (this.state === "idle") {
      this.preRoll.push(frame);
      if (this.preRoll.length > o.preRollFrames + 1) this.preRoll.shift();
      if (t < this.cooldownUntil) { this.movingSince = null; return null; }
      if (!moving) { this.movingSince = null; return null; }
      if (this.movingSince === null) this.movingSince = t;
      if (t - this.movingSince < o.startMs) return null;
      this.state = "signing";
      this.frames = this.preRoll.slice(-o.preRollFrames - 1);
      this.preRoll = [];
      this.startedAt = this.frames[0].t;
      this.lastMovingAt = t;
      this.movingSince = null;
      return { type: "start", t };
    }

    // signing: the sign ends once the hands have been still for gapMs (measured from the
    // last moving frame, so a new movement right after the pause ends it too) or at maxMs.
    this.frames.push(frame);
    if (!paused) this.lastMovingAt = t;
    const stillFor = t - this.lastMovingAt;
    const tooLong = t - this.startedAt >= o.maxMs;
    if (!tooLong && stillFor < o.gapMs) return null;

    let frames = this.frames;
    if (!tooLong) {
      // keep one quiet frame after the last movement as the sign's end position
      const cut = frames.findIndex((f) => f.t > this.lastMovingAt);
      if (cut > 0) frames = frames.slice(0, cut + 1);
    }
    const endedAt = frames[frames.length - 1].t;
    const handsRatio = frames.filter((f) => f.hands).length / frames.length;
    this.state = "idle";
    this.frames = [];
    if (paused) {
      this.preRoll = [];
      this.movingSince = null;
      this.cooldownUntil = t + o.cooldownMs;
    } else {
      // this frame already belongs to the next sign
      this.preRoll = [frame];
      this.movingSince = t;
      this.cooldownUntil = 0;
    }
    if (endedAt - this.startedAt < o.minMs) return { type: "cancel", reason: "too short" };
    if (handsRatio < o.minHandsRatio) return { type: "cancel", reason: "hands not visible" };
    return { type: "segment", frames: frames.map((f) => f.features), startedAt: this.startedAt, endedAt, handsRatio };
  }
}

/** Pick `count` evenly spaced frames (like the server does for a clip). */
export function resample(frames, count) {
  if (frames.length <= count) return frames;
  return Array.from({ length: count }, (_, i) => frames[Math.trunc((i * (frames.length - 1)) / (count - 1))]);
}
