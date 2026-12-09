import { api, refresh, current, logout, config } from "/js/session.js";
import { loadDetectors, frameFeatures, packFrames, evenIndices } from "/js/features.js";

const $ = (id) => document.getElementById(id);
const RECORD_MS = 2500;
const TEACH_FRAMES = 16;
const PREDICT_FRAMES = 8;
let minExamples = 3;

let stream = null;
let facingMode = "user";
let busy = false;
let kind = "isl_variant";
let mySigns = {};          // key -> {kind, samples: [...]}
let teamStats = null;
let pendingTeach = null;   // capture waiting for "Save anyway"
let lastCapture = null;    // the last Recognize clip, for Yes / "Which sign was it?"

const readable = (key) => (key || "").replaceAll("_", " ").toUpperCase();
const keyOf = (name) => name.trim().replace(/\s+/g, " ").toLowerCase().replaceAll(" ", "_");
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function toast(text) {
  const element = document.createElement("div");
  element.className = "toast";
  element.textContent = text;
  $("toasts").append(element);
  setTimeout(() => element.remove(), 3800);
}

function message(id, text, tone = "bad", reasons = []) {
  const box = $(id);
  box.className = "alert " + tone;
  box.replaceChildren(document.createTextNode(text));
  if (reasons.length) {
    const list = document.createElement("ul");
    for (const reason of reasons) { const li = document.createElement("li"); li.textContent = reason; list.append(li); }
    box.append(list);
  }
  box.hidden = !text;
}

function updateButtons() {
  const ready = !!stream && !busy;
  $("record").disabled = !ready;
  $("recognize").disabled = !ready;
  for (const id of ["confirmSave", "confirmDiscard", "answerYes", "answerNo", "correctSave", "correctSkip"]) $(id).disabled = busy;
}

// Camera -------------------------------------------------------------------------------

async function startCamera() {
  if (stream) stream.getTracks().forEach((track) => track.stop());
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode, width: { ideal: 640 }, height: { ideal: 480 } }, audio: false,
    });
  } catch (error) {
    stream = null;
    const blocked = error && (error.name === "NotAllowedError" || error.name === "SecurityError");
    message(currentMode() === "teach" ? "teachMessage" : "recognizeMessage",
      blocked ? "Camera access was blocked. Allow the camera for this site in your browser settings, then try again."
              : "Couldn't start the camera. Close other apps or tabs using it and try again.");
    updateButtons();
    return;
  }
  const video = $("video");
  video.srcObject = stream;
  video.style.transform = facingMode === "user" ? "scaleX(-1)" : "none";
  await video.play().catch(() => {});
  $("placeholder").hidden = true;
  $("guide").hidden = false;
  $("startCamera").textContent = "📷 Restart camera";
  const cameras = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
  $("flipCamera").hidden = cameras.length < 2;
  updateButtons();
}

// Recording ------------------------------------------------------------------------------

function pickMimeType() {
  for (const type of ["video/webm;codecs=vp9", "video/webm;codecs=vp8", "video/webm", "video/mp4"]) {
    if (window.MediaRecorder && MediaRecorder.isTypeSupported(type)) return type;
  }
  return "";
}

async function countdown() {
  $("countdown").hidden = false;
  for (const n of [3, 2, 1]) {
    const number = $("countdownNumber");
    number.textContent = n;
    number.replaceWith(number.cloneNode(true)); // restart the pop animation
    await sleep(800);
  }
  $("countdown").hidden = true;
}

