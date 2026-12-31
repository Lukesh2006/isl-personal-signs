import { api, refresh, current, logout, config } from "/js/session.js";
import { loadDetectors, frameFeatures, packFrames, evenIndices } from "/js/features.js";
import { Segmenter, resample } from "/js/live.js";
import { SigningAvatar, motionIndex, loadMotion } from "/js/avatar.js";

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
let live = false;          // continuous recognition running
let vocab = [];            // the team's sign names, for "Show a sign"
const clipLinks = new Map(); // label -> {url, until}
let lexicon = { languages: {}, words: {} };  // /lexicon.json: every sign's word in each language
let lang = "en";           // en, ta, hi, te, ml (saved in localStorage)
let lastResult = null;     // the last Recognize-once result, re-rendered when the language changes

const readable = (key) => (key || "").replaceAll("_", " ").toUpperCase();
const keyOf = (name) => name.trim().replace(/\s+/g, " ").toLowerCase().replaceAll(" ", "_");
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// Languages ---------------------------------------------------------------------------------------

const LANGUAGES = { en: { name: "English", speech: "en-IN" }, ta: { name: "தமிழ்", speech: "ta-IN" }, hi: { name: "हिन्दी", speech: "hi-IN" },
                    te: { name: "తెలుగు", speech: "te-IN" }, ml: { name: "മലയാളം", speech: "ml-IN" } };

/** The word for a sign in the chosen language; the sign's own name when the dictionary lacks it. */
function wordIn(label, code = lang) {
  const entry = lexicon.words[label];
  if (entry && entry[code] && code !== "en") return entry[code];
  return readable(label);
}

/** A chip / caption: the word in the chosen language, with the English name underneath when they differ. */
function fillWord(element, label) {
  element.replaceChildren();
  const main = document.createElement("span"); main.className = "w"; main.textContent = wordIn(label);
  element.append(main);
  if (lang !== "en" && lexicon.words[label] && lexicon.words[label][lang]) {
    const sub = document.createElement("small"); sub.className = "w-en"; sub.textContent = readable(label);
    element.append(sub);
  }
}

function setLang(code) {
  lang = LANGUAGES[code] ? code : "en";
  try { localStorage.setItem("ps-lang", lang); } catch (_) { /* private mode */ }
  $("langPick").value = lang;
  document.documentElement.lang = lang;
  $("showText").placeholder = { en: "e.g. hello thank you", ta: "எ.கா. வணக்கம் நன்றி", hi: "जैसे नमस्ते धन्यवाद", te: "ఉదా. నమస్కారం ధన్యవాదాలు", ml: "ഉദാ. നമസ്കാരം നന്ദി" }[lang];
  $("micButton").title = `Speak in ${LANGUAGES[lang].name}`;
  renderVocab();
  renderSigns();
  if (lastResult) showResult(lastResult);
  for (const chip of $("sentence").querySelectorAll(".word.ok[data-label]")) fillWord(chip, chip.dataset.label);
  refreshLiveSuggestions();
}

async function loadLexicon() {
  try {
    const response = await fetch("/lexicon.json");
    if (response.ok) lexicon = await response.json();
  } catch (_) { /* English only until it loads */ }
  setLang(lang);
}

// Speech: the browser's voices and speech recognition in the chosen language ------------------

let voiceWarned = "";
function voiceFor(code) {
  const voices = speechSynthesis.getVoices();
  return voices.find((v) => v.lang.toLowerCase().startsWith(code)) || null;
}

/** Speak text in the chosen language; falls back to the English text when the device has no such voice. */
function say(text, english = text) {
  if (!("speechSynthesis" in window)) return;
  const voice = voiceFor(lang);
  const spoken = voice || lang === "en" ? text : english;
  const utterance = new SpeechSynthesisUtterance(spoken);
  utterance.lang = voice ? voice.lang : LANGUAGES[lang].speech;
  if (voice) utterance.voice = voice;
  else if (lang !== "en" && voiceWarned !== lang) { voiceWarned = lang; toast(`No ${LANGUAGES[lang].name} voice on this device: speaking English instead.`); }
  speechSynthesis.cancel();
  speechSynthesis.speak(utterance);
}

