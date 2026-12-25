"use strict";
// Live-Gespräch: durchgehend sprechen und zuhören über GPT-Live (WebRTC), nur wenn `voice.live` eingeschaltet ist.
// Baut auf voice.js auf (VOICE, handleSentence, sentenceCutter, setVoiceState).
//
// GPT-Live hört und spricht. Gibt es einen Auftrag weiter (session.delegation.created), geht das zuletzt Gehörte denselben
// Weg wie jede gesprochene Nachricht (Schnellpfad, sonst Claude) und die Antwort Satz für Satz zurück
// (session.commentary.append). Rechte und Sperren prüft wie immer das Add-on. Der OpenAI-Schlüssel kommt nie in den Browser.

const LIVE = {
  pc: null, dc: null, mic: null, watch: null, token: 0, ready: false, events: 0,
  heard: "",     // Gehörtes, das noch zu keinem Auftrag gehört
  line: "",      // was die Person gerade sagt (Anzeige)
  said: "",      // was die Stimme gerade sagt (Anzeige)
  heardAt: 0, saidAt: 0, activeAt: 0, startedAt: 0,
  queue: [], working: false, turn: null, connecting: false,
  jobAt: 0,      // wann zuletzt ein Auftrag mit Text kam
  idle: 45000, max: 900000,
  CONNECT_WAIT: 12000,  // so lange darf der Verbindungsaufbau dauern (ms)
  SETTLE: 500,          // so lange Ruhe im Gehörten, dann gilt der Auftrag als vollständig
  SETTLE_MAX: 2000,
  NEW_SENTENCE: 1500,  // nach so viel Pause und einer Antwort der Stimme beginnt ein neuer Satz
  FORGET: 8000,        // älteres Gehörtes ohne Auftrag (Plauderei) gehört nicht zum nächsten
};

const liveActive = () => !!LIVE.pc;