/** Record 2.5 s: the video clip plus 16 evenly timed still frames for tracking. */
async function capture() {
  await countdown();
  const video = $("video");
  const mimeType = pickMimeType();
  const chunks = [];
  let recorder = null;
  try {
    recorder = new MediaRecorder(stream, { ...(mimeType ? { mimeType } : {}), videoBitsPerSecond: 1_000_000 });
    recorder.ondataavailable = (event) => { if (event.data && event.data.size) chunks.push(event.data); };
  } catch (_) { recorder = null; } // the clip is optional; frames still work
  const stopped = recorder ? new Promise((resolve) => { recorder.onstop = resolve; }) : Promise.resolve();

  $("badge").hidden = false;
  $("badgeText").textContent = "Recording";
  const started = performance.now();
  recorder && recorder.start();
  const frames = [];
  const timer = setInterval(() => {
    $("progress").style.width = Math.min(100, ((performance.now() - started) / RECORD_MS) * 100) + "%";
  }, 50);
  for (let i = 0; i < TEACH_FRAMES; i++) {
    const due = started + (i * RECORD_MS) / (TEACH_FRAMES - 1);
    const wait = due - performance.now();
    if (wait > 0) await sleep(wait);
    frames.push(await createImageBitmap(video));
  }
  clearInterval(timer);
  recorder && recorder.state !== "inactive" && recorder.stop();
  await stopped;
  $("badge").hidden = true;
  $("progress").style.width = "0";
  const type = (recorder && recorder.mimeType) || mimeType || "video/webm";
  return { bitmaps: frames, clip: chunks.length ? new Blob(chunks, { type: type.split(";")[0] }) : null, features: new Array(TEACH_FRAMES).fill(null) };
}

/** Run MediaPipe on the frames at these positions (skips ones already analyzed). */
async function analyze(captured, indices, label) {
  $("badge").hidden = false;
  let done = 0;
  const todo = [...new Set(indices)].filter((i) => !captured.features[i]);
  for (const index of todo) {
    $("badgeText").textContent = `${label} ${Math.round((done / todo.length) * 100)}%`;
    captured.features[index] = await frameFeatures(captured.bitmaps[index]);
    done++;
    $("progress").style.width = (done / todo.length) * 100 + "%";
    await sleep(0); // let the page repaint
  }
  $("badge").hidden = true;
  $("progress").style.width = "0";
  return packFrames(indices.map((i) => captured.features[i]));
}

function release(captured) {
  if (captured) captured.bitmaps.forEach((bitmap) => bitmap.close && bitmap.close());
}

async function ensureTracking() {
  $("badge").hidden = false;
  $("badgeText").textContent = "Loading hand tracking…";
  try { await loadDetectors(); } finally { $("badge").hidden = true; }
}

// Teaching -------------------------------------------------------------------------------

async function sendExample(name, captured, confirm, chosenKind) {
  const frames = await analyze(captured, [...Array(TEACH_FRAMES).keys()], "Checking");
  const form = new FormData();
  form.append("label", name);
  form.append("frames", JSON.stringify(frames));
  form.append("confirm", confirm ? "true" : "false");
  if (chosenKind) form.append("kind", chosenKind);
  if (captured.clip) form.append("clip", captured.clip, "clip." + (captured.clip.type.includes("mp4") ? "mp4" : "webm"));
  return api("/api/examples", { method: "POST", body: form });
}

function teachResult(result, captured, name) {
  const sign = readable(result.label);
  if (result.saved) {
    const left = Math.max(0, minExamples - result.samples_for_sign);
    const more = left ? ` ${left} more to go.` : " It can now be recognized. 🎉";
    message("teachMessage", `Saved example ${result.samples_for_sign} of ${sign}.${more}`, "ok", result.reasons);
    toast(`✅ ${sign} saved`);
    release(captured);
    return;
  }
  if (result.decision === "needs_confirmation") {
    pendingTeach = { captured, name };
    message("teachMessage", "Check this one before it's saved:", "warn", result.reasons);
    $("confirmBox").hidden = false;
    return;
  }
  message("teachMessage", "Not saved. Please record it again:", "bad", result.reasons);
  release(captured);
}

async function recordExample() {
  const name = $("signName").value.trim();
  if (!name) { message("teachMessage", "Type the sign's name first.", "warn"); $("signName").focus(); return; }
  busy = true; updateButtons();
  $("confirmBox").hidden = true; pendingTeach = null;
  message("teachMessage", "");
  let captured = null;
  try {
    await ensureTracking();
    captured = await capture();
    const result = await sendExample(name, captured, false, mySigns[keyOf(name)] ? null : kind);
    teachResult(result, captured, name);
    await loadMine();
  } catch (error) {
    message("teachMessage", error.message);
    release(captured);
  } finally {
    busy = false; updateButtons(); renderStep();
  }
}