let listening = false;
function listen() {
  if (listening) return;
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) { message("showMessage", "Voice input needs Chrome or Edge.", "warn"); return; }
  const recognizer = new Recognition();
  recognizer.lang = LANGUAGES[lang].speech;
  recognizer.interimResults = false;
  recognizer.maxAlternatives = 1;
  listening = true;
  $("micButton").classList.add("active");
  message("showMessage", `Listening (${LANGUAGES[lang].name})… say the words.`, "ok");
  recognizer.onresult = (event) => {
    const heard = Array.from(event.results).map((r) => r[0].transcript).join(" ").trim();
    $("showText").value = heard;
    message("showMessage", "");
    renderVocab();
    showSentence();
  };
  recognizer.onerror = (event) => {
    const why = { "not-allowed": "Microphone access was blocked.", "no-speech": "Nothing was heard.", network: "Speech recognition needs an internet connection.",
                  "language-not-supported": `${LANGUAGES[lang].name} speech recognition is not available in this browser.` }[event.error] || `Voice input failed (${event.error}).`;
    message("showMessage", why, "warn");
  };
  recognizer.onend = () => { listening = false; $("micButton").classList.remove("active"); };
  try { recognizer.start(); } catch (error) { listening = false; $("micButton").classList.remove("active"); message("showMessage", error.message); }
}

// Sentence suggestions ("Did you mean…") ------------------------------------------------------

let suggestRun = 0;
/** `query`: a list of sign labels, or {text} typed in the current language. `onPick(suggestion)` replaces the default tap action. */
async function renderSuggestions(query, boxId, chipsId, onPick = null) {
  const run = ++suggestRun;
  const box = $(boxId);
  const body = Array.isArray(query) ? { labels: query, lang } : { ...query, lang };
  if ((body.labels && !body.labels.length) || (!body.labels && !(body.text || "").trim())) { box.hidden = true; return; }
  try {
    const data = await api("/api/phrase", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (run !== suggestRun) return;
    const chips = $(chipsId);
    chips.replaceChildren();
    for (const suggestion of data.suggestions || []) {
      const chip = document.createElement("button");
      chip.type = "button"; chip.className = "chip suggestion";
      const main = document.createElement("span"); main.textContent = suggestion.text;
      chip.append(main);
      if (suggestion.source === "ai") {  // written by the language model from the signs: check it means what you meant
        chip.classList.add("ai");
        chip.title = "Written by AI from these signs - check that it says what you meant";
        main.textContent = "✨ " + suggestion.text;
      }
      if (lang !== "en") { const sub = document.createElement("small"); sub.textContent = suggestion.en; chip.append(sub); }
      chip.onclick = onPick ? () => onPick(suggestion) : () => { say(suggestion.text, suggestion.en); for (const label of suggestion.labels) playInPip(label); };
      chips.append(chip);
    }
    box.hidden = chips.children.length === 0;
  } catch (_) { box.hidden = true; }
}

function refreshLiveSuggestions() {
  if ($("livePanel").hidden) return;
  const labels = Array.from($("sentence").querySelectorAll(".word.ok[data-label]")).map((chip) => chip.dataset.label).slice(-4);
  renderSuggestions(labels, "liveSuggestBox", "liveSuggestChips");
}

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
  $("recognize").disabled = !ready || live;
  $("liveToggle").disabled = !stream || (busy && !live);
  for (const id of ["confirmSave", "confirmDiscard", "answerYes", "answerNo", "correctSave", "correctSkip"]) $(id).disabled = busy;
}

/** The camera picture's width / height: the server uses it to compare phone and laptop clips fairly. */
function videoAspect() {
  const video = $("video");
  return video.videoWidth && video.videoHeight ? video.videoWidth / video.videoHeight : null;
}

// Camera -------------------------------------------------------------------------------

async function startCamera() {
  if (live) stopLive();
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
  setTimeout(checkPictureBrightness, 2500);
  const cameras = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput");
  $("flipCamera").hidden = cameras.length < 2;
  updateButtons();
}

/** Warn when the camera delivers a black picture (lens cover, dark room, camera used elsewhere). */
function checkPictureBrightness() {
  const video = $("video");
  if (!stream || !video.videoWidth) return;
  const canvas = document.createElement("canvas");
  canvas.width = 64; canvas.height = 48;
  const context = canvas.getContext("2d");
  context.drawImage(video, 0, 0, 64, 48);
  const data = context.getImageData(0, 0, 64, 48).data;
  let sum = 0;
  for (let i = 0; i < data.length; i += 4) sum += data[i] + data[i + 1] + data[i + 2];
  const mean = sum / (data.length / 4) / 3;
  if (mean < 25) {
    message(currentMode() === "teach" ? "teachMessage" : "recognizeMessage",
      "The camera picture is almost black. Check the lens cover or privacy switch, turn on a light, or close other apps using the camera, then press Restart camera.", "warn");
  }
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
  return { bitmaps: frames, clip: chunks.length ? new Blob(chunks, { type: type.split(";")[0] }) : null,
           features: new Array(TEACH_FRAMES).fill(null), aspect: videoAspect() };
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
  if (captured && captured.bitmaps) captured.bitmaps.forEach((bitmap) => bitmap.close && bitmap.close());
}

