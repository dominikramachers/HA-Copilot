"use strict";
// Sprechen mit der KI (Etappe 1: per Knopf). Nutzt die Hilfen aus app.js ($, node, icon, api, tr, toast, state).
//
// Ablauf: Knopf -> Fenster mit Partikel-Ring -> Aufnahme (Pause am Satzende beendet sie) -> api/voice/transcribe ->
// Text. Erst fragt der schnelle Pfad (api/chats/<id>/voice: Home Assistant versteht den Satz selbst, ohne KI),
// sonst geht der Satz als gesprochene Nachricht an die KI (sendMessage mit voice). Die Antwort wird vorgelesen.
// Der Ton wird nicht gespeichert: nur im Arbeitsspeicher aufgenommen, als WAV zum Server gesendet und verworfen.

const VOICE = {
  RATE: 16000,
  MAX_SECONDS: 30,
  END_SILENCE: 0.8,     // so lange Stille nach dem Sprechen beendet die Aufnahme
  EARLY_SILENCE: 0.35,  // schon nach dieser Pause geht die Aufnahme zur Erkennung; spricht die Person weiter, wird sie verworfen
  EARLY_TRIES: 3,       // höchstens so oft je Satz (jeder Versuch ist eine Anfrage an die Erkennung)
  START_WAIT: 12,       // so lange wartet das Fenster auf den Satzanfang, danach „Tippe zum Sprechen“
  MIN_SPEECH: 0.25,
  CHUNK_CHARS: 600,
  MIN_SENTENCE: 25,     // kürzere Satzstücke werden mit dem nächsten zusammen gesprochen (zum Beispiel „z. B.“)
  PLAY_START_WAIT: 6000, // so lange darf der Start eines Tons dauern, danach gilt er als blockiert (ms)
  DEVICE_START_WAIT: 3000, // dasselbe für die Stimme des Geräts
  open: false,
  state: "idle",        // idle | listening | thinking | speaking | muted | error
  muted: false,
  chatId: null,         // Chat, in den geschrieben wird
  standalone: false,    // Sprachgespräch außerhalb eines Chats (nicht in der Chatliste)
  used: false,
  token: 0,             // erhöht sich bei Schließen/Neustart: alte Schleifen hören dann auf
  stream: null, ctx: null, source: null, proc: null, level: 0, target: 0,
  audio: null, player: null, urls: [], rec: null, meter: true, spoke: true,
  returnFocus: null,
  browserOnly: false,   // die Erkennung im Add-on hat versagt: für den Rest dieses Gesprächs die des Browsers nehmen
};

const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

// ------------------------------------------------------------- Knopf und Fenster

function voiceAllowed() { return !!state.me?.voice; }

function initVoiceButton() {
  const old = $("voice-btn");
  if (!voiceAllowed()) { old?.remove(); return; }
  if (old) return;
  const button = node("button", "send voice-btn has-tip", "");
  button.id = "voice-btn";
  button.type = "button";
  button.setAttribute("aria-label", tr("Mit der KI sprechen"));
  button.dataset.tip = tr("Mit der KI sprechen");
  button.append(icon("mic"));
  button.addEventListener("click", () => openVoice());
  $("send").before(button);
}