async function confirmPending(save) {
  const pending = pendingTeach;
  pendingTeach = null;
  $("confirmBox").hidden = true;
  if (!pending) return;
  if (!save) { release(pending.captured); message("teachMessage", "Discarded. Nothing was saved.", "warn"); return; }
  busy = true; updateButtons();
  try {
    teachResult(await sendExample(pending.name, pending.captured, true, null), pending.captured, pending.name);
    await loadMine();
  } catch (error) {
    message("teachMessage", error.message);
  } finally {
    busy = false; updateButtons(); renderStep();
  }
}

// Recognizing ------------------------------------------------------------------------------

function showResult(result) {
  const box = $("result");
  box.className = "result";
  const verdicts = {
    accepted: ["ok", "✅ Recognized"], confirm: ["ask", "🤔 Not sure"], rejected: ["bad", "❌ Not recognized"],
  };
  const [tone, text] = verdicts[result.decision] || verdicts.rejected;
  const shown = result.decision === "rejected" ? "?" : readable(result.suggestion);
  box.innerHTML = "";
  const verdict = document.createElement("span"); verdict.className = "verdict " + tone; verdict.textContent = text;
  const label = document.createElement("div"); label.className = "label"; label.textContent = shown;
  if (tone === "ok") label.classList.add("gradient-text");
  const meta = document.createElement("div"); meta.className = "meta";
  meta.textContent = result.decision === "rejected" ? result.reason
    : `${result.kind === "custom_gesture" ? "Custom gesture" : "ISL sign"} · taught by ${result.taught_by} ${result.taught_by === 1 ? "person" : "people"}`;
  const meter = document.createElement("div"); meter.className = "meter";
  const fill = document.createElement("i"); fill.style.width = "0"; meter.append(fill);
  const ranking = document.createElement("ul"); ranking.className = "ranking";
  for (const item of result.ranking || []) {
    const li = document.createElement("li");
    li.innerHTML = "<span></span><span></span>";
    li.firstChild.textContent = readable(item.label);
    li.lastChild.textContent = "distance " + item.distance.toFixed(3);
    ranking.append(li);
  }
  box.append(verdict, label, meta, meter, ranking);
  requestAnimationFrame(() => { fill.style.width = Math.round(result.confidence * 100) + "%"; });
}

async function recognizeSign() {
  if (teamStats && teamStats.signs < 2) {
    message("recognizeMessage", `The team needs at least 2 signs with ${minExamples}+ clips each before recognizing. Teach a few first!`, "warn");
    return;
  }
  busy = true; updateButtons();
  $("answerBox").hidden = true; $("correctBox").hidden = true;
  message("recognizeMessage", "");
  release(lastCapture); lastCapture = null;
  try {
    await ensureTracking();
    const captured = await capture();
    const frames = await analyze(captured, evenIndices(TEACH_FRAMES, PREDICT_FRAMES), "Recognizing");
    const result = await api("/api/recognize", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ frames }),
    });
    lastCapture = { ...captured, suggestion: result.suggestion };
    showResult(result);
    if (result.decision === "confirm") {
      $("answerQuestion").textContent = `Was this ${readable(result.suggestion)}?`;
      $("answerBox").hidden = false;
    } else if (result.decision === "accepted") {
      $("answerQuestion").textContent = "Was that right?";
      $("answerBox").hidden = false;
    } else {
      $("correctBox").hidden = false;
    }
  } catch (error) {
    message("recognizeMessage", error.message);
  } finally {
    busy = false; updateButtons();
  }
}