async function ensureTracking() {
  $("badge").hidden = false;
  $("badgeText").textContent = "Loading hand tracking…";
  try { await loadDetectors(); } finally { $("badge").hidden = true; }
}

// Teaching -------------------------------------------------------------------------------

async function sendExample(name, captured, confirm, chosenKind, pos = "") {
  const frames = captured.frames || await analyze(captured, [...Array(TEACH_FRAMES).keys()], "Checking");
  const form = new FormData();
  form.append("label", name);
  form.append("frames", JSON.stringify(frames));
  form.append("confirm", confirm ? "true" : "false");
  if (captured.aspect) form.append("aspect", String(captured.aspect));
  if (chosenKind) form.append("kind", chosenKind);
  if (pos) form.append("pos", pos);
  if (captured.clip) form.append("clip", captured.clip, "clip." + (captured.clip.type.includes("mp4") ? "mp4" : "webm"));
  return api("/api/examples", { method: "POST", body: form });
}

/** The word type chosen in the Teach form (empty = Auto / in the dictionary). */
function chosenPos() {
  return $("posPick").disabled ? "" : $("posPick").value;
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
    const result = await sendExample(name, captured, false, mySigns[keyOf(name)] ? null : kind, chosenPos());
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
    teachResult(await sendExample(pending.name, pending.captured, true, null, chosenPos()), pending.captured, pending.name);
    await loadMine();
  } catch (error) {
    message("teachMessage", error.message);
  } finally {
    busy = false; updateButtons(); renderStep();
  }
}

// Recognizing ------------------------------------------------------------------------------

function showResult(result) {
  lastResult = result;
  const box = $("result");
  box.className = "result";
  const verdicts = {
    accepted: ["ok", "✅ Recognized"], confirm: ["ask", "🤔 Not sure"], rejected: ["bad", "❌ Not recognized"],
  };
  const [tone, text] = verdicts[result.decision] || verdicts.rejected;
  const shown = result.decision === "rejected" ? "?" : wordIn(result.suggestion);
  box.innerHTML = "";
  const verdict = document.createElement("span"); verdict.className = "verdict " + tone; verdict.textContent = text;
  const label = document.createElement("div"); label.className = "label"; label.textContent = shown;
  if (tone === "ok") label.classList.add("gradient-text");
  const meta = document.createElement("div"); meta.className = "meta";
  const english = result.decision !== "rejected" && lang !== "en" && shown !== readable(result.suggestion) ? `${readable(result.suggestion)} · ` : "";
  meta.textContent = result.decision === "rejected" ? result.reason
    : `${english}${result.kind === "custom_gesture" ? "Custom gesture" : "ISL sign"} · taught by ${result.taught_by} ${result.taught_by === 1 ? "person" : "people"}`;
  const meter = document.createElement("div"); meter.className = "meter";
  const fill = document.createElement("i"); fill.style.width = "0"; meter.append(fill);
  const ranking = document.createElement("ul"); ranking.className = "ranking";
  for (const item of result.ranking || []) {
    const li = document.createElement("li");
    li.innerHTML = "<span></span><span></span>";
    li.firstChild.textContent = wordIn(item.label) + (lang !== "en" && wordIn(item.label) !== readable(item.label) ? ` (${readable(item.label)})` : "");
    li.lastChild.textContent = "distance " + item.distance.toFixed(3);
    if (item.label !== result.suggestion) {
      const pick = document.createElement("button");
      pick.type = "button"; pick.className = "btn btn-ghost btn-sm"; pick.textContent = "It was this";
      pick.onclick = () => learnFrom(item.label.replaceAll("_", " "));
      li.append(pick);
    }
    ranking.append(li);
  }
  box.append(verdict, label, meta, meter, ranking);
  requestAnimationFrame(() => { fill.style.width = Math.round(result.confidence * 100) + "%"; });
  // The sign is shown above as it was recognized; sentences it may be part of are only a suggestion.
  renderSuggestions(result.decision === "rejected" ? [] : [result.suggestion], "suggestBox", "suggestChips");
  if (result.decision === "accepted" && speakWords) say(wordIn(result.suggestion), readable(result.suggestion));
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
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ frames, aspect: captured.aspect }),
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