// true = das Live-Gespräch läuft (oder das Fenster wurde inzwischen geschlossen); false = stattdessen Satz für Satz.
async function startLive(token) {
  setVoiceState("thinking", tr("Ich verbinde …"));
  VOICE.meter = false;
  LIVE.connecting = true;
  try {
    const mic = await navigator.mediaDevices.getUserMedia({
      audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    LIVE.connecting = false;
    if (!VOICE.open || token !== VOICE.token) { mic.getTracks().forEach((t) => t.stop()); return true; }
    mic.getAudioTracks().forEach((t) => { t.enabled = !VOICE.muted; });
    const pc = new RTCPeerConnection();
    Object.assign(LIVE, { pc, mic, token, ready: false, heard: "", line: "", said: "", heardAt: 0, saidAt: 0, jobAt: 0, queue: [], working: false, startedAt: Date.now(), activeAt: Date.now() });
    pc.addTrack(mic.getAudioTracks()[0], mic);
    pc.addTransceiver("video", { direction: "sendonly" }); // von OpenAI so vorgegeben; die Kamera wird nicht geöffnet
    pc.ontrack = (event) => {
      if (LIVE.pc !== pc) return;
      if (!VOICE.player) VOICE.player = new Audio();
      VOICE.player.srcObject = event.streams[0];
      VOICE.player.play()?.catch(() => toast(tr("Tippe auf „Sprechen“, damit ich zu hören bin.")));
    };
    const dc = pc.createDataChannel("oai-events");
    LIVE.dc = dc;
    dc.onmessage = (event) => {
      if (LIVE.dc !== dc) return;
      let data = null;
      try { data = JSON.parse(event.data); } catch { return; }
      liveEvent(data);
    };
    pc.onconnectionstatechange = () => {
      if (LIVE.pc === pc && pc.connectionState === "failed") endLive(tr("Die Verbindung ist abgebrochen. Tippe zum Sprechen."));
    };
    await pc.setLocalDescription(await pc.createOffer());
    await iceGathered(pc);
    if (LIVE.pc !== pc) return true;
    const answer = await api("api/voice/live", { method: "POST", body: JSON.stringify({ sdp: pc.localDescription.sdp }) });
    if (LIVE.pc !== pc) return true;
    LIVE.idle = (answer.idle || 45) * 1000;
    LIVE.max = (answer.max || 900) * 1000;
    await pc.setRemoteDescription({ type: "answer", sdp: answer.sdp });
    if (LIVE.pc !== pc) return true;
    LIVE.startedAt = LIVE.activeAt = Date.now();
    LIVE.watch = setInterval(liveWatch, 300);
    return true;
  } catch (err) {
    LIVE.connecting = false;
    stopLive();
    if (!VOICE.open || token !== VOICE.token) return true;
    if (!["NotAllowedError", "SecurityError", "NotFoundError"].includes(err?.name)) {
      toast(`${err?.message || tr("Das Live-Gespräch kommt nicht zustande.")} ${tr("Ich höre dir stattdessen Satz für Satz zu.")}`);
    }
    return false; // Mikrofon-Fehler meldet die normale Aufnahme
  }
}

// Die Verbindungsdaten müssen vollständig sein, bevor das Angebot verschickt wird.
function iceGathered(pc) {
  if (pc.iceGatheringState === "complete") return Promise.resolve();
  return new Promise((resolve) => {
    const done = () => { clearTimeout(timer); pc.removeEventListener("icegatheringstatechange", check); resolve(); };
    const check = () => { if (pc.iceGatheringState === "complete") done(); };
    const timer = setTimeout(done, 2000);
    pc.addEventListener("icegatheringstatechange", check);
  });
}

function liveSend(type, fields = {}) {
  if (LIVE.dc?.readyState !== "open") return;
  LIVE.events += 1;
  LIVE.dc.send(JSON.stringify({ type, event_id: `ev_${LIVE.events}`, ...fields }));
}

function liveListening() {
  if (!VOICE.open || !liveActive()) return;
  if (VOICE.muted) setVoiceState("muted");
  else if (LIVE.working) setVoiceState("thinking");
  else setVoiceState("listening");
}

function liveEvent(event) {
  const now = Date.now();
  if (event.type === "session.started") {
    LIVE.ready = true;
    LIVE.activeAt = now;
    if (VOICE.muted) muteLive(true); else liveListening();
  } else if (event.type === "session.input_transcript.delta") {
    if (LIVE.saidAt > LIVE.heardAt) LIVE.line = ""; // die Stimme hat inzwischen gesprochen: neuer Satz der Person
    // Was die Stimme selbst beantwortet hat (ohne Auftrag), darf nicht in den nächsten Auftrag rutschen.
    const pause = now - LIVE.heardAt;
    if (!LIVE.queue.length && (pause > LIVE.FORGET || (pause > LIVE.NEW_SENTENCE && LIVE.saidAt > LIVE.heardAt))) LIVE.heard = "";
    LIVE.heard += event.delta || "";
    LIVE.line += event.delta || "";
    LIVE.heardAt = LIVE.activeAt = now;
    VOICE.target = 0.6;
    $("voice-said").textContent = LIVE.line.trim();
    if (VOICE.state !== "listening" && !LIVE.working) liveListening();
  } else if (event.type === "session.output_transcript.delta") {
    if (LIVE.heardAt > LIVE.saidAt) LIVE.said = "";
    LIVE.said += event.delta || "";
    LIVE.saidAt = LIVE.activeAt = now;
    VOICE.target = 0.7;
    if (LIVE.turn?.answerSentAt && !LIVE.turn.firstSound) { LIVE.turn.firstSound = now; LIVE.turn.report?.(); }
    if (!LIVE.working) $("voice-answer").textContent = LIVE.said.trim();
    if (VOICE.state !== "speaking") setVoiceState("speaking");
  } else if (event.type === "session.delegation.created") {
    LIVE.activeAt = now;
    LIVE.queue.push({ id: event.delegation?.id ?? null, at: now });
    runDelegations();
  } else if (event.type === "session.closed") {
    endLive();
  } else if (event.type === "error") {
    console.warn("live", event.error?.message || event.error?.code || event);
  }
}

function liveWatch() {
  if (!liveActive()) return;
  const now = Date.now();
  if (!LIVE.ready) {
    if (now - LIVE.startedAt > LIVE.CONNECT_WAIT) endLive(tr("Das Live-Gespräch kommt nicht zustande. Tippe zum Sprechen."));
    return;
  }
  if (VOICE.state === "speaking" && now - LIVE.saidAt > 1200) liveListening();
  const quiet = !LIVE.working && !LIVE.queue.length && now - LIVE.activeAt > LIVE.idle;
  if (quiet || now - LIVE.startedAt > LIVE.max) endLive(); // nicht offen lassen: jede Minute kostet
}

// Aufträge nacheinander erledigen: der nächste wartet, bis die Antwort auf den vorigen da ist.
async function runDelegations() {
  if (LIVE.working) return;
  LIVE.working = true;
  const pc = LIVE.pc;
  try {
    while (LIVE.pc === pc && LIVE.queue.length) {
      const job = LIVE.queue.shift();
      // Die Abschrift kommt manchmal kurz nach dem Auftrag: warten, bis nichts mehr nachkommt.
      while (LIVE.pc === pc && Date.now() - job.at < LIVE.SETTLE_MAX && (!LIVE.heard.trim() || Date.now() - LIVE.heardAt < LIVE.SETTLE)) {
        await new Promise((resolve) => setTimeout(resolve, 100));
      }
      if (LIVE.pc !== pc) return;
      const text = LIVE.heard.replace(/\s+/g, " ").trim();
      LIVE.heard = "";
      if (text) {
        LIVE.jobAt = job.at;
        await delegateToAssistant(job, text);
      } else if (!LIVE.queue.length && job.at - LIVE.jobAt > LIVE.FORGET) { // ein Nachzügler zum selben Satz bleibt still
        liveSend("session.commentary.append", { delegation_id: job.id, content: tr("Das habe ich nicht verstanden. Sag es bitte noch einmal.") });
      }
    }
  } finally {
    if (LIVE.pc === pc) { LIVE.working = false; LIVE.activeAt = Date.now(); liveListening(); }
  }
}

async function delegateToAssistant(job, text) {
  const pc = LIVE.pc;
  const alive = () => VOICE.open && LIVE.pc === pc && LIVE.token === VOICE.token;
  const turn = { path: "ai", heardAt: Date.now(), stt: Date.now() - job.at, firstText: 0, answerAt: 0, answerSentAt: 0, firstSound: 0, sentences: 0 };
  LIVE.turn = turn;
  const tell = (content) => liveSend("session.commentary.append", { delegation_id: job.id, content });
  const cut = sentenceCutter((sentence) => {
    for (const part of speechChunks(sentence)) { turn.answerSentAt ||= Date.now(); turn.sentences++; tell(part); }
  });
  $("voice-said").textContent = text;
  $("voice-answer").textContent = "";
  if (!VOICE.muted) setVoiceState("thinking");
  try {
    const sentence = stripWake(text, state.me?.voice_wake || "") || text;
    const onText = (part) => {
      if (!alive()) return;
      turn.firstText ||= Date.now();
      $("voice-answer").textContent = part;
      cut(part, false);
    };
    const answer = await handleSentence(sentence, alive, onText, turn);
    if (answer === null || !alive()) return;
    $("voice-answer").textContent = answer;
    cut(answer, true);
    if (!turn.sentences) tell(tr("Erledigt."));
    VOICE.used = true;
    if (VOICE.standalone) $("voice-keep").hidden = false;
  } catch (err) {
    if (!alive()) return;
    tell(`${tr("Das hat nicht geklappt")}. ${err?.message || ""}`.trim());
  }
  turn.answerAt = Date.now();
  // Die Zeiten erst melden, wenn die Stimme angefangen hat (oder ohne diese Angabe, falls sie stumm bleibt).
  const report = () => { if (turn.report) { turn.report = null; reportTiming(turn); } };
  turn.report = report;
  if (turn.firstSound) report(); else setTimeout(report, 4000);
}

function muteLive(on) {
  LIVE.mic?.getAudioTracks().forEach((t) => { t.enabled = !on; });
  liveSend(on ? "session.input_audio.mute" : "session.input_audio.unmute");
  LIVE.activeAt = Date.now();
  if (on) setVoiceState("muted");
  else { VOICE.state = "idle"; liveListening(); }
}

function stopLive() {
  const { pc, dc, mic, watch } = LIVE;
  if (!pc) return;
  liveSend("session.close");
  Object.assign(LIVE, { pc: null, dc: null, mic: null, watch: null, turn: null, ready: false, queue: [], working: false, heard: "" });
  clearInterval(watch);
  mic?.getTracks().forEach((t) => t.stop());
  if (VOICE.player) VOICE.player.srcObject = null;
  if (dc) dc.onmessage = null;
  setTimeout(() => { try { pc.close(); } catch { /* schon zu */ } }, 300); // damit „session.close“ noch ankommt
  VOICE.level = 0;
}

function endLive(message = "") {
  stopLive();
  if (VOICE.open) setVoiceState("idle", message || tr("Gespräch beendet. Tippe zum Sprechen."));
}