async function learnFrom(name) {
  if (!lastCapture || !name.trim()) { message("recognizeMessage", "Type the sign name first.", "warn"); return; }
  busy = true; updateButtons();
  try {
    const result = await sendExample(name.trim(), lastCapture, true, mySigns[keyOf(name)] ? null : "isl_variant");
    $("answerBox").hidden = true; $("correctBox").hidden = true;
    if (result.saved) {
      message("recognizeMessage", `Thanks! Saved as an example of ${readable(result.label)}, so it'll recognize it better next time.`, "ok");
      toast(`🧠 Learned from your answer`);
      release(lastCapture); lastCapture = null;
    } else {
      message("recognizeMessage", "That clip couldn't be used:", "bad", result.reasons);
    }
    await loadMine();
  } catch (error) {
    message("recognizeMessage", error.message);
  } finally {
    busy = false; updateButtons();
  }
}

// Your signs ---------------------------------------------------------------------------------

function renderSigns() {
  const list = $("signsList");
  list.replaceChildren();
  const entries = Object.entries(mySigns).sort((a, b) => a[0].localeCompare(b[0]));
  $("signsEmpty").hidden = entries.length > 0;
  let clips = 0;
  for (const [key, sign] of entries) {
    clips += sign.samples.length;
    const item = document.createElement("li");
    const details = document.createElement("details");
    details.className = "sign-item";
    const summary = document.createElement("summary");
    const initial = document.createElement("span"); initial.className = "initial"; initial.textContent = readable(key)[0] || "?";
    const name = document.createElement("span"); name.className = "name";
    const title = document.createElement("strong"); title.textContent = readable(key);
    const sub = document.createElement("span");
    sub.textContent = `${sign.samples.length} clip${sign.samples.length === 1 ? "" : "s"} · ${sign.kind === "custom_gesture" ? "custom gesture" : "ISL sign"}`;
    name.append(title, sub);
    const dots = document.createElement("span"); dots.className = "dots"; dots.title = `${Math.min(sign.samples.length, minExamples)} of ${minExamples}`;
    for (let i = 0; i < minExamples; i++) { const dot = document.createElement("i"); if (i < sign.samples.length) dot.className = "on"; dots.append(dot); }
    summary.append(initial, name, dots);
    const rows = document.createElement("div"); rows.className = "clips";
    sign.samples.forEach((sample, index) => {
      const row = document.createElement("div"); row.className = "clip-row";
      const info = document.createElement("span");
      const when = sample.created ? new Date(sample.created.replace(" ", "T")).toLocaleString() : "";
      const confirmed = sample.gate && sample.gate.confirmed_by_user;
      info.innerHTML = `<span class="tag ${confirmed ? "warn" : "ok"}"></span> `;
      info.firstChild.textContent = confirmed ? "you confirmed" : "passed check";
      info.append(document.createTextNode(`Clip ${index + 1}${when ? " · " + when : ""}`));
      const remove = document.createElement("button");
      remove.className = "btn btn-bad btn-sm"; remove.type = "button"; remove.textContent = "Undo";
      remove.onclick = async () => {
        if (!confirm(`Remove clip ${index + 1} of ${readable(key)}?`)) return;
        remove.disabled = true;
        try { await api(`/api/examples/${encodeURIComponent(sample.id)}`, { method: "DELETE" }); toast("Clip removed"); await loadMine(); }
        catch (error) { toast(error.message); remove.disabled = false; }
      };
      row.append(info, remove);
      rows.append(row);
    });
    details.append(summary, rows);
    item.append(details);
    list.append(item);
  }
  $("statSigns").textContent = entries.length;
  $("statClips").textContent = clips;

  // Quick picks and the "Which sign was it?" suggestions use only your own signs.
  const chips = $("signChips");
  chips.replaceChildren();
  for (const [key] of entries.slice(0, 12)) {
    const chip = document.createElement("button");
    chip.type = "button"; chip.className = "chip"; chip.textContent = readable(key);
    chip.onclick = () => { $("signName").value = key.replaceAll("_", " "); renderStep(); };
    chips.append(chip);
  }
  chips.hidden = entries.length === 0;
  $("mySignNames").replaceChildren(...entries.map(([key]) => { const o = document.createElement("option"); o.value = key.replaceAll("_", " "); return o; }));
  renderStep();
}