// Live: continuous signing -------------------------------------------------------------------

const LIVE_FRAMES = 12;         // frames sent per detected sign
let liveSeq = 0;                // keeps recognized words in signing order
let liveDone = 0;
const liveQueue = new Map();    // seq -> chip element waiting for its result
let speakWords = false;
let showSigns = false;

function liveStatus(text, tone = "") {
  const box = $("liveStatus");
  box.textContent = text;
  box.className = "live-status " + tone;
}

function addChip(seq) {
  const chip = document.createElement("span");
  chip.className = "word pending";
  chip.textContent = "…";
  chip.dataset.seq = seq;
  $("sentence").append(chip);
  $("sentenceEmpty").hidden = true;
  $("sentence").scrollLeft = $("sentence").scrollWidth;
  return chip;
}

function speak(word) {
  if (!speakWords) return;
  say(wordIn(word), readable(word));
}

/** A playable link for a sign's clip (the person's own if they have one), cached while it is valid. */
async function clipLink(label) {
  const cached = clipLinks.get(label);
  if (cached && cached.until > Date.now()) return cached.url;
  const data = await api("/api/show", { method: "POST", headers: { "Content-Type": "application/json" },
                                         body: JSON.stringify({ text: label.replaceAll("_", " ") }) });
  const url = data.parts && data.parts[0] && data.parts[0].url;
  clipLinks.set(label, { url, until: Date.now() + 8 * 60 * 1000 });
  return url;
}

const pipQueue = [];
let pipPlaying = false;
async function playInPip(label) {
  pipQueue.push(label);
  if (pipPlaying) return;
  pipPlaying = true;
  const pip = $("pip");
  try {
    while (pipQueue.length) {
      const next = pipQueue.shift();
      $("pipLabel").textContent = wordIn(next);
      const motion = await motionFor(next);
      if (motion) {
        if (!pipAvatarView) { try { pipAvatarView = new SigningAvatar($("pipAvatar"), { small: true }); } catch (_) { pipAvatarView = null; } }
        if (pipAvatarView) {
          pip.hidden = true; $("pipAvatar").hidden = false; pipAvatarView.resize();
          await pipAvatarView.play(motion);
          continue;
        }
      }
      const url = await clipLink(next).catch(() => null);
      if (!url) continue;
      $("pipAvatar").hidden = true;
      pip.hidden = false;
      pip.src = url;
      await pip.play().catch(() => {});
      await new Promise((resolve) => { pip.onended = resolve; pip.onerror = resolve; setTimeout(resolve, 6000); });
    }
  } finally {
    pipPlaying = false;
    setTimeout(() => { if (!pipPlaying) { pip.hidden = true; $("pipAvatar").hidden = true; } }, 1500);
  }
}