function voiceOverlay() {
  let box = $("voice");
  if (box) return box;
  box = node("div", "voice");
  box.id = "voice";
  box.hidden = true;
  box.setAttribute("role", "dialog");
  box.setAttribute("aria-modal", "true");
  box.setAttribute("aria-label", tr("Sprachgespräch"));
  const canvas = node("canvas", "voice-ring");
  canvas.id = "voice-ring";
  canvas.setAttribute("aria-hidden", "true");
  const status = node("p", "voice-status", "");
  status.id = "voice-status";
  status.setAttribute("aria-live", "polite");
  const said = node("p", "voice-said", "");
  said.id = "voice-said";
  const answer = node("p", "voice-answer", "");
  answer.id = "voice-answer";
  const bar = node("div", "voice-bar");
  const mute = node("button", "voice-btn-round", "");
  mute.id = "voice-mute";
  mute.type = "button";
  mute.setAttribute("aria-pressed", "false");
  mute.append(icon("mic"));
  mute.setAttribute("aria-label", tr("Mikrofon stummschalten"));
  mute.addEventListener("click", () => setMuted(!VOICE.muted));
  const talk = node("button", "voice-btn-round voice-talk", "");
  talk.id = "voice-talk";
  talk.type = "button";
  talk.append(icon("wave"));
  talk.setAttribute("aria-label", tr("Sprechen"));
  talk.addEventListener("click", () => talkNow());
  const close = node("button", "voice-btn-round voice-close", "");
  close.id = "voice-close";
  close.type = "button";
  close.append(icon("close"));
  close.setAttribute("aria-label", tr("Sprachgespräch beenden"));
  close.addEventListener("click", () => closeVoice());
  bar.append(mute, talk, close);
  const keep = node("button", "voice-keep", tr("Als Chat behalten"));
  keep.id = "voice-keep";
  keep.type = "button";
  keep.hidden = true;
  keep.addEventListener("click", () => keepVoiceChat());
  const hint = node("p", "voice-hint", "");
  hint.id = "voice-hint";
  box.append(canvas, status, said, answer, bar, keep, hint);
  document.addEventListener("keydown", (e) => {
    if (!VOICE.open) return;
    if (e.key === "Escape") { e.preventDefault(); closeVoice(); }
    if (e.key === "Tab") { // Fokus bleibt im Fenster
      const items = [...box.querySelectorAll("button:not([hidden])")];
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (!box.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
      else if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  });
  document.body.append(box);
  return box;
}

const STATUS_TEXT = () => ({
  idle: tr("Tippe zum Sprechen"),
  listening: tr("Ich höre zu …"),
  thinking: tr("Ich denke nach …"),
  speaking: tr("Ich antworte …"),
  muted: tr("Mikrofon aus"),
  error: tr("Das hat nicht geklappt"),
});

function setVoiceState(next, detail = "") {
  VOICE.state = next;
  const box = $("voice");
  if (!box) return;
  box.dataset.state = next;
  $("voice-status").textContent = detail || STATUS_TEXT()[next];
  $("voice-talk").disabled = next === "thinking" || next === "muted";
  kickRing();
}

async function openVoice() {
  if (VOICE.open || !voiceAllowed()) return;
  if (!navigator.mediaDevices?.getUserMedia || !window.isSecureContext) {
    toast(tr("Das Mikrofon geht nur über eine sichere Verbindung (https)."));
    return;
  }
  if (state.streaming) { toast(tr("Warte kurz, bis die Antwort fertig ist.")); return; }
  const box = voiceOverlay();
  VOICE.returnFocus = document.activeElement;
  VOICE.open = true;
  VOICE.used = false;
  VOICE.muted = false;
  VOICE.browserOnly = false;
  VOICE.chatId = state.activeId || null;
  VOICE.standalone = !state.activeId;
  unlockAudio(); // direkt beim Antippen: Handys erlauben Ton sonst nicht, wenn er erst später startet
  const token = ++VOICE.token;
  $("voice-said").textContent = "";
  $("voice-answer").textContent = "";
  $("voice-keep").hidden = true;
  $("voice-mute").setAttribute("aria-pressed", "false");
  $("voice-hint").textContent = state.me.voice_wake
    ? tr("Sage zum Beispiel: „{0}, mach das Licht im Wohnzimmer aus“", state.me.voice_wake)
    : "";
  box.hidden = false;
  document.body.classList.add("voice-open");
  setVoiceState("idle");
  $("voice-close").focus();
  startRing();
  prepareVoiceSession(); // die KI schon starten, während die Person spricht
  beginTalking(token);
}

// Live-Gespräch (live.js), wenn eingeschaltet; sonst und wenn es nicht zustande kommt: eine Aufnahme je Satz.
async function beginTalking(token) {
  voiceInfo = null; // jedes Mal frisch fragen, damit eine neue Einstellung gleich greift
  const info = await voiceSettings();
  if (!VOICE.open || token !== VOICE.token) return;
  if (info.live && window.RTCPeerConnection && await startLive(token)) return;
  if (VOICE.open && token === VOICE.token) voiceLoop(token);
}

// Fehler sind hier egal: ohne Vorbereitung startet die Sitzung mit der ersten Nachricht.
function prepareVoiceSession() {
  api("api/voice/prepare", { method: "POST", body: JSON.stringify({ chat_id: VOICE.chatId, ...(state.me?.web && !state.web ? { web: false } : {}) }) })
    .catch(() => {});
}

// Welche Spracherkennung gilt: "server" (OpenAI oder Home Assistant), "browser" (kostenloser Rückfall) oder "" (keine).
async function recognitionMode() {
  voiceInfo = null; // jedes Mal frisch fragen, damit eine neue Einstellung gleich greift
  const info = await voiceSettings();
  const browser = !!(info.browser && (window.SpeechRecognition || window.webkitSpeechRecognition));
  if (info.stt && !(VOICE.browserOnly && browser)) return "server";
  return browser ? "browser" : "";
}

async function recognitionFallsBackToBrowser() {
  const info = await voiceSettings();
  return !!(info.browser && (window.SpeechRecognition || window.webkitSpeechRecognition));
}

async function missingText() {
  const info = await voiceSettings();
  return info.browser
    ? tr("Dieser Browser hat keine eingebaute Spracherkennung. Trage in der Add-on-Konfiguration unter „Sprechen mit der KI“ einen OpenAI-Schlüssel ein oder richte in Home Assistant unter Sprachassistenten eine Spracherkennung ein.")
    : tr("Es ist keine Spracherkennung eingerichtet. Trage in der Add-on-Konfiguration unter „Sprechen mit der KI“ einen OpenAI-Schlüssel ein oder richte in Home Assistant unter Sprachassistenten eine Spracherkennung ein.");
}

function closeVoice() {
  if (!VOICE.open) return;
  VOICE.token++;
  stopLive();
  stopCapture();
  stopSpeaking();
  VOICE.open = false;
  stopRing();
  const box = $("voice");
  if (box) box.hidden = true;
  document.body.classList.remove("voice-open");
  const wasStandalone = VOICE.standalone && VOICE.chatId;
  if (wasStandalone && state.activeId === VOICE.chatId) {
    // Das Gespräch steht nicht in der Chatliste: Ansicht zurück auf „Neuer Chat“.
    try { startNew(); } catch { /* optional */ }
  }
  VOICE.chatId = null;
  VOICE.standalone = false;
  if (VOICE.returnFocus?.isConnected) VOICE.returnFocus.focus();
}

async function keepVoiceChat() {
  const id = VOICE.chatId;
  if (!id) return;
  try {
    await api(`api/chats/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify({ keep: true }) });
    VOICE.standalone = false; // bleibt offen und steht jetzt in der Chatliste
    $("voice-keep").hidden = true;
    await loadAll();
    toast(tr("Das Gespräch steht jetzt in deinen Chats."));
  } catch {
    toast(tr("Das Gespräch konnte nicht übernommen werden."));
  }
}

function setMuted(on) {
  VOICE.muted = on;
  const mute = $("voice-mute");
  mute.setAttribute("aria-pressed", on ? "true" : "false");
  mute.setAttribute("aria-label", on ? tr("Mikrofon einschalten") : tr("Mikrofon stummschalten"));
  mute.classList.toggle("off", on);
  if (liveActive()) { muteLive(on); return; }
  if (LIVE.connecting) return; // wird beim Verbinden übernommen
  if (on) {
    VOICE.token++;           // laufende Aufnahme verwerfen
    stopCapture();
    if (VOICE.state === "listening") setVoiceState("muted");
    else if (VOICE.state === "idle") setVoiceState("muted");
  } else if (VOICE.state === "muted") {
    setVoiceState("idle");
    beginTalking(++VOICE.token);
  }
}

// Knopf „Sprechen“: unterbricht das Vorlesen oder startet eine neue Aufnahme
function talkNow() {
  if (!VOICE.open || VOICE.state === "thinking") return;
  if (VOICE.muted) setMuted(false);
  if (liveActive()) return; // im Live-Gespräch einfach sprechen
  unlockAudio();
  stopSpeaking();
  stopCapture();
  beginTalking(++VOICE.token);
}

// ------------------------------------------------------------- Aufnahme

async function startCapture() {
  VOICE.stream = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  const Ctx = window.AudioContext || window.webkitAudioContext;
  VOICE.ctx = new Ctx();
  if (VOICE.ctx.state === "suspended") await VOICE.ctx.resume();
  VOICE.source = VOICE.ctx.createMediaStreamSource(VOICE.stream);
  VOICE.proc = VOICE.ctx.createScriptProcessor(4096, 1, 1);
  const mute = VOICE.ctx.createGain();
  mute.gain.value = 0; // nichts auf die Lautsprecher zurückgeben
  VOICE.source.connect(VOICE.proc);
  VOICE.proc.connect(mute);
  mute.connect(VOICE.ctx.destination);
}

function stopCapture() {
  try { VOICE.rec?.abort(); } catch { /* schon beendet */ }
  VOICE.rec = null;
  try { VOICE.proc?.disconnect(); } catch { /* schon getrennt */ }
  try { VOICE.source?.disconnect(); } catch { /* schon getrennt */ }
  VOICE.stream?.getTracks().forEach((t) => t.stop());
  try { VOICE.ctx?.close(); } catch { /* schon zu */ }
  VOICE.proc = VOICE.source = VOICE.stream = VOICE.ctx = null;
  VOICE.level = 0;
}

// Ein Satz: wartet auf den Anfang, nimmt auf, bis eine Pause kommt. Gibt 16-kHz-Samples zurück (null = nichts gesagt / abgebrochen).
function recordSentence(token, ahead) {
  return new Promise((resolve) => {
    const inRate = VOICE.ctx.sampleRate;
    const chunks = [];
    let heard = false, speech = 0, quiet = 0, waited = 0, floor = 0.01, total = 0;
    let preroll = [], sent = false, tries = 0;
    VOICE.proc.onaudioprocess = (event) => {
      if (token !== VOICE.token) { VOICE.proc.onaudioprocess = null; resolve(null); return; }
      const data = new Float32Array(event.inputBuffer.getChannelData(0));
      let sum = 0;
      for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
      const rms = Math.sqrt(sum / data.length);
      const seconds = data.length / inRate;
      VOICE.target = Math.min(1, rms * 9);
      const loud = rms > Math.max(0.02, floor * 3.2);
      if (!heard) {
        if (!loud) floor = floor * 0.95 + rms * 0.05; // Grundrauschen mitführen
        preroll.push(data);
        if (preroll.length > 4) preroll.shift(); // etwas Vorlauf, damit der Satzanfang nicht fehlt
        if (loud) { heard = true; chunks.push(...preroll); preroll = []; speech = seconds; quiet = 0; total = seconds; }
        else {
          waited += seconds;
          if (waited > VOICE.START_WAIT) { VOICE.proc.onaudioprocess = null; resolve(null); }
        }
        return;
      }
      chunks.push(data);
      total += seconds;
      if (loud) { speech += seconds; quiet = 0; } else quiet += seconds;
      if (loud && sent) { sent = false; ahead.cancel(); } // es geht weiter: die frühe Erkennung verwerfen
      if (ahead && !sent && tries < VOICE.EARLY_TRIES && quiet >= VOICE.EARLY_SILENCE && speech >= VOICE.MIN_SPEECH) {
        sent = true;
        tries += 1;
        ahead.start(downsample(chunks, inRate));
      }
      if (quiet >= VOICE.END_SILENCE || total >= VOICE.MAX_SECONDS) {
        VOICE.proc.onaudioprocess = null;
        resolve(speech >= VOICE.MIN_SPEECH ? downsample(chunks, inRate) : null);
      }
    };
  });
}

function downsample(chunks, inRate) {
  let length = 0;
  for (const c of chunks) length += c.length;
  const all = new Float32Array(length);
  let at = 0;
  for (const c of chunks) { all.set(c, at); at += c.length; }
  if (inRate === VOICE.RATE) return all;
  const ratio = inRate / VOICE.RATE;
  const out = new Float32Array(Math.floor(all.length / ratio));
  for (let i = 0; i < out.length; i++) { // Mittelwert über das Fenster dämpft Störtöne beim Verkleinern
    const from = Math.floor(i * ratio), to = Math.min(all.length, Math.floor((i + 1) * ratio));
    let sum = 0;
    for (let j = from; j < to; j++) sum += all[j];
    out[i] = sum / Math.max(1, to - from);
  }
  return out;
}

function toWav(samples) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const text = (offset, s) => { for (let i = 0; i < s.length; i++) view.setUint8(offset + i, s.charCodeAt(i)); };
  text(0, "RIFF"); view.setUint32(4, 36 + samples.length * 2, true); text(8, "WAVE"); text(12, "fmt ");
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, VOICE.RATE, true); view.setUint32(28, VOICE.RATE * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true); text(36, "data"); view.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Blob([buffer], { type: "audio/wav" });
}

// ------------------------------------------------------------- Gespräch

function voiceFail(message) {
  setVoiceState("error", message);
  VOICE.level = 0;
}

async function voiceLoop(token) {
  // Eine Runde je Knopfdruck: zuhören, verstehen, antworten. Danach wartet das Fenster auf „Sprechen“.
  const alive = () => VOICE.open && token === VOICE.token;
  if (VOICE.muted) { setVoiceState("muted"); return; }
  let speaker = null;
  try {
    const mode = await recognitionMode();
    if (!mode) { voiceFail(await missingText()); return; }
    if (!alive()) return;
    setVoiceState("listening");
    const heard = mode === "browser" ? await listenBrowser(alive) : await listenServer(token, alive);
    if (!alive() || heard === null) return;
    if (!heard) { setVoiceState("idle"); return; }
    setVoiceState("thinking");
    const sentence = (heard.command || "").trim();
    if (!heard.text?.trim()) { setVoiceState("idle", tr("Ich habe nichts verstanden. Tippe zum Sprechen.")); return; }
    $("voice-said").textContent = heard.text;
    $("voice-answer").textContent = "";
    if (!sentence) { setVoiceState("idle", tr("Ja? Tippe zum Sprechen.")); return; }
    const turn = { path: "ai", heardAt: Date.now(), stt: heard.ms ?? null, firstText: 0, answerAt: 0, firstSound: 0, sentences: 0 };
    speaker = createSpeaker(alive, turn);
    const onText = (text) => { // die Antwort kommt Stück für Stück: Anzeige und Vorlesen fangen schon beim ersten ganzen Satz an
      turn.firstText ||= Date.now();
      $("voice-answer").textContent = text;
      speaker.feed(text);
    };
    const answer = await handleSentence(sentence, alive, onText, turn);
    if (!alive() || answer === null) { speaker.abort(); return; }
    turn.answerAt = Date.now();
    $("voice-answer").textContent = answer;
    VOICE.used = true;
    if (VOICE.standalone) $("voice-keep").hidden = false;
    const spokeAloud = await speaker.finish(answer);
    reportTiming(turn);
    if (!alive()) return;
    if (!spokeAloud) setVoiceState("idle", tr("Ich konnte die Antwort nicht vorlesen. Den Text siehst du oben."));
    else setVoiceState("idle");
  } catch (err) {
    stopCapture();
    speaker?.abort();
    if (!alive()) return;
    if (err?.recognition && !VOICE.browserOnly && await recognitionFallsBackToBrowser()) {
      VOICE.browserOnly = true; // nur einmal, danach gilt wieder die Meldung
      toast(tr("Die Spracherkennung im Add-on antwortet nicht. Ich nutze jetzt die des Browsers."));
      voiceLoop(token);
      return;
    }
    if (err?.name === "NotAllowedError" || err?.name === "SecurityError") voiceFail(tr("Das Mikrofon ist blockiert. Erlaube es in den Einstellungen des Browsers oder der App."));
    else if (err?.name === "NotFoundError") voiceFail(tr("Es wurde kein Mikrofon gefunden."));
    else voiceFail(err?.message || tr("Das hat nicht geklappt"));
  }
}

function uploadRecording(samples, signal) {
  return fetch("api/voice/transcribe", {
    method: "POST", credentials: "same-origin", signal,
    headers: { "X-Requested-With": "ki-chat", "Content-Type": "audio/wav" },
    body: toWav(samples),
  });
}

// Spracherkennung über das Add-on (OpenAI oder Home Assistant): Aufnahme als WAV hochladen.
// Gibt {text, command} zurück, "" wenn nichts gesagt wurde, null wenn abgebrochen wurde.
async function listenServer(token, alive) {
  await startCapture();
  if (!alive()) { stopCapture(); return null; }
  VOICE.meter = true;
  // Nur bei der schnellen Erkennung von OpenAI: ein lokales Whisper würde durch verworfene Versuche langsamer.
  let early = null;
  const drop = () => { early?.stop.abort(); early = null; };
  const ahead = (await voiceSettings()).stt === "openai" ? {
    start: (part) => { const stop = new AbortController(); early = { stop, response: uploadRecording(part, stop.signal).catch(() => null) }; },
    cancel: drop,
  } : null;
  const samples = await recordSentence(token, ahead);
  stopCapture();
  if (!alive() || !samples) { drop(); return alive() ? "" : null; }
  setVoiceState("thinking");
  const uploaded = Date.now();
  let response = early ? await early.response : null;
  if (!response?.ok) response = await uploadRecording(samples);
  if (response.status === 401) { window.location.assign("login"); return null; }
  if (!response.ok) {
    const failure = await voiceError(response);
    failure.recognition = true; // die Erkennung selbst ist ausgefallen: die Oberfläche darf auf den Browser ausweichen
    throw failure;
  }
  const result = await response.json();
  result.ms = Date.now() - uploaded; // Hochladen und Erkennen zusammen
  return result;
}

// Kostenlose Spracherkennung des Browsers (Rückfall ohne Schlüssel): der Ton geht an Google bzw. Apple, nicht an das Add-on.
function listenBrowser(alive) {
  return new Promise((resolve, reject) => {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    const rec = new Recognition();
    rec.lang = voiceInfo?.language === "en" ? "en-US" : "de-DE";
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;
    VOICE.rec = rec;
    VOICE.meter = false;
    let finalText = "", interim = "", done = false;
    const finish = (value, error) => {
      if (done) return;
      done = true;
      clearInterval(watch);
      if (VOICE.rec === rec) VOICE.rec = null;
      if (error) { reject(error); return; }
      resolve(value);
    };
    rec.onresult = (event) => {
      interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const part = event.results[i];
        if (part.isFinal) finalText += part[0].transcript; else interim += part[0].transcript;
      }
      $("voice-said").textContent = (finalText + interim).trim(); // Zwischenstand sofort zeigen
      VOICE.target = 0.6;
    };
    rec.onerror = (event) => {
      if (event.error === "no-speech" || event.error === "aborted") finish("");
      else if (event.error === "not-allowed" || event.error === "service-not-allowed") finish(null, Object.assign(new Error("denied"), { name: "NotAllowedError" }));
      else if (event.error === "audio-capture") finish(null, Object.assign(new Error("none"), { name: "NotFoundError" }));
      else if (event.error === "network") finish(null, new Error(tr("Die Spracherkennung des Browsers ist nicht erreichbar. Prüfe die Internetverbindung.")));
      else finish(null, new Error(tr("Das hat nicht geklappt")));
    };
    rec.onend = () => {
      const text = (finalText || interim).trim();
      finish(text ? { text, command: stripWake(text, state.me?.voice_wake || "") } : "");
    };
    const watch = setInterval(() => { if (!alive()) { try { rec.abort(); } catch { /* schon beendet */ } finish(null); } }, 200);
    try { rec.start(); } catch (err) { finish(null, err); }
  });
}

function stripWake(text, name) {
  // Gleiche Regel wie auf dem Server: „(Hey|Hallo|Hi|OK) <Name>“ am Satzanfang entfernen.
  text = text.replace(/\s+/g, " ").trim();
  name = (name || "").trim();
  if (!name) return text;
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const rest = text.replace(new RegExp("^(?:(?:hey|hallo|hi|ok|okay)[\\s,]+)?" + escaped + "(?![\\w-])[\\s,.:;!?-]*", "i"), "");
  return rest !== text ? rest.trim() : text;
}

async function voiceError(response) {
  let detail = "";
  try { detail = (await response.json()).detail; } catch { /* keine Meldung */ }
  return new Error(typeof detail === "string" && detail ? detail : tr("Die Sprachverbindung hat nicht geklappt."));
}

// Gibt die Antwort zum Vorlesen zurück, "" wenn nichts zu sagen ist, null wenn abgebrochen wurde.
async function handleSentence(sentence, alive, onText, turn) {
  // Neues Sprachgespräch: der Chat entsteht erst jetzt, ohne Eintrag in der Chatliste.
  if (!VOICE.chatId) {
    const chat = await api("api/chats", { method: "POST", body: JSON.stringify({ voice: true }) });
    VOICE.chatId = chat.id;
    state.activeId = chat.id;
    $("thread").replaceChildren();
  }
  const id = VOICE.chatId;
  const quick = await api(`api/chats/${encodeURIComponent(id)}/voice`, { method: "POST", body: JSON.stringify({ text: sentence }) })
    .catch((err) => { if (err.status === 403 || err.status === 409) throw err; return { handled: false }; });
  if (!alive()) return null;
  if (quick.handled) {
    turn.path = "quick";
    turn.firstText = Date.now();
    if (!VOICE.standalone) await selectChat(id); // im sichtbaren Chat erscheinen Frage und Antwort
    return quick.speech || "";
  }
  if (state.activeId !== id) return null;
  const out = await sendMessage(null, { text: sentence, voice: true, onText });
  if (!alive()) return null;
  if (!out || out.failure) throw new Error(out?.failure?.message || tr("Die Antwort ist nicht angekommen."));
  return out.answer || "";
}

// ------------------------------------------------------------- Vorlesen

// Einheiten und Zeichen, die eine Stimme sonst falsch oder gar nicht liest („21,5 °C“, „40 %“, „km/h“).
function spokenUnits(text) {
  return text
    .replace(/(\d)\s?°\s?C\b/g, "$1 Grad Celsius")
    .replace(/(\d)\s?°\s?F\b/g, "$1 Grad Fahrenheit")
    .replace(/(\d)\s?°/g, "$1 Grad")
    .replace(/(\d)\s?%/g, "$1 Prozent")
    .replace(/\bkm\/h\b/g, "Kilometer pro Stunde")
    .replace(/\bm\/s\b/g, "Meter pro Sekunde")
    .replace(/\bkWh\b/g, "Kilowattstunden")
    .replace(/\bkW\b/g, "Kilowatt")
    .replace(/(\d)\s?W\b/g, "$1 Watt")
    .replace(/(\d)\s?V\b/g, "$1 Volt")
    .replace(/(\d)\s?m²/g, "$1 Quadratmeter")
    .replace(/(\d)\s?m³/g, "$1 Kubikmeter")
    .replace(/(\d)\s?hPa\b/g, "$1 Hektopascal")
    .replace(/(\d)\s?lx\b/g, "$1 Lux")
    .replace(/(\d)\s?€/g, "$1 Euro");
}

function speechIsEnglish() {
  return String((typeof voiceInfo !== "undefined" && voiceInfo?.language) || document.documentElement.lang || "de").toLowerCase().startsWith("en");
}

function plainSpeech(text) {
  const plain = text
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/`([^`]*)`/g, "$1")
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/https?:\/\/\S+/g, "")
    .replace(/[*_#>~|]+/g, " ")
    .replace(/["„“”]/g, "");
  return (speechIsEnglish() ? plain : spokenUnits(plain)).replace(/\s+/g, " ").trim();
}

function speechChunks(text) {
  const parts = text.match(/[^.!?…]+[.!?…]*\s*/g) || [text];
  const chunks = [];
  let current = "";
  for (const part of parts) {
    if (current && current.length + part.length > VOICE.CHUNK_CHARS) { chunks.push(current.trim()); current = ""; }
    current += part;
  }
  if (current.trim()) chunks.push(current.trim());
  return chunks;
}

let voiceInfo = null;
async function voiceSettings() {
  if (voiceInfo) return voiceInfo;
  try { voiceInfo = await api("api/voice"); } catch { voiceInfo = { speech: "device", language: "" }; }
  return voiceInfo;
}

// Ein stilles, winziges WAV: schaltet den Abspieler frei, solange der Finger noch auf dem Knopf war.
let silenceUrl = null;
// Aus der Seite erzeugt (blob:), denn die Sicherheitsregeln der App erlauben Ton nur von hier und als blob:, nicht als data:.
function silence() {
  if (!silenceUrl) {
    const bytes = Uint8Array.from(atob("UklGRkQDAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YSADAACAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgA=="), (c) => c.charCodeAt(0));
    silenceUrl = URL.createObjectURL(new Blob([bytes], { type: "audio/wav" }));
  }
  return silenceUrl;
}

function unlockAudio() {
  try {
    if (!VOICE.player) { VOICE.player = new Audio(); VOICE.player.preload = "auto"; VOICE.player.setAttribute("playsinline", ""); }
    VOICE.player.src = silence();
    VOICE.player.play()?.catch(() => { /* wird beim Vorlesen noch einmal versucht */ });
  } catch { /* ohne Abspieler bleibt die Stimme des Geräts */ }
  try { // auch die Stimme des Geräts braucht eine Berührung
    const synth = window.speechSynthesis;
    if (synth) { const blank = new SpeechSynthesisUtterance(" "); blank.volume = 0; synth.speak(blank); }
  } catch { /* optional */ }
}

const ABBREVIATION = /(?:^|[\s(])(?:\p{L}|\d{1,2}|ca|bzw|usw|etc|vgl|ggf|ggfs|inkl|evtl|Nr|Dr|Std|max|min|sog)\.$/iu;

// Schneidet aus dem bisherigen Antworttext die fertigen Sätze heraus und gibt jeden an push weiter.
function sentenceCutter(push) {
  let seen = 0;
  // Schneidet aus dem bisherigen Text die fertigen Sätze heraus (Satzende plus Leerraum, oder Zeilenumbruch).
  return (raw, final) => {
    let text = raw;
    if (!final && (text.match(/```/g) || []).length % 2) text = text.slice(0, text.lastIndexOf("```")); // offener Codeblock wird nicht gesprochen
    const fences = [];
    for (let at = text.indexOf("```"); at >= 0; at = text.indexOf("```", at + 3)) fences.push(at);
    const inCode = (i) => { for (let k = 0; k + 1 < fences.length; k += 2) if (i > fences[k] && i < fences[k + 1] + 3) return true; return false; };
    let start = seen;
    const boundary = /[.!?…]+["”')\]]*\s+|\n+/g;
    boundary.lastIndex = start;
    for (let m = boundary.exec(text); m; m = boundary.exec(text)) {
      if (inCode(m.index)) continue; // im Codeblock wird nicht geschnitten, er wird ganz übersprungen
      const end = m.index + m[0].length;
      const before = text.slice(start, m.index + 1);
      if (m[0][0] === "." && ABBREVIATION.test(before)) continue; // „z. B.“, „ca.“, „am 7. Januar“ sind kein Satzende
      const sentence = plainSpeech(text.slice(start, end));
      if (sentence.length >= VOICE.MIN_SENTENCE) { push(sentence); start = end; }
    }
    if (final) {
      const rest = plainSpeech(raw.slice(start));
      if (rest) push(rest);
      start = raw.length;
    }
    seen = Math.max(seen, start);
  };
}

// Liest die Antwort satzweise vor: Sobald ein ganzer Satz da ist, wird er gesprochen, während der Rest noch geschrieben wird.
// feed(text) bekommt den bisherigen Antworttext, finish(text) den ganzen; finish gibt true zurück, wenn etwas zu hören war
// (oder nichts zu sagen war), sonst false (blockiert, Fehler, Zeitüberschreitung).
function createSpeaker(alive, turn) {
  let ended = false, aborted = false, heardAny = false, wake = null, queued = 0;
  const pending = [];
  const poke = () => { const w = wake; wake = null; if (w) w(); };
  const push = (text) => { for (const part of speechChunks(text)) { pending.push(part); turn.sentences++; } };

  const take = sentenceCutter(push);

  const worker = (async () => {
    const info = await voiceSettings();
    let useService = await speakWithService(info);
    let started = false;
    const ready = []; // bis zu zwei Stücke sind schon bestellt, während das erste läuft
    const refill = () => {
      while (pending.length && ready.length < 2) {
        const text = pending.shift();
        queued++;
        const url = useService ? fetchSpeech(text) : null;
        if (url) url.catch(() => { /* Fehler wird beim Abspielen behandelt */ });
        ready.push({ text, url });
      }
    };
    const begin = () => {
      if (started) return;
      started = true;
      turn.firstSound = Date.now();
      if (!turn.preview) setVoiceState("speaking");
    };
    for (;;) {
      if (!alive() || aborted) break;
      refill();
      if (!ready.length) {
        if (ended) break;
        await Promise.race([new Promise((resolve) => { wake = resolve; }), new Promise((resolve) => setTimeout(resolve, 300))]);
        continue;
      }
      const item = ready.shift();
      let ok = false;
      if (useService) {
        try {
          const url = await item.url;
          if (!alive() || aborted) break;
          begin();
          await playChunk(url, alive);
          URL.revokeObjectURL(url);
          VOICE.urls = VOICE.urls.filter((u) => u !== url);
          ok = true;
        } catch { useService = false; } // Stimme des Geräts als Rückfall, für diesen und alle weiteren Sätze
      }
      if (!ok && alive() && !aborted) { begin(); ok = await speakDevice(item.text, alive, info.language, info.gender); }
      if (ok) heardAny = true;
      else if (!heardAny) break; // gar nichts zu hören: nicht jeden Satz einzeln abwarten
    }
    return heardAny || queued === 0;
  })();

  return {
    feed(raw) { if (!ended && !aborted) { take(raw, false); poke(); } },
    finish(raw) { take(raw || "", true); ended = true; poke(); return worker; },
    abort() { aborted = true; poke(); },
  };
}

// Schickt die Zeiten der Runde an das Add-on, das sie als eine Zeile ins Protokoll schreibt (nur Zahlen, keine Inhalte).
function reportTiming(turn) {
  const first = turn.firstText || turn.answerAt;
  const body = {
    path: turn.path,
    stt_ms: turn.stt,
    answer_ms: first ? Math.max(0, first - turn.heardAt) : null,
    first_sound_ms: turn.firstSound && first ? Math.max(0, turn.firstSound - first) : null,
    total_ms: turn.answerAt ? Math.max(0, turn.answerAt - turn.heardAt) : null,
    sentences: turn.sentences,
  };
  try { console.info("Sprachrunde", body); } catch { /* optional */ }
  api("api/voice/timing", { method: "POST", body: JSON.stringify(body) }).catch(() => { /* nur Messung */ });
}

// Stimmen der Geräte nach Klang (die Browser nennen nur Namen). Apples „Eloquence“-Stimmen klingen wie ein Roboter.
const DEVICE_VOICES = {
  female: /\b(anna|helena|petra|katja|hedda|vicki|marlene|steffi|amala|seraphina|female|google deutsch|google us english|samantha|karen|zira|jenny|susan|victoria|moira|tessa|serena)\b/i,
  male: /\b(markus|yannick|viktor|martin|stefan|conrad|killian|florian|male|daniel|alex|david|mark|george|guy|ryan|fred|aaron|arthur)\b/i,
};
const ROBOT_VOICES = /\b(eddy|reed|rocko|grandma|grandpa|flo|sandy|shelley)\b/i;

function deviceLang(language) {
  return language === "en" ? "en-US" : language === "de" ? "de-DE" : (document.documentElement.lang || "de");
}

// Die Stimme des Geräts für Sprache und Art: { voice, matched }. matched = sie klingt erkennbar wie gewünscht.
function pickDeviceVoice(language, gender) {
  const short = deviceLang(language).slice(0, 2).toLowerCase();
  const all = (window.speechSynthesis?.getVoices() || []).filter((v) => v.lang?.toLowerCase().startsWith(short));
  const natural = all.filter((v) => !ROBOT_VOICES.test(v.name || ""));
  const list = [...natural.filter((v) => v.localService), ...natural.filter((v) => !v.localService)];
  const named = list.find((v) => DEVICE_VOICES[gender || "female"].test(v.name || ""));
  return { voice: named || list[0] || all[0] || null, matched: !!named };
}

// Manche Browser laden die Stimmen erst nach einem Augenblick.
function deviceVoicesReady() {
  const synth = window.speechSynthesis;
  if (!synth || synth.getVoices().length) return Promise.resolve();
  return new Promise((resolve) => {
    const done = () => { clearTimeout(timer); resolve(); };
    const timer = setTimeout(done, 500);
    synth.addEventListener?.("voiceschanged", done, { once: true });
  });
}

// Spricht das Add-on (Home Assistant) oder das Gerät? Kann nur eine Seite die gewählte Art (weiblich/männlich), gewinnt sie.
async function speakWithService(info) {
  const gender = info.gender || "female";
  const server = (info.genders || []).includes(gender);
  if (info.speech !== "device" && server) return true;
  await deviceVoicesReady();
  const device = pickDeviceVoice(info.language, gender).matched;
  if (info.speech !== "device") return !device;
  // weiblich ist der Standard: ohne erkennbaren Namen bleibt es wie eingestellt bei der Stimme des Geräts
  return gender === "male" && !device && server;
}

// Kurze Probe nach dem Wechsel in den Einstellungen; liefert false, wenn es die gewählte Stimme hier nicht gibt.
let previewToken = 0;
async function voicePreview() {
  stopSpeaking();
  voiceInfo = null;
  const mine = ++previewToken;
  const info = await voiceSettings();
  const gender = info.gender || "female";
  const service = await speakWithService(info);
  const fits = gender === "female" || (service ? (info.genders || []).includes(gender) : pickDeviceVoice(info.language, gender).matched);
  await createSpeaker(() => mine === previewToken, { sentences: 0, preview: true }).finish(tr("Hallo, so klinge ich, wenn ich mit dir spreche."));
  return fits;
}

function speakDevice(text, alive, language, gender) {
  return new Promise((resolve) => {
    const synth = window.speechSynthesis;
    if (!synth || !alive()) { resolve(false); return; }
    synth.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = deviceLang(language);
    const { voice } = pickDeviceVoice(language, gender);
    if (voice) utterance.voice = voice;
    let done = false, started = false;
    const begun = Date.now();
    const finish = (heard) => { if (done) return; done = true; clearInterval(watch); VOICE.level = 0; resolve(heard); };
    utterance.onstart = () => { started = true; };
    utterance.onend = () => finish(true);
    utterance.onerror = () => finish(started);
    const longest = 8000 + text.length * 120; // länger als jede Stimme für diesen Text braucht
    const watch = setInterval(() => {
      if (!alive()) { synth.cancel(); finish(started); return; }
      // Manche Handys starten die Stimme nie und melden weder Anfang noch Ende: dann nicht ewig warten.
      if ((!started && Date.now() - begun > VOICE.DEVICE_START_WAIT) || Date.now() - begun > longest) { synth.cancel(); finish(started); }
    }, 200);
    VOICE.speaking = true;
    synth.speak(utterance);
  });
}

// Spielt ein Stück auf dem freigeschalteten Abspieler. Löst auf, wenn es zu Ende ist; wirft, wenn der Ton blockiert ist oder nie startet.
function playChunk(url, alive) {
  return new Promise((resolve, reject) => {
    if (!VOICE.player) VOICE.player = new Audio();
    const audio = VOICE.player;
    VOICE.audio = audio;
    let done = false, started = false;
    const begun = Date.now();
    const end = (error) => {
      if (done) return;
      done = true;
      clearInterval(watch);
      audio.onended = audio.onerror = audio.onplaying = null;
      if (error) reject(error); else resolve();
    };
    audio.onplaying = () => { started = true; };
    audio.onended = () => end();
    audio.onerror = () => end(new Error(tr("Die Stimme konnte nicht abgespielt werden.")));
    const watch = setInterval(() => {
      if (!alive()) { audio.pause(); end(); return; }
      const limit = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration * 1000 + 5000 : 60000;
      if (!started && Date.now() - begun > VOICE.PLAY_START_WAIT) { audio.pause(); end(new Error(tr("Die Stimme konnte nicht abgespielt werden."))); }
      else if (Date.now() - begun > limit + VOICE.PLAY_START_WAIT) { audio.pause(); end(); }
    }, 200);
    audio.src = url;
    const promise = audio.play();
    if (promise?.catch) promise.catch((e) => end(e));
  });
}

// Bestellt die Stimme für ein Stück Text beim Add-on und gibt die Adresse des Tons zurück.
async function fetchSpeech(text) {
  const response = await fetch("api/voice/speak", {
    method: "POST", credentials: "same-origin",
    headers: { "X-Requested-With": "ki-chat", "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (!response.ok) throw await voiceError(response);
  const url = URL.createObjectURL(await response.blob());
  VOICE.urls.push(url);
  return url;
}

function stopSpeaking() {
  try { window.speechSynthesis?.cancel(); } catch { /* optional */ }
  if (VOICE.audio) { try { VOICE.audio.pause(); VOICE.audio.onended = VOICE.audio.onerror = VOICE.audio.onplaying = null; } catch { /* optional */ } VOICE.audio = null; }
  for (const url of VOICE.urls.splice(0)) URL.revokeObjectURL(url);
  VOICE.level = 0;
}

// ------------------------------------------------------------- Partikel-Kugel mit Ringen
// Eine leuchtende Kugel aus Partikeln (Fibonacci-Kugel, dreht sich, Tiefe über Größe und Helligkeit) mit leuchtendem Kern
// und drei gegenläufigen Ringen aus Bögen. Der Pegel lässt die Kugel pulsieren und den Rand sprühen, beim Antworten laufen
// Wellen über die Oberfläche, beim Nachdenken drehen Kugel und Ringe schneller. Maus (auch Hover) und Finger wischen
// Teilchen weg; sie schwingen zurück. Nur Partikel, keine Linien.

const RING = {
  p: [], frame: 0, running: false, last: 0, rot: 0, spin: 0.2, w: 0, bound: false,
  ptr: { x: 0, y: 0, vx: 0, vy: 0, on: false, t: 0 },
  arcs: [ // Ringe: Radius (Anteil der Breite), Bögen (Länge, Lücke in Grad), Drehrichtung und Tempo
    { r: 0.335, on: 70, off: 30, dir: 1, speed: 0.30, density: 2.4 },
    { r: 0.39, on: 40, off: 20, dir: -1, speed: 0.22, density: 2.0 },
    { r: 0.45, on: 8, off: 10, dir: 1, speed: 0.12, density: 1.6 },
  ],
};

function startRing() {
  const canvas = $("voice-ring");
  const scale = Math.min(2, window.devicePixelRatio || 1);
  const size = Math.round(Math.min(window.innerWidth - 24, window.innerHeight * 0.5, 480)); // darunter muss die Antwort Platz haben
  canvas.width = canvas.height = Math.round(size * scale);
  canvas.style.width = canvas.style.height = `${size}px`;
  RING.w = canvas.width;
  const small = size < 340;
  const golden = Math.PI * (3 - Math.sqrt(5));
  const sphere = small ? 900 : 1500;
  RING.p = [];
  for (let i = 0; i < sphere; i++) { // Kugel
    const y = 1 - ((i + 0.5) / sphere) * 2, r = Math.sqrt(1 - y * y), a = i * golden;
    RING.p.push({ kind: 0, ux: Math.cos(a) * r, uy: y, uz: Math.sin(a) * r, size: (0.55 + Math.random() * 0.6) * scale, phase: Math.random() * 6.28, ox: 0, oy: 0, vx: 0, vy: 0, k: 0.05 + Math.random() * 0.03 });
  }
  RING.arcs.forEach((ring, ri) => { // Ringe aus Bögen
    const arcs = Math.round(360 / (ring.on + ring.off));
    for (let n = 0; n < arcs; n++) {
      const start = n * (ring.on + ring.off) + ri * 17;
      const count = Math.max(3, Math.round(ring.on * ring.density * (small ? 0.6 : 1)));
      for (let j = 0; j < count; j++) {
        RING.p.push({ kind: 1, ring: ri, a0: (start + (j / count) * ring.on) * Math.PI / 180, jit: (Math.random() - 0.5) * 0.012, size: (0.6 + Math.random() * 0.7) * scale, phase: Math.random() * 6.28, ox: 0, oy: 0, vx: 0, vy: 0, k: 0.05 + Math.random() * 0.03 });
      }
    }
  });
  if (!RING.bound) {
    RING.bound = true;
    const at = (e) => {
      const box = canvas.getBoundingClientRect();
      const x = (e.clientX - box.left) * (canvas.width / box.width), y = (e.clientY - box.top) * (canvas.height / box.height);
      const q = RING.ptr, dt = Math.max(1, e.timeStamp - q.t);
      q.vx = q.on ? (x - q.x) / dt * 16 : 0; q.vy = q.on ? (y - q.y) / dt * 16 : 0; // Wischgeschwindigkeit je Bild
      q.x = x; q.y = y; q.t = e.timeStamp; q.on = true;
      kickRing();
    };
    canvas.addEventListener("pointermove", at);
    canvas.addEventListener("pointerdown", (e) => { canvas.setPointerCapture?.(e.pointerId); at(e); });
    for (const name of ["pointerleave", "pointerup", "pointercancel"]) canvas.addEventListener(name, () => { RING.ptr.on = false; kickRing(); });
  }
  RING.ptr.on = false;
  RING.last = 0;
  kickRing();
}

function kickRing() {
  if (RING.running || !VOICE.open) return;
  RING.running = true;
  const tick = (now) => {
    const energy = stepRing(now);
    if (VOICE.open && (!reducedMotion() || RING.ptr.on || energy > 0.02)) RING.frame = requestAnimationFrame(tick);
    else RING.running = false;
  };
  RING.frame = requestAnimationFrame(tick);
}

function stopRing() { cancelAnimationFrame(RING.frame); RING.running = false; RING.ptr.on = false; }
function drawRing(now) { stepRing(now); }

function stepRing(now) {
  const canvas = $("voice-ring");
  if (!canvas || !canvas.width || !RING.p.length) return 0;
  const g = canvas.getContext("2d");
  const w = canvas.width, c = w / 2;
  const t = now / 1000, st = VOICE.state, still = reducedMotion();
  const dt = RING.last ? Math.min(0.05, t - RING.last) : 0.016;
  RING.last = t;
  let amp;
  if (st === "listening") amp = VOICE.meter ? VOICE.target : Math.max(VOICE.target, 0.2 + 0.1 * Math.sin(t * 3.1) * Math.sin(t * 1.3)); // Browser-Erkennung liefert keinen Pegel
  else if (st === "speaking") amp = 0.35 + 0.3 * Math.sin(t * 5.1) * Math.sin(t * 2.3);
  else if (st === "thinking") amp = 0.16;
  else amp = 0.04;
  VOICE.level += (amp - VOICE.level) * 0.18;
  VOICE.target *= 0.9;
  const lvl = still ? 0 : VOICE.level;
  const wantSpin = st === "thinking" ? 1.6 : st === "speaking" ? 0.55 : st === "listening" ? 0.4 : 0.22;
  RING.spin += (wantSpin - RING.spin) * 0.05;
  if (!still) RING.rot += dt * RING.spin;
  const speed = st === "thinking" ? 4 : 1;
  const error = st === "error", dim = st === "muted" || st === "idle";
  const hue = error ? "255,112,100" : "96,196,255", hueRing = error ? "255,150,130" : "120,170,255";
  const pulse = still ? 1 : 1 + Math.sin(t * 1.4) * 0.015 + lvl * 0.16;
  const R = w * 0.255 * pulse;
  const q = RING.ptr, reach = w * 0.1;

  g.globalCompositeOperation = "source-over";
  g.clearRect(0, 0, w, w);
  g.globalCompositeOperation = "lighter";
  // Leuchten: weiter Schein, dichter Kern, heller Punkt in der Mitte
  const glow = (radius, alpha, rgb) => {
    radius = Math.min(radius, c); // nie größer als die Fläche, sonst bricht der Schein am Rand als Viereck ab
    const grad = g.createRadialGradient(c, c, 0, c, c, radius);
    for (const [at, k] of [[0, 1], [0.25, 0.62], [0.5, 0.3], [0.75, 0.1], [0.9, 0.025], [1, 0]]) grad.addColorStop(at, `rgba(${rgb},${alpha * k})`); // weich auslaufen
    g.fillStyle = grad; g.beginPath(); g.arc(c, c, radius, 0, Math.PI * 2); g.fill();
  };
  const strength = dim ? 0.7 : 1;
  glow(R * (2.2 + lvl * 1.0), 0.26 * strength, hue);
  glow(R * (1.3 + lvl * 0.4), 0.38 * strength, hue);
  glow(R * 0.55, 0.75 * strength, "200,235,255");

  const cy = Math.cos(RING.rot), sy = Math.sin(RING.rot), tilt = 0.32, ct = Math.cos(tilt), stl = Math.sin(tilt);
  const buckets = [[[], [], [], []], [[], [], [], []]]; // [Kugel, Ringe] x Helligkeitsstufen
  let energy = 0;
  for (const p of RING.p) {
    let sx, sy2, depth = 1, scale = 1, alpha;
    if (p.kind === 0) {
      // Oberfläche: Pegel lässt einzelne Teilchen nach außen springen, beim Antworten laufen Wellen über die Kugel
      const noise = 0.5 + 0.5 * Math.sin(p.phase + t * 6);
      const wave = st === "speaking" ? Math.sin(p.uy * 7 - t * 5) * 0.07 * Math.min(1, lvl * 2.5) : 0;
      const rad = 1 + lvl * 0.42 * noise + wave;
      const x1 = p.ux * cy + p.uz * sy, z1 = -p.ux * sy + p.uz * cy;
      const y2 = p.uy * ct - z1 * stl, z2 = p.uy * stl + z1 * ct;
      depth = (z2 + 1) / 2;
      scale = 1 / (1 - z2 * 0.22);
      sx = c + x1 * R * rad * scale; sy2 = c + y2 * R * rad * scale;
      alpha = 0.18 + 0.82 * depth * depth;
    } else {
      const ring = RING.arcs[p.ring];
      const a = p.a0 + (still ? 0 : t * ring.speed * ring.dir * speed);
      const rr = w * ring.r * (1 + lvl * 0.025 * (p.ring + 1)) * (1 + p.jit);
      sx = c + Math.cos(a) * rr; sy2 = c + Math.sin(a) * rr;
      alpha = 0.35 + 0.35 * (0.5 + 0.5 * Math.sin(p.phase + t * 1.6));
    }
    // Wischen: Versatz je Teilchen, der zurückfedert
    p.vx += -p.ox * p.k; p.vy += -p.oy * p.k;
    if (q.on) {
      const dx = sx + p.ox - q.x, dy = sy2 + p.oy - q.y, d = Math.hypot(dx, dy);
      if (d < reach) {
        const f = (1 - d / reach) ** 2;
        const nx = d > 0.5 ? dx / d : Math.cos(p.phase), ny = d > 0.5 ? dy / d : Math.sin(p.phase);
        p.vx += nx * f * w * 0.016 + q.vx * f * 0.35;
        p.vy += ny * f * w * 0.016 + q.vy * f * 0.35;
      }
    }
    p.vx *= 0.86; p.vy *= 0.86; p.ox += p.vx; p.oy += p.vy;
    energy += Math.abs(p.vx) + Math.abs(p.vy);
    p.sx = sx + p.ox; p.sy = sy2 + p.oy; p.sz = p.size * scale * (p.kind === 0 ? 0.8 + depth * 0.9 : 1) * (1 + lvl * 0.5);
    const a2 = Math.min(1, alpha * (dim ? 0.75 : 1));
    buckets[p.kind][Math.min(3, Math.floor(a2 * 4))].push(p);
  }
  for (let kind = 0; kind < 2; kind++) {
    g.fillStyle = `rgb(${kind ? hueRing : hue})`;
    buckets[kind].forEach((list, i) => {
      g.globalAlpha = (i + 0.6) / 4.2;
      g.beginPath();
      for (const p of list) { g.moveTo(p.sx + p.sz, p.sy); g.arc(p.sx, p.sy, p.sz, 0, Math.PI * 2); }
      g.fill();
    });
  }
  g.globalAlpha = 1;
  g.globalCompositeOperation = "source-over";
  return energy / RING.p.length;
}

document.addEventListener("visibilitychange", () => { if (document.hidden && VOICE.open && VOICE.state === "listening") talkReset(); });
function talkReset() { VOICE.token++; stopCapture(); setVoiceState("idle"); }