function renderStep() {
  const name = $("signName").value.trim();
  const sign = name ? mySigns[keyOf(name)] : null;
  $("stepBar").hidden = !name;
  const count = sign ? sign.samples.length : 0;
  $("stepText").textContent = count >= minExamples ? `${count} clips · ready ✨` : `${count} of ${minExamples} clips`;
  $("stepTrack").style.width = Math.min(100, (count / minExamples) * 100) + "%";
  // An existing sign keeps the type it was first saved with.
  const locked = !!sign;
  if (locked) setKind(sign.kind);
  $("kindIsl").disabled = locked; $("kindCustom").disabled = locked;
}

function setKind(next) {
  kind = next;
  $("kindIsl").setAttribute("aria-pressed", String(kind === "isl_variant"));
  $("kindCustom").setAttribute("aria-pressed", String(kind === "custom_gesture"));
}

async function loadMine() {
  const [mine, stats] = await Promise.all([api("/api/me/examples"), api("/api/stats").catch(() => null)]);
  mySigns = mine.signs || {};
  renderSigns();
  if (stats) {
    teamStats = stats;
    $("statTeam").textContent = stats.signs;
    $("statPeople").textContent = stats.people;
  }
}

// Modes ---------------------------------------------------------------------------------------

function currentMode() { return $("modeTeach").getAttribute("aria-selected") === "true" ? "teach" : "recognize"; }
function setMode(mode) {
  $("modeTeach").setAttribute("aria-selected", String(mode === "teach"));
  $("modeRecognize").setAttribute("aria-selected", String(mode === "recognize"));
  $("teachPanel").hidden = mode !== "teach";
  $("recognizePanel").hidden = mode !== "recognize";
}

// Start ----------------------------------------------------------------------------------------

async function start() {
  const saved = await refresh().catch(() => current());
  if (!saved) { location.replace("/login"); return; }
  const name = saved.record.name || saved.record.email.split("@")[0];
  $("userName").textContent = name;
  $("userEmail").textContent = saved.record.email;
  $("avatar").textContent = (name[0] || "?").toUpperCase();
  $("greeting").innerHTML = 'Hello, <span class="gradient-text"></span> 👋';
  $("greeting").querySelector("span").textContent = name.split(" ")[0];
  $("loading").hidden = true;

  config().then((c) => { minExamples = c.min_examples_per_sign || 3; renderStep(); }).catch(() => {});
  loadMine().catch((error) => message("teachMessage", error.message, "warn"));
  // Start downloading the tracking models now so the first recording is quick.
  setTimeout(() => loadDetectors().catch(() => {}), 500);
}

$("logout").onclick = () => { logout(); location.replace("/login"); };
$("startCamera").onclick = startCamera;
$("flipCamera").onclick = () => { facingMode = facingMode === "user" ? "environment" : "user"; startCamera(); };
$("modeTeach").onclick = () => setMode("teach");
$("modeRecognize").onclick = () => setMode("recognize");
$("kindIsl").onclick = () => setKind("isl_variant");
$("kindCustom").onclick = () => setKind("custom_gesture");
$("signName").addEventListener("input", renderStep);
$("record").onclick = recordExample;
$("confirmSave").onclick = () => confirmPending(true);
$("confirmDiscard").onclick = () => confirmPending(false);
$("recognize").onclick = recognizeSign;
$("answerYes").onclick = () => learnFrom(lastCapture ? lastCapture.suggestion.replaceAll("_", " ") : "");
$("answerNo").onclick = () => { $("answerBox").hidden = true; $("correctBox").hidden = false; $("correctName").focus(); };
$("correctSave").onclick = () => learnFrom($("correctName").value);
$("correctSkip").onclick = () => {
  $("correctBox").hidden = true; release(lastCapture); lastCapture = null;
  message("recognizeMessage", "Okay, nothing was saved.", "warn");
};

start();