function settleChip(chip, result, segment) {
  chip.classList.remove("pending");
  const word = result.suggestion;
  if (result.decision === "accepted") {
    chip.className = "word ok";
    chip.dataset.label = word;
    fillWord(chip, word);
    chip.title = `${readable(word)} · distance ${result.ranking[0].distance.toFixed(2)}`;
    speak(word);
    if (showSigns) playInPip(result.suggestion);
    refreshLiveSuggestions();
  } else if (result.decision === "confirm") {
    chip.className = "word ask";
    chip.textContent = "";
    const text = document.createElement("span"); text.textContent = wordIn(word) + "?";
    const yes = document.createElement("button"); yes.type = "button"; yes.textContent = "✓"; yes.title = "Yes, teach it this";
    const no = document.createElement("button"); no.type = "button"; no.textContent = "✕"; no.title = "No";
    yes.onclick = async () => {
      yes.disabled = no.disabled = true;
      try {
        const saved = await sendExample(result.suggestion.replaceAll("_", " "), { frames: segment.frames, aspect: segment.aspect }, true,
                                        mySigns[result.suggestion] ? null : "isl_variant");
        if (saved.saved) { chip.className = "word ok"; chip.dataset.label = word; fillWord(chip, word); toast("🧠 Learned " + readable(word)); speak(word); refreshLiveSuggestions(); loadMine().catch(() => {}); }
        else { chip.className = "word bad"; chip.textContent = wordIn(word) + " ✕"; toast("That take couldn't be used: " + (saved.reasons[0] || "")); }
      } catch (error) { toast(error.message); yes.disabled = no.disabled = false; }
    };
    no.onclick = () => {
      const others = (result.ranking || []).filter((item) => item.label !== result.suggestion).slice(0, 2);
      if (!others.length) { chip.remove(); return; }
      chip.replaceChildren();
      const ask = document.createElement("span"); ask.textContent = "was it";
      chip.append(ask);
      for (const item of others) {
        const pick = document.createElement("button"); pick.type = "button"; pick.className = "alt"; pick.textContent = wordIn(item.label);
        pick.onclick = async () => {
          chip.querySelectorAll("button").forEach((b) => { b.disabled = true; });
          try {
            const saved = await sendExample(item.label.replaceAll("_", " "), { frames: segment.frames, aspect: segment.aspect }, true, mySigns[item.label] ? null : "isl_variant");
            if (saved.saved) { chip.className = "word ok"; chip.dataset.label = item.label; fillWord(chip, item.label); toast("🧠 Learned " + readable(item.label)); refreshLiveSuggestions(); loadMine().catch(() => {}); }
            else { chip.className = "word bad"; chip.textContent = wordIn(item.label) + " ✕"; }
          } catch (error) { toast(error.message); chip.remove(); }
        };
        chip.append(pick);
      }
      const none = document.createElement("button"); none.type = "button"; none.textContent = "✕"; none.title = "None of these"; none.onclick = () => chip.remove();
      chip.append(none);
    };
    chip.append(text, yes, no);
  } else {
    chip.className = "word bad";
    chip.textContent = "?";
    chip.title = result.reason || "Not recognized";
    setTimeout(() => chip.classList.add("fade"), 2500);
  }
}

async function recognizeSegment(segment) {
  const seq = ++liveSeq;
  const chip = addChip(seq);
  liveQueue.set(seq, chip);
  try {
    const frames = packFrames(resample(segment.frames, LIVE_FRAMES));
    const result = await api("/api/recognize", { method: "POST", headers: { "Content-Type": "application/json" },
                                                 body: JSON.stringify({ frames, aspect: segment.aspect }) });
    settleChip(chip, result, { frames, aspect: segment.aspect });
  } catch (error) {
    chip.className = "word bad"; chip.textContent = "!"; chip.title = error.message;
    if (/needs at least/.test(error.message)) { stopLive(); message("recognizeMessage", error.message, "warn"); }
  } finally {
    liveQueue.delete(seq);
    liveDone++;
  }
}

async function liveLoop() {
  const video = $("video");
  const segmenter = new Segmenter();
  let frames = 0, started = performance.now();
  while (live) {
    const t = performance.now();
    let features = null;
    try {
      const bitmap = await createImageBitmap(video);
      features = await frameFeatures(bitmap);
      bitmap.close && bitmap.close();
    } catch (_) { /* a dropped frame */ }
    if (!live) break;
    if (features) {
      const event = segmenter.push(features, t);
      if (event && event.type === "start") { liveStatus("✋ Signing…", "on"); $("badge").hidden = false; $("badgeText").textContent = "Signing"; }
      else if (event && event.type === "segment") {
        $("badge").hidden = true;
        liveStatus("🔍 Recognizing… keep going", "");
        recognizeSegment({ ...event, aspect: videoAspect() });
      } else if (event && event.type === "cancel") {
        $("badge").hidden = true;
        liveStatus("Listening… make a sign, then pause", "");
      }
    }
    frames++;
    if (frames % 20 === 0) $("liveRate").textContent = `${(frames / ((performance.now() - started) / 1000)).toFixed(1)} fps`;
    const elapsed = performance.now() - t;
    await sleep(Math.max(0, 90 - elapsed));
  }
}

async function startLive() {
  if (!stream) return;
  if (teamStats && teamStats.signs < 2) {
    message("recognizeMessage", `The team needs at least 2 signs with ${minExamples}+ clips each before recognizing. Teach a few first!`, "warn");
    return;
  }
  message("recognizeMessage", "");
  $("answerBox").hidden = true; $("correctBox").hidden = true;
  live = true;
  $("liveToggle").textContent = "⏹ Stop live";
  $("liveToggle").classList.add("active");
  $("livePanel").hidden = false;
  $("guide").hidden = true;
  updateButtons();
  liveStatus("Loading hand tracking…");
  try { await loadDetectors(); } catch (error) { message("recognizeMessage", error.message); stopLive(); return; }
  liveStatus("Listening… make a sign, then pause");
  liveLoop();
}

function stopLive() {
  live = false;
  $("liveToggle").textContent = "🎥 Live";
  $("liveToggle").classList.remove("active");
  $("badge").hidden = true;
  if (stream) $("guide").hidden = false;
  liveStatus("Stopped");
  updateButtons();
}

// Show a sign (text to sign) ----------------------------------------------------------------------

let playing = false;
let playRun = 0;
let avatar = null;       // the big signing figure (Show mode)
let pipAvatarView = null; // the small one in the camera corner (Live mode)

function stageAvatar() {
  if (!avatar) {
    try { avatar = new SigningAvatar($("avatarStage")); } catch (error) { console.warn("3D avatar unavailable", error); avatar = null; }
  }
  return avatar;
}

async function motionFor(label) {
  const index = await motionIndex();
  if (!index.signs || !index.signs[label]) return null;
  return loadMotion(label).catch(() => null);
}

function showAvatar(on) {
  $("avatarStage").hidden = !on;
  $("player").hidden = on;
  if (on && avatar) avatar.resize();
}

function renderVocab() {
  const chips = $("vocabChips");
  chips.replaceChildren();
  const typed = ($("showText").value.split(/\s+/).pop() || "").toLowerCase();
  const matches = (sign) => !typed || sign.label.replaceAll("_", " ").startsWith(typed) || wordIn(sign.label).toLowerCase().startsWith(typed);
  const matching = vocab.filter((s) => (s.has_clip || s.has_motion) && matches(s));
  const shown = typed ? matching : matching.slice(0, 40);
  for (const sign of shown) {
    const chip = document.createElement("button");
    chip.type = "button"; chip.className = "chip";
    fillWord(chip, sign.label);
    chip.title = sign.ready ? "Taught by the team" : "Not enough clips to recognize yet, but it can be shown";
    chip.onclick = () => { const box = $("showText"); box.value = (box.value.trim() + " " + wordIn(sign.label).toLowerCase()).trim(); box.focus(); renderVocab(); showSuggestionsSoon(); };
    chips.append(chip);
  }
  if (!typed && matching.length > shown.length) {
    const more = document.createElement("span"); more.className = "chip-more"; more.textContent = `+${matching.length - shown.length} more: start typing to filter`;
    chips.append(more);
  }
  $("vocabEmpty").hidden = vocab.some((s) => s.has_clip || s.has_motion);
}

async function loadVocab() {
  try {
    const [data, index] = await Promise.all([api("/api/vocabulary"), motionIndex()]);
    vocab = data.signs || [];
    for (const sign of vocab) sign.has_motion = !!(index.signs && index.signs[sign.label]);
    renderVocab();
    $("teamSignNames").replaceChildren(...vocab.map((s) => { const o = document.createElement("option"); o.value = s.label.replaceAll("_", " "); return o; }));
  } catch (_) { /* shown on next try */ }
}

function captionWords(parts, activeIndex) {
  const strip = $("captions");
  strip.replaceChildren();
  strip.classList.toggle("many", parts.length > 5);  // long sentences: smaller chips so they stay off the face
  parts.forEach((part, index) => {
    const span = document.createElement("span");
    span.textContent = part.label ? wordIn(part.label) : (part.text || part.word);
    span.className = part.url ? (index === activeIndex ? "now" : "") : (part.filler ? "filler" : "missing");
    strip.append(span);
  });
}

/** Play typed/spoken words (any language) or, from a suggestion, an exact list of signs. */
async function showSentence(labels = null) {
  const text = $("showText").value.trim();
  if (!text && !labels) { message("showMessage", "Type a word, pick one below, or tap 🎤 and say it.", "warn"); return; }
  const run = ++playRun;
  playing = true;
  $("showPlay").disabled = true;
  message("showMessage", "");
  $("placeholder").hidden = true; $("video").hidden = true; $("guide").hidden = true;
  const figure = stageAvatar();
  showAvatar(!!figure);
  try {
    const data = await api("/api/show", { method: "POST", headers: { "Content-Type": "application/json" },
                                          body: JSON.stringify(labels ? { labels, lang } : { text, lang }) });
    const parts = data.parts || [];
    const index = await motionIndex();
    for (const part of parts) part.motion = part.motion || !!(part.label && index.signs && index.signs[part.label]);
    for (const part of parts) if (part.motion && !part.url) part.url = "motion";  // playable even without a clip
    const missing = parts.filter((p) => !p.url && !p.filler).map((p) => p.word);
    if (!parts.some((p) => p.url)) {
      message("showMessage", missing.length ? `No sign taught yet for: ${missing.join(", ")}. Teach it, or pick a word from the list.` : "Nothing to sign in that: those words are left out in ISL.", "warn");
      return;
    }
    if (missing.length) message("showMessage", `Skipped (no sign taught yet): ${missing.join(", ")}.`, "warn");
    showSuggestions(parts.filter((p) => p.label).map((p) => p.label));
    // Every motion is fetched before the first sign starts, so nothing waits between words.
    const motions = await Promise.all(parts.map((part) => (figure && part.motion ? motionFor(part.label) : Promise.resolve(null))));
    if (run !== playRun) return;
    const player = $("player");
    const rate = $("slowMotion").getAttribute("aria-pressed") === "true" ? 0.5 : 1;
    player.playbackRate = rate;
    const steps = parts.map((part, index) => ({ part, motion: motions[index], index })).filter((step) => step.part.url);
    let cursor = 0;
    while (cursor < steps.length && run === playRun) {
      let end = cursor;
      while (end < steps.length && steps[end].motion) end++;
      if (end > cursor) {  // a run of avatar signs: one continuous sequence, no rest pose in between
        const startAt = cursor;
        showAvatar(true);
        await figure.playSequence(steps.slice(startAt, end).map((step) => step.motion),
                                  { rate, onWord: (word) => captionWords(parts, steps[startAt + word].index) });
        cursor = end;
        continue;
      }
      const step = steps[cursor++];
      captionWords(parts, step.index);
      if (step.part.url !== "motion") {  // only a teammate's recording exists for this sign
        if (figure) figure.stop();
        showAvatar(false);
        player.src = step.part.url;
        await player.play().catch(() => {});
        await new Promise((resolve) => { player.onended = resolve; player.onerror = resolve; setTimeout(resolve, 8000); });
      }
    }
    if (run === playRun) { captionWords(parts, -1); if (figure) { showAvatar(true); figure.rest(); } }
  } catch (error) {
    message("showMessage", error.message);
  } finally {
    if (run === playRun) { playing = false; $("showPlay").disabled = false; }
  }
}

/** "As a sentence" chips in Show mode: from the signs about to play, or from the words being typed. */
let showSuggestTimer = null;
function showSuggestions(query) {
  renderSuggestions(query, "showSuggestBox", "showSuggestChips", (suggestion) => { say(suggestion.text, suggestion.en); showSentence(suggestion.labels); });
}
function showSuggestionsSoon() {
  clearTimeout(showSuggestTimer);
  showSuggestTimer = setTimeout(() => showSuggestions({ text: $("showText").value.trim() }), 600);
}

function leaveShowMode() {
  playRun++;
  $("player").pause();
  if (avatar) avatar.stop();
  $("avatarStage").hidden = true;
  $("captions").replaceChildren();
  $("player").hidden = true;
  $("video").hidden = false;
  $("placeholder").hidden = !!stream;
  if (stream && !live) $("guide").hidden = false;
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
    const title = document.createElement("strong"); title.textContent = wordIn(key) + (lang !== "en" && wordIn(key) !== readable(key) ? ` · ${readable(key)}` : "");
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
  // Words in the built-in dictionary already have a word type (and translations).
  const entry = name ? lexicon.words[keyOf(name)] : null;
  const teamSign = name ? vocab.find((s) => s.label === keyOf(name)) : null;
  if (entry) { $("posPick").value = entry.type === "colour" ? "adjective" : entry.type; $("posPick").disabled = true; }
  else { $("posPick").disabled = false; if (teamSign && teamSign.pos && !$("posPick").value) $("posPick").value = teamSign.pos; }
  $("posHint").textContent = entry ? `In the dictionary: ${entry.type}${lang !== "en" && entry[lang] ? ` · ${entry[lang]}` : ""}.`
    : "Used by the sentence suggestions. Words in the built-in dictionary are typed automatically.";
}

function setKind(next) {
  kind = next;
  $("kindIsl").setAttribute("aria-pressed", String(kind === "isl_variant"));
  $("kindCustom").setAttribute("aria-pressed", String(kind === "custom_gesture"));
}

async function loadTeamStats(attempt = 0) {
  try {
    const stats = await api("/api/stats");
    teamStats = stats;
    $("statTeam").textContent = stats.signs;
    $("statPeople").textContent = stats.people;
  } catch (_) {
    // The server loads every example on its first request after idling; try again shortly.
    if (attempt < 3) setTimeout(() => loadTeamStats(attempt + 1), 4000 * (attempt + 1));
    else { $("statTeam").textContent = "–"; $("statPeople").textContent = "–"; }
  }
}

async function loadMine() {
  const mine = await api("/api/me/examples");
  mySigns = mine.signs || {};
  renderSigns();
  loadTeamStats();
}

// Modes ---------------------------------------------------------------------------------------

const MODES = ["teach", "recognize", "show"];
function currentMode() { return MODES.find((m) => $("mode" + m[0].toUpperCase() + m.slice(1)).getAttribute("aria-selected") === "true") || "teach"; }
function setMode(mode) {
  if (currentMode() === "show" && mode !== "show") leaveShowMode();
  if (mode !== "recognize" && live) stopLive();
  for (const m of MODES) {
    $("mode" + m[0].toUpperCase() + m.slice(1)).setAttribute("aria-selected", String(mode === m));
    $(m + "Panel").hidden = mode !== m;
  }
  if (mode === "show") { loadVocab(); $("video").hidden = true; $("placeholder").hidden = true; $("guide").hidden = true; showAvatar(!!stageAvatar()); $("showText").focus(); }
  $("hint").textContent = mode === "show" ? "Type words or tap them below, then press Show. The sign is played the way it was taught."
    : "Stand back so your head, shoulders and both hands are inside the outline. Each recording lasts 2.5 seconds.";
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

  try { lang = localStorage.getItem("ps-lang") || "en"; } catch (_) { lang = "en"; }
  loadLexicon();
  if (window.SpeechRecognition || window.webkitSpeechRecognition) $("micButton").hidden = false;
  if ("speechSynthesis" in window) speechSynthesis.getVoices();  // warm the voice list
  config().then((c) => { minExamples = c.min_examples_per_sign || 3; renderStep(); }).catch(() => {});
  loadMine().catch((error) => message("teachMessage", error.message, "warn"));
  loadVocab();
  // Start downloading the tracking models now so the first recording is quick.
  setTimeout(() => loadDetectors().catch(() => {}), 500);
}

$("logout").onclick = () => { logout(); location.replace("/login"); };
$("langPick").onchange = () => setLang($("langPick").value);
$("micButton").onclick = listen;
$("startCamera").onclick = startCamera;
$("flipCamera").onclick = () => { facingMode = facingMode === "user" ? "environment" : "user"; startCamera(); };
$("modeTeach").onclick = () => setMode("teach");
$("modeRecognize").onclick = () => setMode("recognize");
$("modeShow").onclick = () => setMode("show");
$("liveToggle").onclick = () => (live ? stopLive() : startLive());
$("clearSentence").onclick = () => { $("sentence").replaceChildren(); $("sentenceEmpty").hidden = false; $("liveSuggestBox").hidden = true; };
$("speakToggle").onclick = () => { speakWords = !speakWords; $("speakToggle").setAttribute("aria-pressed", String(speakWords)); if (speakWords) say({ en: "ready", ta: "தயார்", hi: "तैयार", te: "సిద్ధం", ml: "തയ്യാർ" }[lang], "ready"); };
$("showToggle").onclick = () => { showSigns = !showSigns; $("showToggle").setAttribute("aria-pressed", String(showSigns)); };
$("showPlay").onclick = () => showSentence();
$("showText").addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); showSentence(); } });
$("showText").addEventListener("input", () => { renderVocab(); showSuggestionsSoon(); });
$("slowMotion").onclick = () => { const on = $("slowMotion").getAttribute("aria-pressed") !== "true"; $("slowMotion").setAttribute("aria-pressed", String(on)); $("player").playbackRate = on ? 0.5 : 1; };
$("showClear").onclick = () => { $("showText").value = ""; playRun++; $("player").pause(); if (avatar) avatar.rest(); $("captions").replaceChildren(); message("showMessage", ""); $("showPlay").disabled = false; $("showSuggestBox").hidden = true; };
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
