"use strict";

// Alle Pfade sind relativ, damit die Seite unter dem Ingress-Pfad von Home Assistant funktioniert.
const $ = (id) => document.getElementById(id);
const state = { draftKey: null, research: false, incognito: false, incognitoId: null, view: "chat", schedules: [], files: [], quote: "", recent: [], chats: [], projects: [], activeId: null, newProject: null, projectId: null, streaming: null, me: null, effort: "medium", heldUnread: null, shownAt: null, model: "", web: true };
const ui = { projectsOpen: true, openProjects: new Set() };
const SIDE_CHATS = 15; // so viele neueste Chats stehen in der Seitenleiste; alles andere unter „Alle Chats“

// ---------------------------------------------------------------- Hilfen

const SVG_NS = "http://www.w3.org/2000/svg";
const ICONS = {
  server: ["M4 5h16v6H4zM4 13h16v6H4z", "M8 8h.01M8 16h.01"],
  sliders: ["M4 7h9M17 7h3M4 17h3M11 17h9", "M15 5v4M9 15v4"],
  lock: ["M7 11V8a5 5 0 0 1 10 0v3", "M6 11h12v9H6z"],
  gauge: ["M4.5 17.5a8.5 8.5 0 1 1 15 0", "M12 13.5l3.2-4.2", "M12 13.5h.01"],
  github: ["M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12"],
  share: ["M18 8a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M6 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M18 22a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"],
  link: ["M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1", "M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"],
  download: ["M12 4v11M7 11l5 5 5-5M5 20h14"],
  attach: ["M20.5 11.5l-8.2 8.2a5 5 0 0 1-7.1-7.1l8.5-8.5a3.3 3.3 0 0 1 4.7 4.7l-8.5 8.5a1.7 1.7 0 0 1-2.4-2.4l7.8-7.8"],
  note: ["M6 4h12v16H6z", "M9 9h6M9 13h6M9 17h3"],
  file: ["M7 3h7l5 5v13H7z", "M14 3v5h5"],
  picture: ["M4 5h16v14H4z", "M4 16l5-5 4 4 3-3 4 4", "M9 9.5h.01"],
  edit: ["M16.5 4.5l3 3L8 19l-4 1 1-4z"],
  refresh: ["M19.5 12a7.5 7.5 0 1 1-2.2-5.3", "M19.5 4.5v4.5H15"],
  arrowDown: ["M12 5v14M6 13l6 6 6-6"],
  trash: ["M5 7h14M10 7V5h4v2M7 7l1 12h8l1-12"],
  archive: ["M4 5h16v4H4z", "M5.5 9v8.5a2 2 0 0 0 2 2h9a2 2 0 0 0 2-2V9", "M10 13h4"],
  arrowUp: ["M12 19V5M6 11l6-6 6 6"],
  stop: ["M7 7h10v10H7z"],
  copy: ["M9 9h10v10H9zM5 15V5h10"],
  check: ["M5 12l5 5 9-10"],
  more: ["M5 12h.01M12 12h.01M19 12h.01"],
  pin: ["M9 4h6l-1 5 3 3v2H7v-2l3-3zM12 14v7"],
  plus: ["M12 5v14M5 12h14"],
  chevron: ["M9 6l6 6-6 6"],
  "chevron-left": ["M15 6l-6 6 6 6"],
  folder: ["M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"],
  chat: ["M20 15a2 2 0 0 1-2 2H8l-4 4V6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2z"],
  fold: ["M4 8l4 4-4 4M12 6h8M12 12h8M12 18h8"],
  close: ["M6 6l12 12M18 6L6 18"],
  mic: ["M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3z", "M6 11a6 6 0 0 0 12 0M12 17v4"],
  wave: ["M4 12v0M8 8v8M12 4v16M16 8v8M20 12v0"],
  reply: ["M9 14L4 9l5-5", "M4 9h9a6 6 0 0 1 6 6v4"],
  quote: ["M5 5v6a3 3 0 0 0 3 3h11", "M15 10l4 4-4 4"],
  info: ["M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17z", "M12 11v5.5", "M12 7.8h.01"],
  bolt: ["M13 3L5 13.5h6L10 21l8-10.5h-6z"],
  phone: ["M8 3h8a1.5 1.5 0 0 1 1.5 1.5v15A1.5 1.5 0 0 1 16 21H8a1.5 1.5 0 0 1-1.5-1.5v-15A1.5 1.5 0 0 1 8 3z", "M11 18h2"],
  bell: ["M6 16.5V11a6 6 0 1 1 12 0v5.5l1.5 2h-15z", "M10 20.5h4"],
  bug: ["M9 7a3 3 0 0 1 6 0M8 9h8v5a4 4 0 0 1-8 0zM4 10l4 1.5M20 10l-4 1.5M4 18l4-2M20 18l-4-2M12 9v10"],
  code: ["M8 8l-4 4 4 4M16 8l4 4-4 4M13.5 5l-3 14"],
  diagram: ["M9 4h6v4H9z", "M3 16h6v4H3z", "M15 16h6v4h-6z", "M12 8v4M6 16v-4h12v4"],
  pen: ["M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"],
  eye: ["M2.5 12C3.5 10.5 7 6 12 6s8.5 4.5 9.5 6c-1 1.5-4.5 6-9.5 6s-8.5-4.5-9.5-6z", "M12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z"],
  eyeOff: ["M3 3l18 18", "M10.6 6.1A9.6 9.6 0 0 1 12 6c5 0 8.5 4.5 9.5 6a14 14 0 0 1-3.2 3.6M6.5 7.6A14 14 0 0 0 2.5 12c1 1.5 4.5 6 9.5 6 1.5 0 2.8-.4 4-1", "M9.9 10a3 3 0 0 0 4.1 4.1"],
  stack: ["M7 5h10M5 9h14M4 13h16l-1.5 6h-13z"],
  skill: ["M6 4h11a2 2 0 0 1 2 2v13H8a2 2 0 0 1-2-2z", "M6 17a2 2 0 0 1 2-2h11", "M10 8h5"],
  memory: ["M12 3a5 5 0 0 0-5 5c0 2 1 3 2 4v2h6v-2c1-1 2-2 2-4a5 5 0 0 0-5-5z", "M10 18h4M10.5 21h3"],
  ghost: ["M5 21V11a7 7 0 0 1 14 0v10l-2.33-2-2.34 2-2.33-2-2.33 2-2.34-2z", "M9.5 11h.01M14.5 11h.01"],
  sun: ["M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z", "M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M18.7 5.3l-1.4 1.4M6.7 17.3l-1.4 1.4"],
  logout: ["M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4M10 16l-4-4 4-4M6 12h11"],
  upload: ["M12 16V5M7 9l5-5 5 5M5 20h14"],
  globe: ["M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z", "M3 12h18", "M12 3c2.5 2.5 3.8 5.5 3.8 9s-1.3 6.5-3.8 9c-2.5-2.5-3.8-5.5-3.8-9S9.5 5.5 12 3z"],
  clock: ["M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16z", "M12 8v4.5l3 1.8"],
  search: ["M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14z", "M16.5 16.5L21 21"],
  setup: ["M4 6.5l1.8 1.8L9 5", "M4 14.5l1.8 1.8L9 13", "M13 7h7", "M13 15h7"],
  data: ["M5 7c0-1.7 3.1-3 7-3s7 1.3 7 3-3.1 3-7 3-7-1.3-7-3z", "M5 7v10c0 1.7 3.1 3 7 3s7-1.3 7-3V7", "M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3"],
  play: ["M8 5.5v13l10.5-6.5z"],
  pause: ["M8 6v12M16 6v12"],
  megaphone: ["M4 10v4h3l7 4V6L7 10z", "M17.5 9.5a4 4 0 0 1 0 5"],
  chart: ["M5 20V11M12 20V4M19 20v-6"],
  cube: ["M12 3l8 4.5v9L12 21l-8-4.5v-9z", "M4 7.5l8 4.5 8-4.5M12 12v9"],
  headset: ["M5 14v-2a7 7 0 0 1 14 0v2", "M5 14h2.5v5H5zM16.5 14H19v5h-2.5z", "M17.5 19c0 1.5-2 2-4 2"],
  users: ["M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6z", "M3.5 19a5.5 5.5 0 0 1 11 0", "M16 6.3a3 3 0 0 1 0 5.4M17.5 14a5 5 0 0 1 3 5"],
  refresh: ["M20 11a8 8 0 0 0-14.5-4.2L4 9", "M4 4v5h5", "M4 13a8 8 0 0 0 14.5 4.2L20 15", "M20 20v-5h-5"],
  pulse: ["M3 12h4l2.5-6 4 12 2.5-6H21"],
  gear: ["M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6z", "M19.4 13.5a7.7 7.7 0 0 0 0-3l2-1.5-2-3.4-2.3.9a7.5 7.5 0 0 0-2.6-1.5L14 2.5h-4l-.5 2.5a7.5 7.5 0 0 0-2.6 1.5l-2.3-.9-2 3.4 2 1.5a7.7 7.7 0 0 0 0 3l-2 1.5 2 3.4 2.3-.9a7.5 7.5 0 0 0 2.6 1.5l.5 2.5h4l.5-2.5a7.5 7.5 0 0 0 2.6-1.5l2.3.9 2-3.4z"],
  calendarClock: ["M4 6h14v6", "M4 6v13h8", "M8 3v4M14 3v4", "M4 10h14", "M17.5 21a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9z", "M17.5 14.5v3l1.8 1"],
  folderX: ["M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z", "M9.5 11.5l5 5M14.5 11.5l-5 5"],
};

function icon(name, solid) {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "icon" + (solid ? " solid" : ""));
  for (const d of ICONS[name]) {
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

function node(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text != null) el.textContent = text;
  return el;
}

// Suche und Kacheln, gemeinsam für Skills, Konnektoren und Pakete
const foldText = (text) => String(text || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");

// Alle Wörter der Suche müssen vorkommen (ohne Groß-/Kleinschreibung und Akzente)
function wordsMatch(query, haystack) {
  const words = foldText(query).split(/\s+/).filter(Boolean);
  if (!words.length) return true;
  const text = foldText(haystack);
  return words.every((w) => text.includes(w));
}

function searchInput(label, value) {
  const input = node("input", "field");
  input.type = "search";
  input.maxLength = 80;
  input.placeholder = label;
  input.setAttribute("aria-label", label);
  input.autocomplete = "off";
  input.spellcheck = false;
  input.value = value || "";
  return input;
}

// Kachel mit Symbol; ohne Symbol die Anfangsbuchstaben (zum Beispiel für Dienste ohne Logo)
function tile(iconName, label) {
  const box = node("span", "tile");
  box.setAttribute("aria-hidden", "true");
  if (iconName && ICONS[iconName]) box.append(icon(iconName));
  else box.textContent = initials(label);
  return box;
}

// Rundes Profilbild aus Home Assistant; ohne Bild (oder bei einem Fehler) bleibt der Anfangsbuchstabe
function fillAvatar(box, label) {
  const letter = (label || "?").charAt(0).toUpperCase();
  box.textContent = letter;
  if (!state.me || !state.me.picture) return;
  const img = document.createElement("img");
  img.alt = "";
  img.className = "avatar-img";
  img.addEventListener("load", () => { box.classList.add("has-img"); box.replaceChildren(img); });
  img.addEventListener("error", () => { box.classList.remove("has-img"); box.textContent = letter; });
  img.src = "api/me/picture";
}

function initials(label) {
  const words = String(label || "").split(/[\s\-_.]+/).filter(Boolean);
  const letters = words.length > 1 ? words[0][0] + words[1][0] : (words[0] || "?").slice(0, 2);
  return letters.toUpperCase();
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...options,
    headers: {
      "X-Requested-With": "ki-chat",
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      ...(options.headers || {}),
    },
  });
  if (response.status === 401) { window.location.assign("login"); throw new Error("HTTP 401"); }
  if (!response.ok) {
    const error = new Error(`HTTP ${response.status}`);
    error.status = response.status;
    try { error.detail = (await response.json()).detail; } catch { /* keine Meldung */ }
    throw error;
  }
  return response.status === 204 ? null : response.json();
}

let toastTimer = 0;
function toast(text) {
  const el = $("toast");
  el.textContent = text;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, Math.max(4000, Math.min(9000, text.length * 60)));
}

// ------------------------------------------------------- Sheet (Dialog)

let sheetDone = null;
let sheetOnOk = null; // Formular im Fenster: prüft und speichert selbst; true = Fenster schließen
function closeSheet(result) {
  sheetOnOk = null;
  $("sheet").classList.remove("show");
  $("sheet-scrim").classList.remove("show");
  setTimeout(() => { if (!sheetDone) $("sheet").hidden = true; }, 260);
  const done = sheetDone;
  sheetDone = null;
  if (done) done(result);
}

// Ein Fenster von unten für drei Fälle: Bestätigen, Text eingeben, aus einer Liste wählen (``items``).
// Ergebnis: ``null`` bei Abbruch, sonst true, der Text oder der ``value`` des gewählten Eintrags.
let sheetMultiline = false;
function openSheet({ title, sub = "", label = "", value = null, placeholder = "", ok = tr("OK"), danger = false, items = null, multiline = false, panel = null, onOk = null, plain = false, wide = false, maxLength = null }) {
  return new Promise((resolve) => {
    if (sheetDone) closeSheet(null);
    sheetDone = resolve;
    sheetOnOk = onOk;
    $("sheet-title").textContent = title;
    $("sheet-sub").textContent = sub;
    $("sheet").dataset.plain = plain ? "1" : "";
    $("sheet").dataset.wide = wide ? "1" : "";
    $("sheet").dataset.kind = panel ? "panel" : items ? "list" : multiline ? "multiline" : value !== null ? "input" : "confirm";
    const field = $("sheet-label");
    field.textContent = label;
    field.hidden = !label || !!items || !!panel || (value === null && !multiline);
    field.htmlFor = multiline ? "sheet-text" : "sheet-input";
    const input = multiline ? $("sheet-text") : $("sheet-input");
    $("sheet-input").hidden = multiline || value === null || !!panel;
    $("sheet-text").hidden = !multiline || !!panel;
    input.maxLength = maxLength || (multiline ? 4000 : 120);
    input.value = value ?? "";
    input.placeholder = placeholder;
    const count = $("sheet-count");
    count.hidden = !multiline || !!panel;
    const updateCount = () => { count.textContent = `${input.value.length} / ${input.maxLength}`; };
    updateCount();
    input.oninput = multiline ? updateCount : null;
    sheetMultiline = multiline;
    const list = $("sheet-list");
    list.replaceChildren();
    list.hidden = !items;
    $("sheet-actions").hidden = !!items || plain;
    $("sheet-cancel").hidden = !!panel && !onOk;
    const body = $("sheet-panel");
    body.replaceChildren();
    body.hidden = !panel;
    if (panel) panel(body);
    for (const entry of items || []) {
      const row = node("button", "sheet-item" + (entry.danger ? " danger" : "") + (entry.active ? " active" : ""));
      row.type = "button";
      if (entry.icon) row.append(icon(entry.icon));
      row.append(node("span", "", entry.label));
      if (entry.active) row.append(icon("check"));
      row.addEventListener("click", () => closeSheet(entry.value));
      list.append(row);
    }
    const okBtn = $("sheet-ok");
    okBtn.textContent = ok;
    okBtn.className = "pill " + (danger ? "danger" : "primary");
    $("sheet").hidden = false;
    requestAnimationFrame(() => {
      $("sheet").classList.add("show");
      $("sheet-scrim").classList.add("show");
      if (items) list.querySelector("button")?.focus();
      else if (panel && onOk) { if (window.matchMedia("(pointer: fine)").matches) body.querySelector("input, textarea")?.focus(); }
      else if (panel) (body.querySelector("input[type=search]") || okBtn).focus({ preventScroll: true }); // nicht nach unten springen: bei langen Listen (Gedächtnis) soll oben die Suche stehen
      else if (value === null) (danger ? $("sheet-cancel") : okBtn).focus(); // Löschen nie als Vorauswahl
      else input.focus();
      if (value !== null && !multiline && !panel) input.select();
    });
  });
}

function initSheet() {
  $("sheet-close").append(icon("close"));
  $("sheet-close").addEventListener("click", () => closeSheet(null));
  $("sheet-cancel").addEventListener("click", () => closeSheet(null));
  $("sheet-scrim").addEventListener("click", () => closeSheet(null));
  $("sheet-ok").addEventListener("click", async () => {
    if (sheetOnOk) {
      const button = $("sheet-ok");
      const handler = sheetOnOk;
      button.disabled = true;
      let done = false;
      try { done = await handler(); } catch { done = false; } finally { button.disabled = false; }
      if (done) closeSheet(true);
      return;
    }
    // Mehrzeiliges Feld darf leer bestätigt werden (z. B. Anweisungen löschen); das einzeilige nicht.
    if (sheetMultiline) closeSheet($("sheet-text").value.trim());
    else closeSheet($("sheet-input").hidden ? true : $("sheet-input").value.trim() || null);
  });
  $("sheet-input").addEventListener("keydown", (event) => {
    if (event.key === "Enter") { event.preventDefault(); $("sheet-ok").click(); }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    const fullscreen = document.querySelector(".preview.full");
    if (pop) closePopover(null);
    else if (sheetDone) closeSheet(null);
    else if (settingsUi.modal) closeSettingsModal();
    else if (fullscreen) fullscreen.classList.remove("full");
    else closeMenu();
  });
}


// ------------------------------------------------- Popover-Menü (Computer, Tablet)

// Am Computer und Tablet öffnen die Aktionen als kleines Menü direkt am Auslöser, auf dem Handy bleibt es ein Fenster von unten.
const narrowScreen = () => window.matchMedia("(max-width: 760px)").matches;
const wideScreen = () => window.matchMedia("(min-width: 640px) and (min-height: 520px)").matches;
let pop = null;

function closePopover(result = null) {
  if (!pop) return;
  const current = pop;
  pop = null;
  current.off();
  for (const el of current.nodes) el.remove();
  current.anchorRow?.classList.remove("menu-open");
  current.done(result);
}

// Menü unter den Auslöser setzen (passt es unten nicht, darüber) oder ein Untermenü neben den Eintrag; immer im sichtbaren Bereich.
function placePopover(el, rect, beside) {
  el.style.left = "0px";
  el.style.top = "0px";
  const { width, height } = el.getBoundingClientRect();
  const margin = 8;
  let x = beside ? rect.right + 4 : rect.left;
  let y = beside ? rect.top - 8 : rect.bottom + 6;
  if (beside && x + width > window.innerWidth - margin) x = rect.left - width - 4;
  if (!beside && y + height > window.innerHeight - margin) y = rect.top - height - 6;
  el.style.left = `${Math.max(margin, Math.min(x, window.innerWidth - width - margin))}px`;
  el.style.top = `${Math.max(margin, Math.min(y, window.innerHeight - height - margin))}px`;
}

function popItem(entry) {
  const row = node("button", "pop-item" + (entry.danger ? " danger" : "") + (entry.active ? " active" : "") + (entry.icon ? "" : " plain"));
  row.type = "button";
  row.setAttribute("role", "menuitem");
  if (entry.icon) row.append(icon(entry.icon));
  row.append(node("span", "pop-label", entry.label));
  if (entry.detail) row.append(node("span", "pop-detail", entry.detail));
  if (entry.submenu) { row.classList.add("has-sub"); row.append(icon("chevron")); }
  else if (entry.toggle !== undefined) {
    const sw = node("span", "pop-switch" + (entry.toggle ? " on" : ""));
    sw.setAttribute("aria-hidden", "true");
    row.setAttribute("role", "menuitemcheckbox");
    row.setAttribute("aria-checked", String(!!entry.toggle));
    row.append(sw);
  }
  else if (entry.active) row.append(icon("check"));
  else if (entry.key) row.append(node("kbd", "", entry.key));
  return row;
}

// ``items``: { value, icon, label, key?, danger?, active?, toggle?, submenu?, search? }, { divider: true } oder { heading }; ``opts.compact``: schmaleres, flacheres Menü.
// Ergebnis: ``value`` des gewählten Eintrags, ``null`` bei Abbruch.
function openPopover(anchor, items, opts = {}) {
  return new Promise((resolve) => {
    if (pop) closePopover(null);
    const scrim = node("div", "pop-scrim");
    scrim.addEventListener("click", () => closePopover(null));
    const menu = node("div", "popover" + (opts.compact ? " compact" : ""));
    menu.setAttribute("role", "menu");
    menu.tabIndex = -1;
    const nodes = [scrim, menu];
    const fine = window.matchMedia("(hover: hover)").matches;
    let sub = null;
    let subOwner = null;
    let hoverTimer = 0;

    const dropSub = () => {
      clearTimeout(hoverTimer);
      if (!sub) return;
      sub.remove();
      nodes.splice(nodes.indexOf(sub), 1);
      subOwner?.classList.remove("open");
      sub = null;
      subOwner = null;
    };

    const openSub = (row, entry, focusIt) => {
      if (subOwner === row) { if (focusIt) sub.querySelector("input, .pop-item")?.focus(); return; }
      dropSub();
      const panel = node("div", "popover sub");
      panel.setAttribute("role", "menu");
      let search = null;
      if (entry.search) {
        search = node("input", "pop-search");
        search.type = "text";
        search.placeholder = entry.search;
        search.maxLength = 80;
        search.setAttribute("aria-label", entry.search);
        panel.append(search, node("div", "pop-sep"));
      }
      const list = node("div", "pop-list");
      const rows = [];
      for (const e of entry.submenu) {
        if (e.divider) { list.append(node("div", "pop-sep")); continue; }
        const r = popItem(e);
        r.addEventListener("click", () => closePopover(e.value));
        list.append(r);
        rows.push([e, r]);
      }
      if (search) {
        search.addEventListener("input", () => {
          const q = search.value.trim().toLowerCase();
          for (const [e, r] of rows) r.hidden = !e.sticky && q !== "" && !e.label.toLowerCase().includes(q);
        });
      }
      panel.append(list);
      document.body.append(panel);
      nodes.push(panel);
      sub = panel;
      subOwner = row;
      row.classList.add("open");
      placePopover(panel, row.getBoundingClientRect(), true);
      if (focusIt) (search || list.querySelector(".pop-item"))?.focus();
    };

    for (const entry of items) {
      if (entry.divider) { menu.append(node("div", "pop-sep")); continue; }
      if (entry.heading) { menu.append(node("div", "pop-head", entry.heading)); continue; }
      const row = popItem(entry);
      if (entry.submenu) {
        row.setAttribute("aria-haspopup", "menu");
        row.addEventListener("click", () => openSub(row, entry, true));
        row.addEventListener("mouseenter", () => { if (fine) hoverTimer = setTimeout(() => openSub(row, entry, false), 140); });
        row.addEventListener("mouseleave", () => clearTimeout(hoverTimer));
      } else {
        row.addEventListener("click", () => closePopover(entry.value));
        row.addEventListener("mouseenter", () => { clearTimeout(hoverTimer); dropSub(); });
      }
      menu.append(row);
    }

    const onKey = (event) => {
      if (event.key === "Escape") { event.stopPropagation(); closePopover(null); return; }
      const panel = sub && sub.contains(document.activeElement) ? sub : menu;
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        const rows = [...panel.querySelectorAll(".pop-item:not([hidden])")];
        if (!rows.length) return;
        const i = rows.indexOf(document.activeElement);
        rows[event.key === "ArrowDown" ? (i + 1) % rows.length : i <= 0 ? rows.length - 1 : i - 1].focus();
      } else if (event.key === "ArrowRight" && document.activeElement?.classList.contains("has-sub")) {
        event.preventDefault();
        document.activeElement.click();
      } else if (event.key === "ArrowLeft" && panel === sub) {
        event.preventDefault();
        const owner = subOwner;
        dropSub();
        owner?.focus();
      } else if (!(event.target instanceof HTMLInputElement) && !event.metaKey && !event.ctrlKey && !event.altKey && event.key.length === 1) {
        const hit = items.find((e) => e.key && e.key.toLowerCase() === event.key.toLowerCase());
        if (hit) { event.preventDefault(); closePopover(hit.value); }
      }
    };
    const onLeave = () => closePopover(null);
    const sideScroll = $("side-scroll");
    document.addEventListener("keydown", onKey, true);
    window.addEventListener("resize", onLeave);
    window.addEventListener("blur", onLeave);
    sideScroll.addEventListener("scroll", onLeave);

    const anchorRow = anchor.closest(".row");
    anchorRow?.classList.add("menu-open");
    document.body.append(scrim, menu);
    placePopover(menu, anchor.getBoundingClientRect(), false);
    menu.focus({ preventScroll: true });
    pop = {
      nodes, anchorRow, done: resolve,
      off: () => {
        document.removeEventListener("keydown", onKey, true);
        window.removeEventListener("resize", onLeave);
        window.removeEventListener("blur", onLeave);
        sideScroll.removeEventListener("scroll", onLeave);
        clearTimeout(hoverTimer);
      },
    };
  });
}

// ------------------------------------------------------------ Seitenleiste

const isWeb = () => document.documentElement.dataset.embed === "web";
const projectOf = (id) => state.projects.find((p) => p.id === id) || null;

// Ruhezustand der Kopfzeile: leer. „HA Copilot“ steht in HA schon in der Kopfzeile von Home Assistant,
// im Web ist die Marke bereits in der Seitenleiste.
function idleTitle() {
  const project = projectOf(state.newProject);
  return project ? tr("Neuer Chat in {0}", project.name) : "";
}

// Eingabe nur mit Maus/Tastatur automatisch fokussieren. Auf dem Handy würde sonst die Tastatur aufspringen,
// ohne dass die Seite mitscrollt (Eingabefeld bliebe hinter der Tastatur), und sie verdeckt die Startkarten.
function focusInput() {
  if (window.matchMedia("(pointer: fine)").matches) $("input").focus({ preventScroll: true });
}

// Kopfzeile ohne Inhalt (Ruhezustand, kein Testmodus-Hinweis) blendet sich auf dem Handy in HA aus.
function syncTopbar() {
  syncIncognito();
  syncCrumbs();
  $("topbar").classList.toggle("empty", !$("chat-title").textContent && $("test-badge").hidden && $("incognito-top").hidden);
}

// ---------------------------------------------------------------- Pfad in der Kopfzeile
// Wie in Claude: „Projekt / Chatname ▾“. Ein Klick auf den Namen benennt um, der Pfeil öffnet die Aktionen des Chats, rechts steht „Teilen“.

function currentChat() {
  return state.view === "chat" && state.activeId ? state.chats.find((c) => c.id === state.activeId) || null : null;
}

function syncCrumbs() {
  const chat = currentChat();
  const project = chat?.project_id ? state.projects.find((p) => p.id === chat.project_id) : null;
  const crumb = $("crumb-project");
  crumb.hidden = $("crumb-sep").hidden = !project;
  if (project) { crumb.textContent = project.name; crumb.title = tr("Projekt „{0}“ öffnen", project.name); }
  $("crumb-menu").hidden = !chat;
  const title = $("chat-title");
  const editing = !!title.querySelector("input");
  title.classList.toggle("renamable", !!chat);
  if (chat && !editing) { title.tabIndex = 0; title.setAttribute("role", "button"); title.title = tr("Umbenennen"); }
  else if (!editing) { title.removeAttribute("tabindex"); title.removeAttribute("role"); title.removeAttribute("title"); }
  const share = $("share-top");
  share.hidden = !(chat && canShare() && !chat.kind);
  share.classList.toggle("on", !!chat?.shared?.length);
}

function renameInline(chat) {
  const title = $("chat-title");
  if (title.querySelector("input")) return;
  const input = node("input", "title-edit");
  const box = title.getBoundingClientRect();  // das Feld hat genau die Größe des Namens, nichts springt
  input.style.width = `${Math.ceil(Math.max(box.width, 160))}px`;
  input.style.height = `${Math.ceil(box.height)}px`;
  title.classList.add("editing");
  input.type = "text";
  input.maxLength = 120;
  input.value = chat.title;
  input.setAttribute("aria-label", tr("Name"));
  title.textContent = "";
  title.removeAttribute("role");
  title.removeAttribute("tabindex");
  title.append(input);
  input.focus();
  input.select();
  let done = false;
  const finish = async (save) => {
    if (done) return;
    done = true;
    const value = input.value.trim().slice(0, 120);
    title.classList.remove("editing");
    title.textContent = chat.title;
    syncCrumbs();
    if (!save || !value || value === chat.title) return;
    try {
      await patchChat(chat, { title: value });
      await loadAll();
      if (state.activeId === chat.id) setTitle(value);
    } catch {
      toast(tr("Umbenennen hat nicht geklappt."));
    }
  };
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") { event.preventDefault(); finish(true); }
    else if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); finish(false); }
  });
  input.addEventListener("blur", () => finish(true));
}

function initCrumbs() {
  $("chat-title").addEventListener("click", () => { const chat = currentChat(); if (chat) renameInline(chat); });
  $("chat-title").addEventListener("keydown", (event) => {
    if ((event.key === "Enter" || event.key === " ") && event.target === $("chat-title")) { event.preventDefault(); const chat = currentChat(); if (chat) renameInline(chat); }
  });
  $("crumb-menu").addEventListener("click", async () => {
    const chat = currentChat();
    if (!chat) return;
    const button = $("crumb-menu");
    button.setAttribute("aria-expanded", "true");
    try { await chatMenu(chat, button); } finally { button.setAttribute("aria-expanded", "false"); }
  });
  $("crumb-project").addEventListener("click", () => {
    const chat = currentChat();
    if (!chat?.project_id) return;
    openProject(chat.project_id).catch(() => {});
  });
  $("share-top").addEventListener("click", () => { const chat = currentChat(); if (chat) shareChat(chat).catch(() => {}); });
}

// ---------------------------------------------------------------- Inkognito-Chat
// Das Gespenster-Symbol oben rechts gibt es auf dem Startbild eines neuen Chats und in einem Inkognito-Chat. Der Chat entsteht erst
// mit der ersten Nachricht auf dem Server (Art „incognito“) und wird gelöscht, sobald man ihn verlässt, die Seite schließt oder neu lädt.

function syncIncognito() {
  const button = $("incognito-top");
  const here = state.view === "chat" && !!state.me?.incognito && (state.activeId === null || state.activeId === state.incognitoId);
  button.hidden = !here;
  button.setAttribute("aria-pressed", state.incognito ? "true" : "false");
  document.documentElement.classList.toggle("incognito", here && state.incognito);
  $("input").placeholder = composerPlaceholder();
}

function composerPlaceholder() {
  if (state.files.length) return tr("Frage zu den Dateien stellen");
  if (state.view === "project") return tr("Neuer Chat in {0}", projectOf(state.projectId)?.name || "");
  return document.documentElement.classList.contains("incognito") ? tr("Inkognito-Nachricht schreiben") : tr("Nachricht schreiben");
}

function endIncognito() {
  const id = state.incognitoId;
  state.incognitoId = null;
  state.incognito = false;
  if (state.draftKey === "incognito") { state.draftKey = null; $("input").value = ""; state.files = []; renderTray(); }
  dropDraft("incognito");
  if (id) api(`api/chats/${encodeURIComponent(id)}`, { method: "DELETE" }).catch(() => {});
  syncIncognito();
}

async function toggleIncognito() {
  if (state.activeId === null) {  // Startbild: Modus an oder aus
    state.incognito = !state.incognito;
    if (state.incognito) state.newProject = null;  // Inkognito gehört in kein Projekt
    syncDraft();
    setTitle(state.incognito ? tr("Inkognito-Chat") : idleTitle());
    showHello();
    focusInput();
    return;
  }
  if (state.activeId !== state.incognitoId) return;
  const ok = await openSheet({
    title: tr("Inkognito-Chat beenden?"),
    sub: tr("Der Chat und alles, was darin entstanden ist, wird gelöscht. Das lässt sich nicht rückgängig machen."),
    ok: tr("Beenden und löschen"),
    danger: true,
  });
  if (ok) startNew();
}

// Schließt man die Seite oder lädt sie neu, geht die Löschung noch hinaus; was dabei liegen bleibt (Handy beendet den Tab), räumt der Server nach drei Stunden auf.
window.addEventListener("pagehide", () => {
  if (!state.incognitoId) return;
  try {
    fetch(`api/chats/${encodeURIComponent(state.incognitoId)}`, { method: "DELETE", keepalive: true, credentials: "same-origin", headers: { "X-Requested-With": "ki-chat" } });
  } catch { /* der Server räumt auf */ }
});

function setTitle(text) {
  const el = $("chat-title");
  if (el.textContent === text) { syncTopbar(); return; }
  el.textContent = text;
  el.classList.remove("swap");
  void el.offsetWidth; // Animation neu starten
  el.classList.add("swap");
  syncTopbar();
}

function openMenu() { $("app").classList.add("open"); }
function closeMenu() { $("app").classList.remove("open"); }

function loadUi() {
  try {
    const stored = JSON.parse(localStorage.getItem("ki-ui") || "{}");
    if (typeof stored.projectsOpen === "boolean") ui.projectsOpen = stored.projectsOpen;
    if (Array.isArray(stored.openProjects)) ui.openProjects = new Set(stored.openProjects.filter((x) => typeof x === "string"));
  } catch { /* optional */ }
}
function saveUi() {
  try {
    localStorage.setItem("ki-ui", JSON.stringify({ projectsOpen: ui.projectsOpen, openProjects: [...ui.openProjects] }));
  } catch { /* optional */ }
}

function daysAgo(iso) {
  const then = new Date(iso);
  const start = new Date();
  start.setHours(0, 0, 0, 0);
  return Math.round((start - new Date(then.getFullYear(), then.getMonth(), then.getDate())) / 86400000);
}

function groupOf(iso) {
  const days = daysAgo(iso);
  if (days <= 0) return tr("Heute");
  if (days === 1) return tr("Gestern");
  if (days < 8) return tr("Letzte 7 Tage");
  return tr("Älter");
}

function actionButton(label, iconName, extra, handler) {
  const button = node("button", `icon-btn ${extra}`.trim());
  button.type = "button";
  button.title = label;
  button.setAttribute("aria-label", label);
  button.append(icon(iconName));
  button.addEventListener("click", (event) => { event.stopPropagation(); handler(button); });
  return button;
}

function activate(item, handler) {
  item.tabIndex = 0;
  item.addEventListener("click", handler);
  item.addEventListener("keydown", (event) => {
    if (event.target === item && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      handler();
    }
  });
}

function unreadDot() {
  const dot = node("span", "unread-dot");
  dot.setAttribute("role", "img");
  dot.setAttribute("aria-label", tr("Ungelesen"));
  dot.title = tr("Ungelesen");
  return dot;
}

// Kleiner Kreisel: In diesem Chat wird gerade geantwortet (läuft auch ohne geöffnete Ansicht weiter).
function runningMark() {
  const mark = node("span", "run-spin");
  mark.setAttribute("role", "img");
  mark.setAttribute("aria-label", tr("Antwort wird erstellt"));
  mark.title = tr("Antwort wird erstellt");
  return mark;
}

// Die KI wartet auf eine Bestätigung für eine Änderung in Home Assistant.
function askMark() {
  const mark = node("span", "ask-dot");
  mark.setAttribute("role", "img");
  mark.setAttribute("aria-label", tr("Wartet auf deine Bestätigung"));
  mark.title = tr("Wartet auf deine Bestätigung");
  return mark;
}

function chatRow(chat, meta = "") {
  const item = node("div", "row chat-item" + (chat.id === state.activeId ? " active" : "") + (chat.archived ? " archived" : ""));
  if (chat.schedule_id) {
    const mark = icon("clock");
    mark.classList.add("sched-mark");
    mark.setAttribute("role", "img");
    mark.setAttribute("aria-label", tr("Geplante Aufgabe"));
    item.append(mark);
  }
  item.append(node("span", "name", chat.title));
  if (chat.shared?.length) {
    const mark = icon("share");
    mark.classList.add("share-mark");
    mark.setAttribute("role", "img");
    mark.setAttribute("aria-label", tr("Geteilt"));
    item.append(mark);
  }
  if (meta) item.append(node("span", "meta", meta));
  if (chat.needs_approval) {
    item.classList.add("running");
    item.append(askMark());
  } else if (chat.running) {
    item.classList.add("running");
    item.append(runningMark());
  } else if (chat.unread) {
    item.classList.add("unread");
    item.append(unreadDot());
  }
  item.append(actionButton(tr("Aktionen"), "more", "more", (button) => chatMenu(chat, button)));
  activate(item, () => selectChat(chat.id));
  hoverTip(item, () => ({ title: chat.title, sub: chat.updated_at ? tr("Letzte Aktivität: {0}", ago(Date.parse(chat.updated_at) / 1000)) : "" }));
  return item;
}

// Hover-Hinweis wie in Claude: bleibt die Maus etwa eine Sekunde auf einem Eintrag, erscheint rechts daneben der volle Name
// mit dem Zeitpunkt der letzten Aktivität. Nur mit Maus (nicht am Touchscreen); jeder Klick, Scroll oder Menü schließt ihn.
const TIP_DELAY = 800;
let tipEl = null;
let tipTimer = 0;

function hideTip() {
  clearTimeout(tipTimer);
  tipTimer = 0;
  tipEl?.remove();
  tipEl = null;
}

function hoverTip(item, describe) {
  if (!window.matchMedia("(hover: hover)").matches) return;
  item.addEventListener("mouseenter", () => {
    hideTip();
    tipTimer = setTimeout(() => {
      if (pop || sheetDone || !item.isConnected) return;
      const { title, sub } = describe();
      tipEl = node("div", "hover-tip");
      tipEl.setAttribute("role", "tooltip");
      tipEl.append(node("div", "tip-title", title));
      if (sub) tipEl.append(node("div", "tip-sub", sub));
      document.body.append(tipEl);
      const rect = item.getBoundingClientRect();
      const box = tipEl.getBoundingClientRect();
      const x = Math.min(rect.right + 8, window.innerWidth - box.width - 8);
      const y = Math.max(8, Math.min(rect.top + (rect.height - box.height) / 2, window.innerHeight - box.height - 8));
      tipEl.style.left = `${Math.max(8, x)}px`;
      tipEl.style.top = `${y}px`;
    }, TIP_DELAY);
  });
  item.addEventListener("mouseleave", hideTip);
  item.addEventListener("click", hideTip);
}
document.addEventListener("scroll", hideTip, true);
document.addEventListener("keydown", hideTip, true);

// Ordner-Symbol der Projekte: geschlossen und geöffnet liegen übereinander, CSS blendet beim Öffnen weich über.
function folderIcon() {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", "icon folder");
  const shapes = [
    ["f-closed", "M3 7.5A2.5 2.5 0 0 1 5.5 5H9l2 2.2h7.5A2.5 2.5 0 0 1 21 9.7v7.8a2.5 2.5 0 0 1-2.5 2.5h-13A2.5 2.5 0 0 1 3 17.5z"],
    ["f-open", "M3 17.5V7.5A2.5 2.5 0 0 1 5.5 5H9l2 2.2h6.5A2.5 2.5 0 0 1 20 9.7V10.5"],
    ["f-open", "M3 17.7l2-6.6a1.6 1.6 0 0 1 1.5-1.1H21a1 1 0 0 1 1 1.3l-1.9 6.7a1.6 1.6 0 0 1-1.5 1.2H5a2 2 0 0 1-2-1.5z"],
  ];
  for (const [cls, d] of shapes) {
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", d);
    path.setAttribute("class", cls);
    svg.append(path);
  }
  return svg;
}

function sectionHead(label, extra = null) {
  const head = node("div", "sec-head");
  head.append(node("span", "sec-label", label));
  if (extra) head.append(extra);
  return head;
}

function renderProjects(root) {
  const toggle = node("button", "sec-toggle");
  toggle.type = "button";
  toggle.setAttribute("aria-expanded", String(ui.projectsOpen));
  toggle.append(icon("chevron"), node("span", "", tr("Projekte")));
  toggle.addEventListener("click", () => { ui.projectsOpen = !ui.projectsOpen; saveUi(); renderSide(); });
  const head = node("div", "sec-head");
  head.append(toggle, actionButton(`${tr("Neues Projekt")} (${shortcutText("P")})`, "plus", "add", createProject));
  root.append(head);
  if (!ui.projectsOpen) return;

  const body = node("div", "sec-body");
  if (state.projects.length === 0) {
    body.append(node("div", "hint", tr("Fasse zusammengehörige Chats an einem Ort zusammen.")));
  }
  const ordered = [...state.projects].sort((a, b) => Number(b.pinned) - Number(a.pinned) || a.name.localeCompare(b.name, "de"));
  for (const project of ordered) {
    const open = ui.openProjects.has(project.id);
    // markiert nur, solange in diesem Projekt kein Chat ausgewählt ist (neuer Chat im Projekt); sonst ist es der Chat
    const current = (state.view === "chat" && !state.activeId && state.newProject === project.id) || (state.view === "project" && state.projectId === project.id);
    const row = node("div", "row project-row" + (open ? " open" : "") + (current ? " current" : ""));
    const label = node("span", "name", project.name);
    if (project.instructions) { const dot = node("i", "dot"); dot.title = tr("Projektanweisungen aktiv"); label.append(dot); }
    if (project.knowledge) { const dot = node("i", "dot know"); dot.title = tr("{0} Kontextdateien", project.knowledge); label.append(dot); }
    row.append(folderIcon(), label);
    if (project.pinned) { const pin = icon("pin"); pin.classList.add("pin"); row.append(pin); }
    if (!open && state.chats.some((c) => c.project_id === project.id && c.running)) row.append(runningMark());
    else if (!open && state.chats.some((c) => c.project_id === project.id && c.unread)) row.append(unreadDot());
    row.append(
      actionButton(tr("Neuer Chat im Projekt"), "plus", "more", () => startNew(project.id)),
      actionButton(tr("Aktionen"), "more", "more", (button) => projectMenu(project, button)),
    );
    row.setAttribute("aria-expanded", String(open));
    // Wie bei Claude: Ein Klick öffnet die Projektansicht (und klappt das Projekt auf). Ist sie schon offen, klappt der nächste Klick das Projekt zu und wieder auf.
    activate(row, () => {
      if (state.view === "project" && state.projectId === project.id) {
        if (open) ui.openProjects.delete(project.id); else ui.openProjects.add(project.id);
        saveUi();
        renderSide();
        return;
      }
      openProject(project.id).catch(() => {});
    });
    body.append(row);
    if (!open) continue;
    const kids = node("div", "project-children");
    const inside = state.chats.filter((c) => c.project_id === project.id && !c.pinned && !c.archived);
    for (const chat of inside) kids.append(chatRow(chat));
    if (inside.length === 0) kids.append(node("div", "hint", tr("Noch keine Chats.")));
    body.append(kids);
  }
  root.append(body);
}

function renderChats(root) {
  const loose = state.chats.filter((c) => !c.project_id && !c.pinned && !c.archived);
  const shown = loose.slice(0, SIDE_CHATS);

  root.append(sectionHead(tr("Chats")));
  const body = node("div", "sec-body");
  let current = null;
  for (const chat of shown) {
    const group = groupOf(chat.updated_at);
    if (group !== current) {
      current = group;
      body.append(node("div", "group-label", group));
    }
    body.append(chatRow(chat));
  }
  if (shown.length === 0) body.append(node("div", "hint", tr("Noch keine Chats.")));
  if (state.chats.length) {
    const more = node("button", "show-all", tr("Alle Chats"));
    more.type = "button";
    more.addEventListener("click", () => { openAllChats().catch(() => {}); });
    body.append(more);
  }
  root.append(body);
}

function renderSide() {
  const root = $("side-scroll");
  const scroll = root.scrollTop;
  root.replaceChildren();

  const pinned = state.chats.filter((c) => c.pinned);
  if (pinned.length) {
    root.append(sectionHead(tr("Angepinnt")));
    const body = node("div", "sec-body");
    for (const chat of pinned) body.append(chatRow(chat, projectOf(chat.project_id)?.name || ""));
    root.append(body);
  }
  renderProjects(root);
  renderChats(root);
  root.scrollTop = scroll;
}

async function loadAll() {
  const [chats, projects] = await Promise.all([api("api/chats"), api("api/projects")]);
  state.chats = chats;
  state.projects = projects;
  renderSide();
  syncBadge();
  syncCrumbs();
  syncSharedNav();
  if (state.view === "allchats") allChatsDraw?.();
  if (state.view === "project") projectDraw?.();
}

// „Geteilt“ steht in der Seitenleiste immer, solange das Teilen erlaubt ist (leer zeigt die Seite einen Hinweis).
function syncSharedNav() {
  const button = $("nav-shared");
  if (button) button.hidden = !canShare();
}

// Ein Zeichen vor dem Namen im Tab-Titel, auch wenn der Tab im Hintergrund liegt: Gelb = eine Rückfrage wartet, Punkt = ungelesen.
function syncBadge(chats = state.chats) {
  const base = state.me?.app_name || "HA Copilot";
  const asking = chats.some((c) => c.needs_approval) || !!state.streaming?.cards?.size; // cards: auch im Inkognito-Chat
  document.title = (asking ? "🟡 " : chats.some((c) => c.unread) ? "● " : "") + base;
}

// Eine Rückfrage in der laufenden Antwort ist aufgegangen oder beantwortet: Seitenleiste und Tab-Titel sofort nachziehen.
function noteAsk(run) {
  const chat = state.chats.find((c) => c.id === run.chatId);
  if (chat && !!chat.needs_approval !== !!run.cards.size) {
    chat.needs_approval = !!run.cards.size;
    renderSide();
  }
  syncBadge();
}

// Tab im Hintergrund: Solange eine Antwort entsteht, alle 10 Sekunden nur für den Tab-Titel nachsehen (Rückfrage, fertig).
// Läuft nichts mehr, wird nicht weiter gefragt, damit ein liegengebliebener Tab die Anmeldung nicht endlos verlängert.
const tabWatch = { at: 0, busy: null };
async function watchTab() {
  const busy = tabWatch.busy ?? (!!state.streaming || Object.keys(live).length > 0 || state.chats.some((c) => c.running));
  if (!busy || Date.now() - tabWatch.at < 10000) return;
  tabWatch.at = Date.now();
  try {
    const chats = await api("api/chats");
    if (!document.hidden) return; // inzwischen wieder sichtbar: dann lädt die Oberfläche selbst
    tabWatch.busy = chats.some((c) => c.running);
    syncBadge(chats);
  } catch { /* nächster Durchlauf */ }
}

// Chat gilt als gelesen, sobald er angezeigt wurde (lokal sofort, dann auf dem Server; bei Fehler zurück).
async function markRead(chatId) {
  const chat = state.chats.find((c) => c.id === chatId);
  if (!chat || !chat.unread) return;
  chat.unread = false;
  renderSide();
  syncBadge();
  try {
    await patchChat(chat, { unread: false });
  } catch {
    chat.unread = true;
    renderSide();
    syncBadge();
  }
}

async function setUnread(chat, unread) {
  // Der gerade offene Chat bleibt ungelesen markiert, bis man ihn erneut öffnet.
  if (unread && chat.id === state.activeId) state.heldUnread = chat.id;
  else if (state.heldUnread === chat.id) state.heldUnread = null;
  await changeChat(chat, { unread }, tr("Markieren hat nicht geklappt."));
}

// Zurück im Fenster oder alle 45 Sekunden: Liste neu laden (Antworten von anderen Geräten) und den offenen Chat als gelesen werten.
async function refreshWhenSeen() {
  if (document.hidden || state.streaming || sheetDone || pop || !state.me) return;
  refreshLimits().catch(() => {});
  if (state.view === "schedules") loadSchedules().catch(() => {});
  try { await loadAll(); } catch { return; }
  const active = state.chats.find((c) => c.id === state.activeId);
  if (!active) return;
  if (active.updated_at !== state.shownAt) {
    try {
      renderMessages(await api(`api/chats/${encodeURIComponent(active.id)}/messages`));
      state.shownAt = active.updated_at;
    } catch { return; }
  }
  if (state.heldUnread !== active.id) await markRead(active.id);
}

// Offener Chat bleibt nach dem Neuladen derselbe (nur in diesem Tab).
function rememberActive() {
  if (state.incognitoId && state.activeId !== state.incognitoId) endIncognito();  // den Inkognito-Chat verlassen: er wird gelöscht
  try {
    if (state.activeId && state.activeId !== state.incognitoId) sessionStorage.setItem("ki-active", state.activeId);
    else sessionStorage.removeItem("ki-active");
  } catch { /* optional */ }
  syncPresence();
}

// Anwesenheit: Der Server erfährt, welchen Chat dieses Gerät gerade zeigt (sichtbarer Tab). Nur so kann er Meldungen
// aufs Handy auf ungelesene Antworten beschränken: Ist der Chat auf irgendeinem Gerät offen, bleibt es still.
const presence = { client: "", sent: undefined, at: 0 };

function presenceClient() {
  if (presence.client) return presence.client;
  let id = "";
  try { id = sessionStorage.getItem("ki-client") || ""; } catch { /* optional */ }
  if (!id) {
    id = ((window.crypto?.randomUUID?.() || `${Math.random()}${Date.now()}`)).replace(/[^A-Za-z0-9_-]/g, "").slice(0, 36);
    try { sessionStorage.setItem("ki-client", id); } catch { /* optional */ }
  }
  presence.client = id;
  return id;
}

function syncPresence() {
  if (!state.me) return;
  // Im Chat: dessen Kennung. Auf jeder anderen Seite (zum Beispiel „Server“): „view:<Seite>“, damit der Server weiß, dass die Person da ist.
  const target = document.hidden ? null : (state.view === "chat" ? state.activeId || "view:chat" : `view:${state.view}`);
  const stale = Date.now() - presence.at > 20000;
  if (target === presence.sent && !(target && stale)) return;
  presence.sent = target;
  presence.at = Date.now();
  api("api/presence", { method: "POST", body: JSON.stringify({ client: presenceClient(), chat_id: target }), keepalive: true }).catch(() => {});
}

function rememberedActive() {
  try { return sessionStorage.getItem("ki-active"); } catch { return null; }
}

// Solange irgendwo eine Antwort entsteht (auch in einem anderen Chat oder auf einem anderen Gerät): alle 3 Sekunden nachsehen.
// So erscheinen fertige Antworten als ungelesen, und ein offener Chat hängt sich wieder an, falls er den Faden verloren hat.
let polling = false;
// Läufe und offene Rückfragen aller Geräte: die Oberfläche hängt sich an, meldet Rückfragen in anderen Chats und öffnet sie beim Zurückkommen.
let live = {}; // Chat → Nummer der offenen Rückfrage (0 = läuft ohne Rückfrage)
let liveMarks = "{}";
const seenAsks = new Set(); // „Chat:Nummer“, die schon offen waren: kein zweites automatisches Öffnen

async function loadRunning() {
  live = await api("api/running");
  const marks = JSON.stringify(Object.keys(live).sort().map((id) => [id, live[id]]));
  const changed = marks !== liveMarks;
  liveMarks = marks;
  return changed;
}

const waitingChats = () => state.chats.filter((c) => live[c.id]);

function showWaiting() {
  if (state.view === "chat" && state.activeId && live[state.activeId]) seenAsks.add(`${state.activeId}:${live[state.activeId]}`);
  let box = $("ask-elsewhere");
  if (!box) {
    box = node("div", "notices");
    box.id = "ask-elsewhere";
    $("dock").prepend(box);
  }
  box.replaceChildren(...waitingChats().filter((c) => !(state.view === "chat" && c.id === state.activeId)).slice(0, 3).map((chat) => {
    const row = node("div", "notice warn");
    row.append(node("span", "notice-text", tr("„{0}“ wartet auf deine Antwort.", chat.title)));
    const go = node("button", "notice-btn", tr("Ansehen"));
    go.type = "button";
    go.addEventListener("click", () => { selectChat(chat.id).catch(() => {}); });
    row.append(go);
    return row;
  }));
  box.hidden = box.children.length === 0;
  syncDock();
}

// Nach dem Start oder beim Zurückkommen (etwa über die Handy-Meldung): in den Chat mit der neuen Rückfrage springen.
async function openWaiting(wanted = "") {
  const chat = state.chats.find((c) => c.id === wanted) || waitingChats().find((c) => !seenAsks.has(`${c.id}:${live[c.id]}`));
  if (!chat || sheetDone || pop) return false;
  if (chat.id !== state.activeId || state.view !== "chat") await selectChat(chat.id);
  return true;
}

// Start über die Handy-Meldung: ?chat=… öffnet genau diesen Chat, sonst der, in dem gerade eine Rückfrage wartet.
async function openFromNotification() {
  const params = new URLSearchParams(location.search);
  const wanted = params.get("chat") || "";
  if (wanted) {
    params.delete("chat");
    const rest = params.toString();
    history.replaceState(null, "", location.pathname + (rest ? `?${rest}` : "") + location.hash);
  }
  const view = params.get("view") || "";
  if (view) {
    params.delete("view");
    const rest = params.toString();
    history.replaceState(null, "", location.pathname + (rest ? `?${rest}` : "") + location.hash);
  }
  await loadRunning();
  if (view === "house" && state.me.house) { await openHouse(); return; } // Meldung zum Haus-Check
  await openWaiting(wanted);
}

async function returnToWaiting() {
  if (document.hidden || !state.me) return;
  try {
    if (await loadRunning()) await loadAll();
    if (!(state.view === "chat" && live[state.activeId])) await openWaiting();
    showWaiting();
  } catch { /* nächster Durchlauf */ }
}

async function pollRunning() {
  if (!state.me) return;
  if (document.hidden) watchTab(); // auch bei offenem Menü oder Fenster: ändert nur den Titel
  else { tabWatch.busy = null; tabWatch.at = 0; }
  if (polling || sheetDone || pop) return;
  if (state.view === "schedules" && state.schedules.some((t) => t.running)) loadSchedules().catch(() => {});
  if (document.hidden) return;
  polling = true;
  try {
    const before = new Set(state.chats.filter((c) => c.running).map((c) => c.id));
    if (await loadRunning() || before.size) await loadAll();
    showWaiting();
    const now = state.chats.find((c) => c.id === state.activeId);
    if (!now || state.streaming || state.view !== "chat") return;
    if (now.running) attachRun(now.id).catch(() => {});
    else if (before.has(now.id)) await reloadActive(now.id); // in der Zwischenzeit fertig geworden
  } catch { /* nächster Durchlauf */ } finally { polling = false; }
}

// ------------------------------------------------- Aktionen für Chats und Projekte

async function patchChat(chat, body) {
  await api(`api/chats/${encodeURIComponent(chat.id)}`, { method: "PATCH", body: JSON.stringify(body) });
}

async function chatMenu(chat, anchor) {
  const unread = {
    value: "unread",
    icon: chat.unread ? "eye" : "eyeOff",
    label: chat.unread ? tr("Als gelesen markieren") : tr("Als ungelesen markieren"),
    key: "U",
  };
  const pin = { value: "pin", icon: "pin", label: chat.pinned ? tr("Lösen") : tr("Anpinnen"), key: "P" };
  const rename = { value: "rename", icon: "edit", label: tr("Umbenennen"), key: "R" };
  const archive = { value: "archive", icon: "archive", label: chat.archived ? tr("Aus dem Archiv holen") : tr("Archivieren"), key: "A" };
  const exportMd = { value: "export", icon: "download", label: tr("Als Markdown exportieren") };
  const share = canShare() && !chat.kind ? [{ value: "share", icon: "share", label: tr("Teilen …") }] : [];
  const remove = { value: "delete", icon: "trash", label: tr("Löschen"), danger: true, key: "D" };
  let choice;
  if (anchor && wideScreen()) {
    const projects = [
      { value: "move:__new", icon: "plus", label: tr("Neues Projekt"), sticky: true },
      { divider: true },
      ...state.projects.map((p) => ({ value: `move:${p.id}`, label: p.name, active: p.id === chat.project_id })),
    ];
    choice = await openPopover(anchor, [
      unread,
      { divider: true },
      ...(chat.archived ? [] : [pin]),
      rename,
      { icon: "stack", label: tr("Projekt wechseln"), submenu: projects, search: tr("Projekt suchen") },
      ...(chat.project_id ? [{ value: "unproject", icon: "folderX", label: tr("Aus Projekt entfernen") }] : []),
      exportMd,
      ...share,
      { divider: true },
      archive,
      remove,
    ]);
  } else {
    choice = await openSheet({
      title: chat.title,
      items: [
        unread, ...(chat.archived ? [] : [pin]), rename,
        { value: "move", icon: "folder", label: chat.project_id ? tr("Projekt ändern") : tr("In Projekt verschieben") },
        exportMd,
        ...share,
        archive,
        remove,
      ],
    });
  }
  if (choice === "unread") await setUnread(chat, !chat.unread);
  else if (choice === "pin") await changeChat(chat, { pinned: !chat.pinned }, tr("Anpinnen hat nicht geklappt."));
  else if (choice === "rename") await renameChat(chat);
  else if (choice === "archive") await archiveChats([chat], !chat.archived);
  else if (choice === "move") await moveChat(chat);
  else if (choice === "unproject") await moveChatTo(chat, "");
  else if (choice === "export") await exportChat(chat);
  else if (choice === "share") await shareChat(chat);
  else if (typeof choice === "string" && choice.startsWith("move:")) await moveChatTo(chat, choice.slice(5));
  else if (choice === "delete") await deleteChat(chat);
}

// Ins Archiv legen oder zurückholen (ein Chat oder mehrere). Archivierte Chats stehen nicht mehr in den Listen,
// bleiben aber unter „Alle Chats“, im Projekt („Archiviert (n)“) und in der Suche. Wer wieder hineinschreibt, holt sie zurück.
async function archiveChats(chats, archived) {
  let failed = 0;
  for (const chat of chats) {
    try { await patchChat(chat, { archived }); } catch { failed += 1; }
  }
  await loadAll();
  allChatsDraw?.();
  if (failed) toast(tr("Das hat nicht bei allen Chats geklappt."));
  else if (chats.length === 1) toast(archived ? tr("Chat archiviert.") : tr("Chat aus dem Archiv geholt."));
  else toast(archived ? tr("{0} Chats archiviert.", chats.length) : tr("{0} Chats aus dem Archiv geholt.", chats.length));
  return failed === 0;
}

// „Alle Chats“: eine eigene Seite mit Reitern Aktiv / Geteilt / Archiviert, Suche und Mehrfachauswahl.
const allChats = { tab: "active", query: "", selecting: false, chosen: new Set(), armed: false, hits: new Map(), incoming: null, seq: 0, timer: 0 };
let allChatsDraw = null;

async function openAllChats(tab = "active") {
  if (!state.me) return;
  setView("allchats");
  rememberDetail(tab);
  detachRun();
  releaseRecent();
  state.activeId = null;
  rememberActive();
  state.newProject = null;
  state.heldUnread = null;
  Object.assign(allChats, { tab, query: "", selecting: false, chosen: new Set(), armed: false, hits: new Map(), incoming: null });
  renderSide();
  closeMenu();
  setTitle(tr("Alle Chats"));
  buildAllChats();
  $("allchats").scrollTop = 0;
}

// Kurz wie bei Claude: „Vor 18 Stunden“, „Vorgestern“, „5. Okt.“
function listWhen(iso, now = new Date()) {
  const then = new Date(iso);
  if (Number.isNaN(then.getTime())) return "";
  const mins = Math.max(0, Math.round((now - then) / 60000));
  if (mins < 1) return tr("Gerade eben");
  if (mins < 60) return tr("Vor {0} Min.", mins);
  if (mins < 1440) return trn(Math.round(mins / 60), "Vor 1 Stunde", "Vor {0} Stunden");
  const days = Math.floor(mins / 1440);
  if (days === 1) return tr("Gestern");
  if (days === 2) return tr("Vorgestern");
  if (days < 7) return tr("Vor {0} Tagen", days);
  const opts = then.getFullYear() === now.getFullYear() ? { day: "numeric", month: "short" } : { day: "numeric", month: "short", year: "numeric" };
  try { return then.toLocaleDateString(kiLocale, opts); } catch { return ""; }
}

// Eine Zeile der kompakten Chatliste (Alle Chats, Projekt): Titel links, Datum rechts, beim Darüberfahren „…“ mit dem Menü des Chats.
function chatListItem(chat, { selecting = false, chosen = false, project = "", snippet = "", onOpen } = {}) {
  const item = node("div", "clist-item" + (chosen ? " chosen" : "") + (chat.archived ? " archived" : ""));
  const open = node("button", "clist-open");
  open.type = "button";
  if (selecting) {
    const box = node("span", "allchats-check" + (chosen ? " on" : ""));
    if (chosen) box.append(icon("check"));
    open.append(box);
  }
  const text = node("span", "clist-text");
  const line = node("span", "clist-line");
  if (chat.schedule_id) {
    const mark = icon("clock");
    mark.classList.add("sched-mark");
    mark.setAttribute("role", "img");
    mark.setAttribute("aria-label", tr("Geplante Aufgabe"));
    line.append(mark);
  }
  line.append(node("span", "clist-title", chat.title));
  if (chat.shared?.length) {
    const mark = icon("share");
    mark.classList.add("share-mark");
    mark.setAttribute("role", "img");
    mark.setAttribute("aria-label", tr("Geteilt"));
    line.append(mark);
  }
  if (chat.needs_approval) line.append(askMark());
  else if (chat.running) line.append(runningMark());
  else if (chat.unread) line.append(unreadDot());
  text.append(line);
  if (snippet) text.append(node("span", "clist-snippet", snippet));
  open.append(text);
  if (project) open.append(node("span", "clist-project", project));
  if (chat.updated_at) open.append(node("span", "clist-when", listWhen(chat.updated_at)));
  open.addEventListener("click", () => onOpen(chat));
  item.append(open);
  if (!selecting) item.append(actionButton(tr("Aktionen"), "more", "clist-more", (button) => chatMenu(chat, button)));
  return item;
}

function buildAllChats() {
  const wrap = $("allchats-wrap");
  wrap.replaceChildren();
  const view = allChats;

  skillHead(wrap, tr("Alle Chats"), "");

  const tabs = node("div", "clist-tabs");
  tabs.setAttribute("role", "tablist");
  const tabButtons = new Map();
  for (const [id, label] of [["active", tr("Aktiv")], ["shared", tr("Geteilt")], ["archived", tr("Archiviert")]]) {
    if (id === "shared" && !canShare()) continue;
    const button = node("button", "clist-tab", label);
    button.type = "button";
    button.setAttribute("role", "tab");
    button.addEventListener("click", () => {
      view.tab = id;
      rememberDetail(id);
      view.selecting = false;
      view.chosen.clear();
      view.armed = false;
      draw();
      if (id === "shared" && view.incoming === null) loadIncoming();
    });
    tabButtons.set(id, button);
    tabs.append(button);
  }

  // Rechts: Suche (ein Symbol, das sich zum Feld öffnet), Auswählen, Neuer Chat
  const search = node("input", "field clist-search-input");
  search.type = "search";
  search.placeholder = tr("Chats suchen");
  search.setAttribute("aria-label", tr("Chats suchen"));
  search.autocomplete = "off";
  const searchBox = node("div", "clist-search");
  const searchOpen = actionButton(tr("Chats suchen"), "search", "clist-iconbtn", () => { searchBox.classList.add("open"); search.focus(); });
  searchBox.append(searchOpen, search);
  const pick = node("button", "pill ghost clist-pick", tr("Auswählen"));
  pick.type = "button";
  const fresh = node("button", "pill primary clist-new");
  fresh.type = "button";
  fresh.append(node("span", "", tr("Neuer Chat")));
  fresh.addEventListener("click", () => startNew());
  const tools = node("div", "clist-tools");
  tools.append(searchBox, pick, fresh);

  const bar = node("div", "clist-bar");
  bar.append(tabs, tools);
  const list = node("div", "clist-list");
  const foot = node("div", "allchats-foot");
  wrap.append(bar, list, foot);

  const loadIncoming = async () => {
    try { view.incoming = await api("api/shared"); } catch { view.incoming = []; }
    draw();
  };

  const rowsFor = () => {
    const match = (c) => !view.query || wordsMatch(view.query, c.title) || view.hits.has(c.id);
    const chats = state.chats.filter((c) => (view.tab === "archived" ? c.archived : view.tab === "shared" ? c.shared?.length : !c.archived)).filter(match);
    return chats.map((c) => {
      const found = view.hits.get(c.id);
      return {
        chat: c,
        project: c.project_id ? state.projects.find((p) => p.id === c.project_id)?.name || "" : "",
        snippet: found && !wordsMatch(view.query, c.title) ? found.snippet : "",
      };
    });
  };

  const empty = (iconName, text) => {
    const box = node("div", "shared-empty");
    box.append(icon(iconName), node("p", "", text));
    return box;
  };

  const draw = () => {
    if (state.view !== "allchats") return;
    for (const [id, button] of tabButtons) button.setAttribute("aria-selected", String(id === view.tab));
    const shared = view.tab === "shared";
    pick.hidden = shared;
    pick.textContent = view.selecting ? tr("Fertig") : tr("Auswählen");
    searchBox.classList.toggle("open", searchBox.classList.contains("open") || !!view.query);
    const nodes = [];
    for (const { chat, project, snippet } of rowsFor()) {
      nodes.push(chatListItem(chat, {
        selecting: view.selecting,
        chosen: view.chosen.has(chat.id),
        project,
        snippet,
        onOpen: () => {
          if (view.selecting) {
            if (view.chosen.has(chat.id)) view.chosen.delete(chat.id); else view.chosen.add(chat.id);
            view.armed = false;
            draw();
          } else selectChat(chat.id);
        },
      }));
    }
    if (shared) {
      for (const c of view.incoming || []) {
        if (view.query && !wordsMatch(view.query, c.title)) continue;
        const item = node("div", "clist-item");
        const open = node("button", "clist-open");
        open.type = "button";
        const text = node("span", "clist-text");
        const line = node("span", "clist-line");
        line.append(node("span", "clist-title", c.title));
        text.append(line, node("span", "clist-snippet", tr("Von {0} · Stand {1}", c.owner, exactTime(c.taken_at))));
        open.append(text);
        open.addEventListener("click", () => { openSharedChat(c.id).catch(() => {}); });
        item.append(open);
        nodes.push(item);
      }
    }
    if (!nodes.length) {
      nodes.push(view.query ? empty("search", tr("Nichts gefunden."))
        : view.tab === "archived" ? empty("archive", tr("Das Archiv ist leer."))
        : shared ? empty("share", tr("Es ist nichts geteilt."))
        : empty("chat", tr("Noch keine Chats.")));
    }
    list.replaceChildren(...nodes);

    foot.hidden = !view.selecting;
    foot.replaceChildren();
    if (!view.selecting) return;
    const count = view.chosen.size;
    foot.append(node("span", "allchats-count", tr("{0} ausgewählt", count)));
    const chosen = () => state.chats.filter((c) => view.chosen.has(c.id));
    const moveBtn = node("button", "pill", view.tab === "archived" ? tr("Zurückholen") : tr("Archivieren"));
    moveBtn.type = "button";
    moveBtn.disabled = count === 0;
    moveBtn.addEventListener("click", async () => {
      await archiveChats(chosen(), view.tab !== "archived");
      view.chosen.clear();
      draw();
    });
    const del = node("button", "pill danger" + (view.armed ? " armed" : ""), view.armed ? tr("Wirklich löschen?") : tr("Löschen"));
    del.type = "button";
    del.disabled = count === 0;
    del.addEventListener("click", async () => {
      if (!view.armed) { view.armed = true; draw(); return; }
      const gone = chosen();
      let failed = 0;
      for (const chat of gone) {
        try { await api(`api/chats/${encodeURIComponent(chat.id)}`, { method: "DELETE" }); } catch { failed += 1; }
      }
      view.chosen.clear();
      view.armed = false;
      await loadAll();
      toast(failed ? tr("Das hat nicht bei allen Chats geklappt.") : tr("{0} Chats gelöscht.", gone.length));
      draw();
    });
    foot.append(moveBtn, del);
  };

  pick.addEventListener("click", () => {
    view.selecting = !view.selecting;
    view.chosen.clear();
    view.armed = false;
    draw();
  });
  search.addEventListener("blur", () => { if (!search.value) searchBox.classList.remove("open"); });
  search.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    event.stopPropagation();
    search.value = "";
    search.dispatchEvent(new Event("input"));
    searchBox.classList.remove("open");
    search.blur();
  });
  search.addEventListener("input", () => {
    view.query = search.value.trim();
    draw();
    clearTimeout(view.timer);
    if (view.query.length < 2) { view.hits = new Map(); return; }
    const mine = ++view.seq;
    view.timer = setTimeout(async () => {
      try {
        const hits = await api(`api/search?q=${encodeURIComponent(view.query)}`);
        if (mine !== view.seq) return;
        view.hits = new Map(hits.map((h) => [h.chat_id, h]));
        draw();
      } catch { /* die Titelsuche bleibt */ }
    }, 250);
  });
  allChatsDraw = draw;
  draw();
  if (view.tab === "shared") loadIncoming();
}

// ------------------------------------------------------------- Projektansicht
// Ein Klick auf ein Projekt in der Seitenleiste öffnet diese Seite: Eingabe für einen neuen Chat im Projekt, die Chats des Projekts
// und rechts Anweisungen, Kontext und Gedächtnis. Ein weiterer Klick auf das Projekt klappt es in der Seitenleiste zu und wieder auf.
let projectDraw = null;
const projectUi = { archived: false, more: false };
const PROJECT_CHATS = 12;

async function openProject(id) {
  if (!state.me || !projectOf(id)) return;
  closeArtifact();
  setView("project");
  rememberDetail(id);
  detachRun();
  releaseRecent();
  state.activeId = null;
  rememberActive();
  state.newProject = null;
  state.heldUnread = null;
  state.projectId = id;
  syncDraft();
  useChatModel(null);
  Object.assign(projectUi, { archived: false, more: false });
  ui.projectsOpen = true;
  ui.openProjects.add(id);
  saveUi();
  renderSide();
  closeMenu();
  buildProject();
  $("project").scrollTop = 0;
}

function buildProject() {
  const wrap = $("project-wrap");
  dockComposer(null); // das Eingabefeld erst heraus nehmen, sonst verschwindet es mit dem alten Inhalt
  wrap.replaceChildren();
  const id = state.projectId;

  const head = node("div", "skills-top project-head");
  const heading = node("div", "");
  const title = node("h2", "", "");
  title.tabIndex = -1;
  // Die Beschreibung steht unter dem Titel; ein Klick darauf bearbeitet sie.
  const desc = node("button", "project-desc");
  desc.type = "button";
  desc.addEventListener("click", async () => {
    const project = projectOf(id);
    if (!project) return;
    try { if (await editProjectDescription(project)) await loadAll(); } catch { toast(tr("Das hat nicht geklappt.")); }
  });
  heading.append(title, desc);
  const buttons = node("div", "skills-buttons");
  buttons.append(actionButton(tr("Aktionen"), "more", "clist-iconbtn", (button) => { const project = projectOf(id); if (project) projectMenu(project, button); }));
  head.append(heading, buttons);

  const main = node("div", "project-main");
  const listHead = node("div", "project-list-head");
  const list = node("div", "clist-list");
  const more = node("div", "project-more");
  // Das echte Eingabefeld (Büroklammer, Sprache, Modellauswahl) steht oben; Senden startet einen neuen Chat im Projekt.
  main.append(listHead, list, more);
  dockComposer(main);
  const side = node("aside", "project-side");
  side.setAttribute("aria-label", tr("Einstellungen des Projekts"));
  const cols = node("div", "project-cols");
  cols.append(main, side);
  wrap.append(head, cols);

  const sideRow = (iconName, label, meta, actionLabel, onAction, preview = "") => {
    const row = node("div", "project-side-row");
    row.append(icon(iconName));
    const body = node("div", "project-side-text");
    const line = node("div", "project-side-line");
    line.append(node("b", "", label));
    if (meta) line.append(node("span", "project-side-meta", meta));
    body.append(line);
    if (preview) body.append(node("span", "project-side-preview", preview));
    const action = node("button", "project-side-action", actionLabel);
    action.type = "button";
    action.addEventListener("click", async () => {
      try { await onAction(); } catch { toast(tr("Das hat nicht geklappt.")); }
    });
    row.append(body, action);
    return row;
  };

  const drawSide = (project) => {
    const rows = [
      sideRow("note", tr("Anweisungen"), "", project.instructions ? tr("Bearbeiten") : tr("Festlegen"), async () => {
        if (await editProjectInstructions(project)) await loadAll();
      }, project.instructions || ""),
      sideRow("stack", tr("Kontext"), project.knowledge ? trn(project.knowledge, "1 Datei", "{0} Dateien") : "", project.knowledge ? tr("Verwalten") : tr("Hinzufügen"), async () => {
        await openKnowledge(project);
        await loadAll().catch(() => {});
      }),
    ];
    if (state.me?.memory) rows.push(sideRow("memory", tr("Gedächtnis"), "", tr("Ansehen"), () => openMemory(project.id)));
    side.replaceChildren(...rows);
  };

  const drawList = (project) => {
    const mine = state.chats.filter((c) => c.project_id === project.id).sort((a, b) => Date.parse(b.updated_at || 0) - Date.parse(a.updated_at || 0));
    const archived = mine.filter((c) => c.archived);
    if (!archived.length) projectUi.archived = false;
    const chats = projectUi.archived ? archived : mine.filter((c) => !c.archived);

    const label = node("h3", "project-list-title", projectUi.archived ? tr("Archivierte Chats") : tr("Chats"));
    listHead.replaceChildren(label);
    if (archived.length) {
      const toggle = node("button", "project-list-toggle", projectUi.archived ? tr("Zurück zu den Chats") : tr("Archiviert ({0})", archived.length));
      toggle.type = "button";
      toggle.addEventListener("click", () => { projectUi.archived = !projectUi.archived; projectUi.more = false; drawList(project); });
      listHead.append(toggle);
    }

    const shown = projectUi.more ? chats : chats.slice(0, PROJECT_CHATS);
    const rows = shown.map((chat) => chatListItem(chat, { onOpen: () => selectChat(chat.id) }));
    if (!rows.length) {
      const box = node("div", "shared-empty");
      box.append(icon("chat"), node("p", "", tr("Noch keine Chats in diesem Projekt.")));
      rows.push(box);
    }
    list.replaceChildren(...rows);
    more.replaceChildren();
    if (chats.length > shown.length) {
      const all = node("button", "pill ghost small", tr("Alle {0} anzeigen", chats.length));
      all.type = "button";
      all.addEventListener("click", () => { projectUi.more = true; drawList(project); });
      more.append(all);
    }
  };

  const draw = () => {
    if (state.view !== "project") return;
    const project = projectOf(id);
    if (!project) { startNew(); return; }
    title.textContent = project.name;
    desc.textContent = project.description || tr("Beschreibung hinzufügen");
    desc.classList.toggle("empty", !project.description);
    setTitle(project.name);
    $("input").placeholder = composerPlaceholder();
    drawSide(project);
    drawList(project);
  };
  projectDraw = draw;
  draw();
}

async function changeChat(chat, body, failure) {
  try {
    await patchChat(chat, body);
    await loadAll();
  } catch {
    toast(failure);
  }
}

async function moveChat(chat) {
  const items = [
    { value: "", icon: "chat", label: tr("Kein Projekt"), active: !chat.project_id },
    ...state.projects.map((p) => ({ value: p.id, icon: "folder", label: p.name, active: p.id === chat.project_id })),
    { value: "__new", icon: "plus", label: tr("Neues Projekt …") },
  ];
  const target = await openSheet({ title: tr("In Projekt verschieben"), sub: chat.title, items });
  if (target === null) return;
  await moveChatTo(chat, target);
}

async function moveChatTo(chat, target) {
  if (target === "__new") {
    const project = await createProject();
    if (!project) return;
    target = project.id;
  }
  if ((target || null) === chat.project_id) return;
  let take = null;
  if (chat.project_id && target) {  // Notizen und Gedächtnis, die die KI in diesem Chat angelegt hat: mitnehmen?
    take = await askTakeContext(chat);
    if (take === undefined) return;
  }
  if (target) { ui.openProjects.add(target); ui.projectsOpen = true; saveUi(); }
  await changeChat(chat, { project_id: target || null, ...(take ? { take_context: take } : {}) }, tr("Verschieben hat nicht geklappt."));
}

// Gibt "move", "copy" oder null (nicht mitnehmen) zurück; undefined, wenn die Person das Verschieben abbricht. Ohne eigene Einträge des Chats wird nicht gefragt.
async function askTakeContext(chat) {
  let found = null;
  try { found = await api(`api/chats/${encodeURIComponent(chat.id)}/context`); } catch { return null; }
  const parts = [];
  if (found?.notes?.length) parts.push(tr("Notizen: {0}", found.notes.length));
  if (found?.memories?.length) parts.push(tr("Gedächtnis: {0}", found.memories.length));
  if (!parts.length) return null;
  const choice = await openSheet({
    title: tr("Notizen und Gedächtnis mitnehmen?"),
    sub: tr("Aus diesem Chat stammen: {0}", parts.join(" · ")),
    items: [
      { value: "move", icon: "folder", label: tr("Mitnehmen (ins neue Projekt verschieben)") },
      { value: "copy", icon: "copy", label: tr("Kopieren (bleiben auch im alten Projekt)") },
      { value: "none", icon: "chat", label: tr("Nicht mitnehmen") },
    ],
  });
  if (choice === null) return undefined;
  return choice === "none" ? null : choice;
}

// „Projekt erstellen“: Name, kurze Beschreibung und, wenn man möchte, gleich Dateien als Kontext (wie bei Claude). Gibt das neue Projekt zurück oder ``null``.
async function createProject() {
  const picked = [];
  let created = null;
  const name = node("input", "field");
  name.maxLength = 80;
  name.placeholder = tr("Name des Projekts");
  const about = node("textarea", "field area");
  about.rows = 3;
  about.maxLength = 300;
  about.placeholder = tr("z. B. Alles rund um meine Heizung und die Automationen im Keller.");
  name.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); $("sheet-ok").click(); } });
  const status = node("p", "mem-hint know-status");
  status.setAttribute("role", "status");
  const list = node("div", "know-list");
  const picker = node("input");
  picker.type = "file";
  picker.multiple = true;
  picker.accept = KNOWLEDGE_ACCEPT;
  picker.hidden = true;
  const add = node("button", "pill ghost know-add");
  add.type = "button";
  add.append(icon("plus"), node("span", "", tr("Kontext hinzufügen")));
  add.addEventListener("click", () => picker.click());
  const drawPicked = () => {
    list.replaceChildren(...picked.map((file) => {
      const row = node("div", "know-file");
      const label = node("span", "know-name", file.name);
      label.title = file.name;
      const remove = node("button", "icon-btn");
      remove.type = "button";
      remove.title = tr("{0} entfernen", file.name);
      remove.setAttribute("aria-label", tr("{0} entfernen", file.name));
      remove.append(icon("close"));
      remove.addEventListener("click", () => { picked.splice(picked.indexOf(file), 1); drawPicked(); });
      row.append(icon("file"), label, node("small", "mem-meta", formatSize(file.size)), remove);
      return row;
    }));
  };
  picker.addEventListener("change", () => {
    for (const file of picker.files) if (!picked.some((p) => p.name === file.name && p.size === file.size)) picked.push(file);
    picker.value = "";
    drawPicked();
  });
  const ok = await openSheet({
    title: tr("Projekt erstellen"),
    sub: tr("Fasse zusammengehörige Chats an einem Ort zusammen."),
    ok: tr("Projekt erstellen"),
    panel: (body) => {
      const context = node("div", "f-field");
      context.append(node("span", "f-label", tr("Kontext")), node("span", "f-hint", tr("Optional: Dateien, die die KI in allen Chats dieses Projekts nachschlagen kann. Das geht auch später.")), list, add, picker);
      const form = node("div", "project-new");
      form.append(field(tr("Wie soll das Projekt heißen?"), name), field(tr("Worum geht es in diesem Projekt?"), about), context, status);
      body.append(form);
    },
    onOk: async () => {
      const title = name.value.trim();
      if (!title) { status.textContent = tr("Gib dem Projekt einen Namen."); name.focus(); return false; }
      try {
        if (!created) created = await api("api/projects", { method: "POST", body: JSON.stringify({ name: title.slice(0, 80), description: about.value.trim().slice(0, 300) }) });
      } catch {
        status.textContent = tr("Das Projekt konnte nicht angelegt werden.");
        return false;
      }
      if (picked.length) {
        add.disabled = true;
        const report = await uploadContextFiles(created.id, picked, (file, i, total) => { status.textContent = tr("Lade {0} ({1} von {2}) …", file.name, i + 1, total); });
        const added = trn(report.added, "1 Datei übernommen", "{0} Dateien übernommen");
        if (report.skipped.length) toast(tr("{0}, {1} übersprungen.", added, report.skipped.length));
      }
      return true;
    },
  });
  if (!ok || !created) return null;
  ui.projectsOpen = true;
  ui.openProjects.add(created.id);
  saveUi();
  await loadAll();
  return created;
}

// Die kurze Beschreibung eines Projekts bearbeiten; ``true``, wenn gespeichert wurde. Sie wird nur angezeigt, die KI sieht sie nicht.
async function editProjectDescription(project) {
  const text = await openSheet({
    title: tr("Beschreibung des Projekts"),
    label: tr("Worum geht es in diesem Projekt?"),
    sub: tr("Ein, zwei Sätze, die in der Projektansicht unter dem Namen stehen. Leer lassen entfernt sie."),
    value: project.description || "",
    placeholder: tr("z. B. Alles rund um meine Heizung und die Automationen im Keller."),
    ok: tr("Speichern"),
    multiline: true,
    maxLength: 300,
  });
  if (text === null) return false;
  await api(`api/projects/${encodeURIComponent(project.id)}`, { method: "PATCH", body: JSON.stringify({ description: text.slice(0, 300) }) });
  toast(text.trim() ? tr("Beschreibung gespeichert.") : tr("Beschreibung entfernt."));
  return true;
}

// Die Anweisungen eines Projekts bearbeiten; ``true``, wenn gespeichert wurde.
async function editProjectInstructions(project) {
  const text = await openSheet({
    title: tr("Anweisungen für das Projekt"),
    label: tr("Was soll Claude in diesem Projekt beachten?"),
    sub: tr("Gelten für jeden Chat in diesem Projekt, zum Beispiel Rolle, Stil oder feste Hintergründe. Leer lassen entfernt sie."),
    value: project.instructions || "",
    placeholder: tr("z. B. Du hilfst bei meinem Home-Assistant-Smarthome. Antworte knapp und zeige YAML in Codeblöcken."),
    ok: tr("Speichern"),
    multiline: true,
  });
  if (text === null) return false;
  await api(`api/projects/${encodeURIComponent(project.id)}`, { method: "PATCH", body: JSON.stringify({ instructions: text }) });
  toast(text ? tr("Anweisungen gespeichert.") : tr("Anweisungen entfernt."));
  return true;
}

async function projectMenu(project, anchor) {
  const entries = [
    { value: "new", icon: "plus", label: tr("Neuer Chat im Projekt"), key: "N" },
    { divider: true },
    { value: "pin", icon: "pin", label: project.pinned ? tr("Lösen") : tr("Anpinnen"), key: "P" },
    { value: "description", icon: "edit", label: project.description ? tr("Beschreibung bearbeiten") : tr("Beschreibung hinzufügen"), key: "B" },
    { value: "instructions", icon: "note", label: project.instructions ? tr("Anweisungen bearbeiten") : tr("Anweisungen festlegen"), key: "A" },
    { value: "knowledge", icon: "stack", label: project.knowledge ? tr("Kontext verwalten ({0})", project.knowledge) : tr("Kontext hinzufügen"), key: "W" },
    { value: "rename", icon: "edit", label: tr("Umbenennen"), key: "R" },
    { divider: true },
    { value: "delete", icon: "trash", label: tr("Projekt löschen"), danger: true, key: "D" },
  ];
  const choice = anchor && wideScreen()
    ? await openPopover(anchor, entries)
    : await openSheet({ title: project.name, items: entries.filter((e) => !e.divider) });
  if (choice === "new") { startNew(project.id); return; }
  if (choice === "knowledge") { await openKnowledge(project); await loadAll().catch(() => {}); return; }
  try {
    if (choice === "pin") {
      await api(`api/projects/${encodeURIComponent(project.id)}`, { method: "PATCH", body: JSON.stringify({ pinned: !project.pinned }) });
    } else if (choice === "description") {
      if (!(await editProjectDescription(project))) return;
    } else if (choice === "instructions") {
      if (!(await editProjectInstructions(project))) return;
    } else if (choice === "rename") {
      const name = await openSheet({ title: tr("Projekt umbenennen"), label: tr("Name"), value: project.name, ok: tr("Speichern") });
      if (!name) return;
      await api(`api/projects/${encodeURIComponent(project.id)}`, { method: "PATCH", body: JSON.stringify({ name: name.slice(0, 80) }) });
    } else if (choice === "delete") {
      const yes = await openSheet({
        title: tr("Projekt löschen?"),
        sub: tr("„{0}“ wird gelöscht. Die Chats darin bleiben erhalten.", project.name),
        ok: tr("Löschen"),
        danger: true,
      });
      if (!yes) return;
      await api(`api/projects/${encodeURIComponent(project.id)}`, { method: "DELETE" });
      ui.openProjects.delete(project.id);
      if (state.newProject === project.id) state.newProject = null;
      if (state.view === "project" && state.projectId === project.id) startNew();
      saveUi();
    } else {
      return;
    }
    await loadAll();
  } catch {
    toast(tr("Das hat nicht geklappt."));
  }
}


// ------------------------------------------------------------- Gedächtnis und Projektkontext

function errorText(err, fallback) {
  return typeof err?.detail === "string" ? err.detail : fallback;
}

function dayText(iso) {
  try { return new Date(iso).toLocaleDateString(kiLocale, { day: "numeric", month: "short", year: "numeric" }); } catch { return ""; }
}

// Löschen mit zweitem Klick: der Knopf fragt erst „Wirklich?“.
function confirmButton(label, onConfirm) {
  const b = node("button", "mem-del");
  b.type = "button";
  b.setAttribute("aria-label", label);
  b.title = label;
  b.append(icon("trash"));
  let armed = 0;
  b.addEventListener("click", () => {
    if (!armed) {
      b.classList.add("armed");
      b.replaceChildren(node("span", "", tr("Wirklich löschen?")));
      armed = setTimeout(() => { armed = 0; b.classList.remove("armed"); b.replaceChildren(icon("trash")); }, 3500);
      return;
    }
    clearTimeout(armed);
    onConfirm();
  });
  return b;
}

// Gedächtnis wie bei Claude: Gruppen zum Auf- und Zuklappen, Suche und „Hinzufügen“ oben, Zeilen mit Vorschau und Datum.
// Welche Gruppen offen sind, gilt, solange die Seite offen ist (zu ist der Standard, nur „Mein Gedächtnis“ ist am Anfang offen).
const memUi = { open: new Set(["person"]), query: "", focus: "" };

const lowerFirst = (text) => (text ? text[0].toLowerCase() + text.slice(1) : text);

// Lange Texte (Import, Überblick) liegen als „Thema“, „Thema (2)“, „Thema (3)“ … vor. In der Liste erscheinen sie als ein Eintrag;
// ``parts`` enthält die einzelnen Einträge in der Reihenfolge, damit Bearbeiten und Löschen alle erreichen.
const MEMORY_CONTENT_MAX = 2000;

function memoryChains(entries) {
  const byTopic = new Map(entries.map((e) => [foldText(e.topic), e]));
  const chains = new Map();  // erster Eintrag -> alle Teile
  const follow = new Set();  // Teile ab dem zweiten
  for (const entry of entries) {
    const parts = [entry];
    for (let n = 2; ; n++) {
      const next = byTopic.get(foldText(`${entry.topic} (${n})`));
      if (!next) break;
      parts.push(next);
    }
    chains.set(entry, parts);
  }
  for (const parts of chains.values()) for (const part of parts.slice(1)) follow.add(part);
  const out = [];
  for (const entry of entries) {
    if (follow.has(entry)) continue;
    const parts = chains.get(entry);
    out.push(parts.length === 1 ? { ...entry, parts } : { ...entry, content: parts.map((part) => part.content).join("\n"), updated_at: parts.map((part) => part.updated_at).filter(Boolean).sort().pop() || entry.updated_at, parts });
  }
  return out;
}

function memoryOrigin(entry, scope) {
  const shared = scope === "household" && entry.by;  // im Haushalt kann ein Eintrag von jemand anderem stammen
  const origin = { said: shared ? tr("gesagt") : tr("von dir gesagt"), inferred: tr("von der KI abgeleitet"), manual: shared ? tr("eingetragen") : tr("von dir eingetragen"), import: tr("importiert") }[entry.origin] || "";
  return [origin, entry.by ? tr("von {0}", entry.by) : "", dayText(entry.updated_at)].filter(Boolean).join(" · ");
}

// Eine Zeile: Thema, Vorschau, „Aktualisiert …“. Ein Klick zeigt den ganzen Text; Bearbeiten und Löschen erscheinen beim Darüberfahren.
function memoryRow(entry, group, redraw) {
  const row = node("div", "mem-row");
  const main = node("button", "mem-row-main");
  main.type = "button";
  main.setAttribute("aria-expanded", "false");
  main.append(
    node("span", "mem-row-topic", entry.topic),
    node("span", "mem-row-preview", entry.content.replace(/\s+/g, " ")),
    node("span", "mem-row-date", tr("Aktualisiert {0}", lowerFirst(sentAgo(entry.updated_at)))),
  );
  const detail = node("div", "mem-row-detail");
  detail.hidden = true;
  detail.append(node("p", "", entry.content));
  const meta = memoryOrigin(entry, group.scope);
  if (meta) detail.append(node("small", "mem-meta", meta));
  main.addEventListener("click", () => {
    const open = detail.hidden;
    detail.hidden = !open;
    row.classList.toggle("open", open);
    main.setAttribute("aria-expanded", String(open));
  });
  const line = node("div", "mem-row-line");
  line.append(main);
  if (group.canWrite) {
    const actions = node("div", "mem-row-actions");
    actions.append(
      actionButton(tr("Eintrag bearbeiten"), "edit", "", () => row.replaceWith(memoryEditor(entry, group, redraw))),
      confirmButton(tr("Eintrag löschen"), async () => {
        try {
          for (const part of entry.parts || [entry]) await api(group.deleteUrl(part), { method: "DELETE" });
          redraw();
        } catch (err) { toast(errorText(err, tr("Löschen hat nicht geklappt."))); redraw(); }
      }),
    );
    line.append(actions);
  }
  row.append(line, detail);
  return row;
}

// Eintrag bearbeiten: Thema und Text direkt in der Zeile. Ein geändertes Thema legt den Eintrag unter dem neuen Namen an und löscht den alten.
function memoryEditor(entry, group, redraw) {
  const form = node("form", "mem-edit");
  form.autocomplete = "off";
  const topic = node("input", "field");
  topic.value = entry.topic;
  topic.maxLength = 60;
  topic.setAttribute("aria-label", tr("Thema"));
  const content = node("textarea", "field area");
  content.rows = 4;
  content.maxLength = 2000;
  content.value = entry.content;
  content.setAttribute("aria-label", tr("Inhalt"));
  const cancel = node("button", "pill ghost", tr("Abbrechen"));
  cancel.type = "button";
  const save = node("button", "pill primary", tr("Speichern"));
  save.type = "submit";
  const bar = node("div", "mem-edit-bar");
  bar.append(cancel, save);
  form.append(topic, content, bar);
  cancel.addEventListener("click", () => form.replaceWith(memoryRow(entry, group, redraw)));
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const name = topic.value.replace(/\s+/g, " ").trim();
    if (name.length < 2 || content.value.trim().length < 3) { toast(tr("Bitte Thema und Inhalt ausfüllen.")); return; }
    if (content.value.trim().length > MEMORY_CONTENT_MAX) { toast(tr("Der Text ist länger als {0} Zeichen. Bitte kürze ihn.", MEMORY_CONTENT_MAX)); return; }
    const parts = entry.parts || [entry];
    const renamed = foldText(name) !== foldText(entry.topic);
    if (renamed && (group.raw || group.entries).some((other) => !parts.includes(other) && foldText(other.topic) === foldText(name))) { toast(tr("Dieses Thema gibt es hier schon.")); return; }
    save.disabled = true;
    try {
      await api("api/memory", { method: "POST", body: JSON.stringify({ scope: group.scope, project_id: group.projectId, topic: name, content: content.value.trim() }) });
      // Bei einem neuen Thema fällt der alte Eintrag weg; bei einem langen Text auch alle Folgeteile („… (2)“), er steht jetzt in einem Eintrag
      for (const part of parts) if (foldText(part.topic) !== foldText(name)) await api(group.deleteUrl(part), { method: "DELETE" });
      redraw();
    } catch (err) { toast(errorText(err, tr("Speichern hat nicht geklappt."))); save.disabled = false; }
  });
  setTimeout(() => content.focus(), 0);
  return form;
}

// Eine Gruppe mit Pfeil, Titel und Anzahl; rechts optional „+“. ``body`` ist der Inhalt (nur bei offener Gruppe sichtbar).
function memoryGroup({ key, title, count = null, meta = "", hint = "", body, onAdd = null, forceOpen = false, repaint }) {
  const open = forceOpen || memUi.open.has(key);
  const box = node("section", "mem-group");
  const head = node("div", "mem-group-head");
  const toggle = node("button", "mem-group-toggle");
  toggle.type = "button";
  toggle.setAttribute("aria-expanded", String(open));
  toggle.append(icon("chevron"), node("span", "mem-group-title", title));
  if (count !== null) toggle.append(node("span", "conn-count", String(count)));
  if (meta) toggle.append(node("span", "mem-group-meta", meta));
  toggle.addEventListener("click", () => {
    if (forceOpen) return;
    if (memUi.open.has(key)) memUi.open.delete(key); else memUi.open.add(key);
    repaint();
  });
  head.append(toggle);
  if (onAdd) head.append(actionButton(tr("Zu „{0}“ hinzufügen", title), "plus", "mem-group-add", onAdd));
  box.append(head);
  if (open) {
    if (hint) box.append(node("p", "mem-hint", hint));
    box.append(body);
  }
  return box;
}

// ------------------------------------------------- Smarthome-Überblick (automatisch aus Home Assistant eingelesen)

const OV_RECENT_MS = 24 * 3600 * 1000;
const overview = { timer: 0, status: null, open: false };

function ago(seconds) {
  const diff = Date.now() / 1000 - seconds;
  if (diff < 90) return tr("gerade eben");
  if (diff < 3600) return tr("vor {0} Min.", Math.round(diff / 60));
  if (diff < 86400) return tr("vor {0} Std.", Math.round(diff / 3600));
  return dayText(new Date(seconds * 1000).toISOString());
}

function overviewSeen(status) {
  try { return localStorage.getItem("ki-ov-seen") === String(status.finished_at); } catch { return false; }
}

function overviewDismiss(status) {
  try { localStorage.setItem("ki-ov-seen", String(status.finished_at)); } catch { /* optional */ }
  renderOverviewNotice(status);
}

// Hinweis oben, nur für Administratoren: läuft gerade / fertig (24 Stunden lang, wegklickbar) / fehlgeschlagen (mit „Erneut versuchen“)
function renderOverviewNotice(status) {
  const box = $("ov-notices");
  box.replaceChildren();
  if (!state.me?.overview_notice) status = null;
  const recent = status?.finished_at && Date.now() - status.finished_at * 1000 < OV_RECENT_MS && !overviewSeen(status);
  let row = null;
  if (status?.state === "running") {
    row = node("div", "notice info");
    row.append(node("span", "run-spin"), node("span", "notice-text", tr("Home Assistant wird eingelesen ({0} von {1}): {2}", Math.min((status.step || 0) + 1, status.total_steps), status.total_steps, status.label)));
  } else if (status?.state === "ok" && recent) {
    const st = status.stats || {};
    const facts = [st.areas ? trn(st.areas, "1 Bereich", "{0} Bereiche") : "", st.entities ? trn(st.entities, "1 Entität", "{0} Entitäten") : "", st.automations ? trn(st.automations, "1 Automation", "{0} Automationen") : ""].filter(Boolean).join(", ");
    row = node("div", "notice ok");
    row.append(icon("check"), node("span", "notice-text", facts ? tr("Home Assistant eingelesen: {0}. Die KI kann das jetzt für Antworten nutzen.", facts) : tr("Home Assistant eingelesen. Die KI kann das jetzt für Antworten nutzen.")));
    row.append(actionButton(tr("Hinweis ausblenden"), "close", "", () => overviewDismiss(status)));
  } else if (status?.state === "error" && recent) {
    row = node("div", "notice error");
    row.setAttribute("role", "alert");
    row.append(node("span", "notice-text", tr("Home Assistant konnte nicht eingelesen werden.")));
    const retry = node("button", "notice-btn", tr("Erneut versuchen"));
    retry.type = "button";
    retry.addEventListener("click", () => { startOverviewScan().catch(() => {}); });
    row.append(retry, actionButton(tr("Hinweis ausblenden"), "close", "", () => overviewDismiss(status)));
  }
  if (row) {
    if (!row.getAttribute("role")) row.setAttribute("role", "status");
    box.append(row);
  }
  box.hidden = !row;
}

async function pollOverview() {
  clearTimeout(overview.timer);
  let status = null;
  try { status = (await api("api/overview")).status; } catch { /* nicht verfügbar: nichts anzeigen */ }
  overview.status = status;
  renderOverviewNotice(status);
  if (status) overview.timer = setTimeout(pollOverview, document.hidden ? 60000 : status.state === "running" ? 2000 : 30000);
}

async function startOverviewScan() {
  try {
    const { status } = await api("api/overview/scan", { method: "POST" });
    overview.status = status;
    renderOverviewNotice(status);
    clearTimeout(overview.timer);
    overview.timer = setTimeout(pollOverview, 1500);
    return status;
  } catch (err) {
    toast(errorText(err, tr("Das Einlesen konnte nicht gestartet werden.")));
    return null;
  }
}

function overviewShort(status, count) {
  if (status.state === "running") return tr("wird eingelesen …");
  if (status.state === "never") return tr("noch nicht eingelesen");
  if (status.state === "error") return count ? trn(count, "1 Eintrag, letzter Versuch fehlgeschlagen", "{0} Einträge, letzter Versuch fehlgeschlagen") : tr("fehlgeschlagen");
  return trn(count, "1 Eintrag", "{0} Einträge");
}

function overviewLine(status, count) {
  if (status.state === "running") return tr("Wird eingelesen ({0} von {1}): {2}", Math.min((status.step || 0) + 1, status.total_steps), status.total_steps, status.label);
  const auto = status.auto_days > 0 ? trn(status.auto_days, "Wird jeden Tag automatisch aktualisiert.", "Wird alle {0} Tage automatisch aktualisiert.") : tr("Automatisches Einlesen ist ausgeschaltet.");
  if (status.state === "never") return tr("Noch nicht eingelesen. {0}", status.auto_days > 0 ? tr("Das geschieht automatisch kurz nach dem Start.") : auto);
  if (status.state === "error") return tr("Zuletzt {0} fehlgeschlagen: {1}. {2}", ago(status.finished_at), status.error || tr("Home Assistant hat nicht geantwortet"), auto);
  return trn(count, "1 Eintrag, eingelesen {0}. {1}", "{0} Einträge, eingelesen {1}. {2}", ago(status.finished_at), auto);
}

function overviewSection(info, redraw) {
  const box = document.createElement("details");
  box.className = "mem-overview";
  box.open = overview.open || info.status.state === "running";
  box.addEventListener("toggle", () => { overview.open = box.open; });
  const entries = info.entries || [];
  // Kopf wie bei den anderen Gruppen: Pfeil, Titel, Anzahl als Zähler; bei Lauf, Fehler oder noch nicht gelesen ein kurzer Hinweis
  const head = node("summary", "");
  const paintHead = (status) => {
    const done = status.state === "ok";
    head.replaceChildren(icon("chevron"), node("span", "mem-group-title", tr("Home Assistant-Überblick")),
      done ? node("span", "conn-count", String(entries.length)) : node("span", "mem-group-meta", overviewShort(status, entries.length)));
  };
  paintHead(info.status);
  const line = node("p", "mem-ov-status", overviewLine(info.status, entries.length));
  line.classList.toggle("error", info.status.state === "error");
  const hint = node("p", "mem-hint", tr("Damit kennt die KI deine Smarthome-Umgebung: Bereiche, Geräte, Automationen und Integrationen. Das wird automatisch aus Home Assistant eingelesen und hier nur angezeigt."));
  const button = node("button", "pill ghost", info.status.state === "running" ? tr("Läuft …") : tr("Neu einlesen"));
  button.type = "button";
  button.disabled = info.status.state === "running";
  const bar = node("div", "mem-ov-bar");
  bar.append(button);
  const list = node("div", "mem-ov-list");
  for (const e of entries) {
    const row = node("div", "mem-entry");
    const text = node("div", "mem-text");
    text.append(node("b", "mem-topic", e.topic.replace(/^HA · /, "")), node("p", "", e.content));
    row.append(text);
    list.append(row);
  }
  box.append(head, hint, line, bar, list);

  // Läuft gerade ein Einlesen, Anzeige im Dialog mitführen und am Ende neu zeichnen
  const follow = async () => {
    for (;;) {
      await new Promise((resolve) => setTimeout(resolve, 1500)); // erst warten: der Bereich ist beim Start noch nicht im Dialog eingehängt
      if (!box.isConnected) return;
      let status;
      try { status = (await api("api/overview")).status; } catch { return; }
      overview.status = status;
      renderOverviewNotice(status);
      if (status.state !== "running") { redraw(); return; }
      line.textContent = overviewLine(status, entries.length);
      paintHead(status);
    }
  };
  button.addEventListener("click", async () => {
    button.disabled = true;
    const status = await startOverviewScan();
    if (!status) { button.disabled = false; return; }
    redraw();
  });
  if (info.status.state === "running") follow().catch(() => {});
  return box;
}

// ------------------------------------------------- Meine Anweisungen und Import aus Claude

const MEMORY_IMPORT_ACCEPT = ".zip,.md,.markdown,.txt,text/markdown,text/plain,application/zip";
const MEMORY_IMPORT_MAX = 4 * 1024 * 1024;

function instructionsSection(data) {
  const box = node("section", "mem-section");
  const area = node("textarea", "field area");
  area.rows = 3;
  area.maxLength = data.instructions_max || 4000;
  area.value = data.instructions || "";
  area.placeholder = tr("z. B. Antworte kurz und duze mich.");
  area.setAttribute("aria-label", tr("Meine Anweisungen"));
  const count = node("small", "mem-meta");
  const save = node("button", "pill primary", tr("Speichern"));
  save.type = "button";
  let saved = area.value.trim();
  const sync = () => {
    count.textContent = `${area.value.length} / ${area.maxLength}`;
    save.disabled = area.value.trim() === saved;
  };
  area.addEventListener("input", sync);
  save.addEventListener("click", async () => {
    save.disabled = true;
    try {
      const answer = await api("api/memory/instructions", { method: "PUT", body: JSON.stringify({ text: area.value }) });
      saved = answer.text;
      area.value = answer.text;
      toast(answer.text ? tr("Anweisungen gespeichert.") : tr("Anweisungen entfernt."));
    } catch (err) { toast(errorText(err, tr("Speichern hat nicht geklappt."))); }
    sync();
  });
  sync();
  const bar = node("div", "mem-bar");
  bar.append(count, save);
  box.append(area, bar);
  return box;
}

function memoryImportSection(body, draw) {
  const box = node("section", "mem-section");
  const picker = node("input");
  picker.type = "file";
  picker.accept = MEMORY_IMPORT_ACCEPT;
  picker.hidden = true;
  const add = node("button", "pill know-add");
  add.type = "button";
  add.append(icon("upload"), node("span", "", tr("Export von Claude wählen")));
  add.addEventListener("click", () => picker.click());
  const status = node("p", "mem-hint know-status");
  status.setAttribute("role", "status");
  picker.addEventListener("change", async () => {
    const file = picker.files[0];
    picker.value = "";
    if (!file) return;
    if (file.size > MEMORY_IMPORT_MAX) { status.textContent = tr("Die Datei ist zu groß (höchstens {0} MB).", MEMORY_IMPORT_MAX / 1024 / 1024); return; }
    add.disabled = true;
    status.textContent = tr("Lese {0} …", file.name);
    try {
      const found = await api("api/memory/import/preview", { method: "POST", body: JSON.stringify({ name: file.name, data: await toBase64(file) }) });
      memoryImportReview(body, found, draw);
    } catch (err) {
      status.textContent = errorText(err, tr("Die Datei konnte nicht gelesen werden."));
      add.disabled = false;
    }
  });
  box.append(add, picker, status);
  return box;
}

function memoryImportReview(body, found, back) {
  const parts = [];
  const backLink = node("button", "mem-link", tr("‹ Zurück"));
  backLink.type = "button";
  backLink.addEventListener("click", back);
  parts.push(backLink, node("h4", "mem-review-title", tr("Das habe ich gefunden")));
  const total = found.entries.length;
  parts.push(node("p", "mem-hint", [
    trn(total, "1 Gedächtnis-Eintrag", "{0} Gedächtnis-Einträge"),
    found.instructions.text ? tr("und Anweisungen") : "",
  ].filter(Boolean).join(" ") + ". " + tr("Entferne den Haken bei allem, was nicht mit soll.")));

  let scope = "person";
  const scopeBox = node("div", "mem-scope");
  const scopeSelect = node("select", "field");
  scopeSelect.setAttribute("aria-label", tr("Wo speichern"));
  scopeSelect.append(new Option(tr("Mein Gedächtnis"), "person"));
  if (found.household_write) {
    scopeSelect.append(new Option(tr("Haushalt"), "household"));
    scopeBox.append(node("span", "", tr("Speichern in:")), scopeSelect);
    parts.push(scopeBox);
  }

  // Anweisungen
  let useInstructions = null;
  let instructionsText = null;
  let instructionsMode = null;
  if (found.instructions.text) {
    const card = node("section", "mem-card");
    const head = node("label", "mem-check");
    useInstructions = node("input");
    useInstructions.type = "checkbox";
    useInstructions.checked = true;
    head.append(useInstructions, node("b", "", tr("Als „Meine Anweisungen“ übernehmen")));
    instructionsText = node("textarea", "field area");
    instructionsText.rows = 4;
    instructionsText.maxLength = found.instructions_max;
    instructionsText.value = found.instructions.text;
    instructionsText.setAttribute("aria-label", tr("Meine Anweisungen"));
    card.append(head, instructionsText);
    if (found.instructions.truncated) card.append(node("p", "mem-hint", tr("Der Text war länger und wurde auf {0} Zeichen gekürzt.", found.instructions_max)));
    if (found.current_instructions) {
      instructionsMode = node("select", "field");
      instructionsMode.setAttribute("aria-label", tr("Bisherige Anweisungen"));
      instructionsMode.append(new Option(tr("An meine bisherigen Anweisungen anhängen"), "append"), new Option(tr("Meine bisherigen Anweisungen ersetzen"), "replace"));
      card.append(instructionsMode);
    }
    useInstructions.addEventListener("change", () => { instructionsText.disabled = !useInstructions.checked; if (instructionsMode) instructionsMode.disabled = !useInstructions.checked; });
    parts.push(card);
  }

  // Einträge
  const rows = [];
  const warn = node("p", "mem-hint mem-warn");
  const submit = node("button", "pill primary", tr("Übernehmen"));
  submit.type = "button";
  const refresh = () => {
    let fresh = 0;
    let chosen = 0;
    for (const r of rows) {
      const exists = r.entry.exists[scope];
      r.badge.hidden = !exists;
      r.badge.textContent = exists ? tr("Gibt es schon, Haken ersetzt den Eintrag") : "";
      if (r.box.checked) { chosen += 1; if (!exists) fresh += 1; }
    }
    const free = found.free[scope];
    const full = free !== null && fresh > free; // null = unbegrenzt
    warn.hidden = !full;
    warn.textContent = full ? tr("Im Gedächtnis ist nur noch Platz für {0} neue Einträge. Der Rest wird übersprungen.", free) : "";
    const instr = useInstructions && useInstructions.checked ? 1 : 0;
    submit.disabled = chosen + instr === 0;
    submit.textContent = chosen ? tr("{0} übernehmen", chosen + (instr ? 1 : 0)) : tr("Übernehmen");
  };
  scopeSelect.addEventListener("change", () => {
    scope = scopeSelect.value;
    for (const r of rows) r.box.checked = !r.entry.exists[scope];
    refresh();
  });
  if (useInstructions) useInstructions.addEventListener("change", refresh);
  if (total) {
    const tools = node("div", "mem-tools");
    const all = node("button", "mem-link", tr("Alle wählen"));
    const none = node("button", "mem-link", tr("Keine wählen"));
    all.type = none.type = "button";
    all.addEventListener("click", () => { for (const r of rows) r.box.checked = true; refresh(); });
    none.addEventListener("click", () => { for (const r of rows) r.box.checked = false; refresh(); });
    tools.append(node("b", "", tr("Gedächtnis")), all, none);
    parts.push(tools);
    const list = node("div", "mem-import-list");
    for (const entry of found.entries) {
      const label = node("label", "mem-entry mem-pick");
      const box = node("input");
      box.type = "checkbox";
      box.checked = !entry.exists.person;
      const text = node("div", "mem-text");
      const badge = node("small", "mem-badge");
      text.append(node("b", "mem-topic", entry.topic), badge, node("p", "", entry.content));
      label.append(box, text);
      box.addEventListener("change", refresh);
      rows.push({ entry, box, badge });
      list.append(label);
    }
    parts.push(list, warn);
  }
  if (found.skipped.length) {
    const details = node("details", "mem-skipped");
    details.append(node("summary", "", trn(found.skipped.length, "1 Datei oder Eintrag übersprungen", "{0} Dateien oder Einträge übersprungen")));
    const ul = node("ul", "know-skipped");
    for (const sk of found.skipped) ul.append(node("li", "", `${sk.name}: ${sk.reason}`));
    details.append(ul);
    parts.push(details);
  }
  const actions = node("div", "mem-import-actions");
  actions.append(submit);
  parts.push(actions);
  submit.addEventListener("click", async () => {
    submit.disabled = true;
    const payload = {
      scope,
      entries: rows.filter((r) => r.box.checked).map((r) => ({ topic: r.entry.topic, content: r.entry.content, replace: !!r.entry.exists[scope] })),
    };
    if (useInstructions && useInstructions.checked) {
      payload.instructions = instructionsText.value;
      payload.instructions_mode = instructionsMode ? instructionsMode.value : "replace";
    }
    try {
      const result = await api("api/memory/import", { method: "POST", body: JSON.stringify(payload) });
      memoryImportDone(body, result, back);
    } catch (err) {
      toast(errorText(err, tr("Übernehmen hat nicht geklappt.")));
      refresh();
    }
  });
  refresh();
  body.classList.add("tall");
  body.replaceChildren(...parts);
  body.scrollTop = 0;
}

function memoryImportDone(body, result, back) {
  const parts = [node("h4", "mem-review-title", tr("Fertig"))];
  const lines = [];
  if (result.saved) lines.push(trn(result.saved, "1 neuer Eintrag im Gedächtnis", "{0} neue Einträge im Gedächtnis"));
  if (result.replaced) lines.push(trn(result.replaced, "1 Eintrag ersetzt", "{0} Einträge ersetzt"));
  if (result.instructions) lines.push(tr("Meine Anweisungen aktualisiert"));
  if (!lines.length) lines.push(tr("Es wurde nichts gespeichert."));
  const list = node("ul", "mem-done");
  for (const line of lines) list.append(node("li", "", line));
  parts.push(list);
  if (result.skipped.length) {
    parts.push(node("p", "mem-hint", trn(result.skipped.length, "1 Eintrag wurde übersprungen:", "{0} Einträge wurden übersprungen:")));
    const ul = node("ul", "know-skipped");
    for (const sk of result.skipped) ul.append(node("li", "", `${sk.name}: ${sk.reason}`));
    parts.push(ul);
  }
  const back2 = node("button", "pill primary", tr("Zum Gedächtnis"));
  back2.type = "button";
  back2.addEventListener("click", back);
  parts.push(back2);
  body.replaceChildren(...parts);
  body.scrollTop = 0;
}

// ------------------------------------------------- Schreibstile

// Ein Stil legt Ton, Länge und Gliederung der Antworten fest. Er gilt je Chat (Menü unter dem Eingabefeld) oder als Standard der Person.
async function loadStyles(force = false) {
  if (state.styles && !force) return state.styles;
  try { state.styles = await api("api/styles"); } catch { state.styles ||= { presets: [], own: [], default: "", max: 20, limits: {} }; }
  return state.styles;
}

function styleById(id) {
  const all = state.styles ? [...state.styles.presets, ...state.styles.own] : [];
  return all.find((x) => x.id === id) || null;
}

// Name des Stils, der in diesem Chat gilt (leer = Standard der Person)
function styleLabel(id) {
  if (id === "none") return tr("Ohne Stil");
  const found = styleById(id || state.styles?.default || "");
  return found ? found.name : tr("Kein Stil");
}

function styleMenuEntries() {
  const st = state.styles || { presets: [], own: [], default: "" };
  const standard = styleById(st.default);
  const entries = [
    { value: "style:", label: tr("Standard"), detail: standard ? standard.name : tr("Kein Stil"), active: !state.style },
    { value: "style:none", label: tr("Ohne Stil"), active: state.style === "none" },
    { divider: true },
    ...st.presets.map((x) => ({ value: `style:${x.id}`, label: x.name, active: state.style === x.id })),
  ];
  if (st.own.length) entries.push({ divider: true }, ...st.own.map((x) => ({ value: `style:${x.id}`, label: x.name, active: state.style === x.id })));
  entries.push({ divider: true }, { value: "style:manage", label: tr("Stile verwalten …") });
  return entries;
}

function chooseStyle(id) {
  if (id === "manage") { openSettings("styles").catch(() => {}); return; }
  state.style = id;
  state.styleChanged = true;
  toast(id === "none" ? tr("Ab der nächsten Nachricht antworte ich ohne besonderen Stil.") : tr("Ab der nächsten Nachricht antworte ich im Stil „{0}“.", styleLabel(id)));
}

// Eigenen Stil anlegen oder ändern. Mit „Aus Beispieltext lernen“ leite ich die Beschreibung aus eigenen Texten ab; sie lässt sich danach bearbeiten.
async function editStyle(existing, learn = false) {
  const limits = state.styles?.limits || {};
  let saved = null;
  await openSheet({
    title: existing ? tr("Stil bearbeiten") : learn ? tr("Stil aus Beispieltext lernen") : tr("Neuer Stil"),
    ok: tr("Speichern"),
    panel: (body) => {
      body.classList.add("tall");
      const field = (label, el) => { const l = node("label", "sheet-label", label); el.setAttribute("aria-label", label); return [l, el]; };
      const name = node("input", "field");
      name.maxLength = limits.name || 40;
      name.value = existing?.name || "";
      const description = node("input", "field");
      description.maxLength = limits.description || 160;
      description.value = existing?.description || "";
      description.placeholder = tr("Kurz, was den Stil ausmacht (optional)");
      const text = node("textarea", "field area");
      text.rows = 5;
      text.maxLength = limits.instructions || 1500;
      text.value = existing?.instructions || "";
      text.placeholder = tr("Zum Beispiel: Schreibe knapp und sachlich, ohne Einleitung. Nutze Listen nur bei Schritten.");
      const status = node("p", "mem-hint", "");
      if (learn) {
        const sample = node("textarea", "field area");
        sample.rows = 5;
        sample.maxLength = limits.learn || 12000;
        sample.placeholder = tr("Füge hier Texte ein, die du selbst geschrieben hast (E-Mails, Notizen, Beiträge). Mindestens ein paar Absätze.");
        const go = node("button", "pill ghost small", tr("Stil ableiten"));
        go.type = "button";
        go.addEventListener("click", async () => {
          go.disabled = true;
          status.textContent = tr("Ich lese deine Texte …");
          try {
            const found = await api("api/styles/learn", { method: "POST", body: JSON.stringify({ text: sample.value }) });
            text.value = found.instructions;
            status.textContent = tr("Das ist mein Vorschlag. Du kannst ihn ändern, bevor du speicherst. Deine Texte habe ich nicht gespeichert.");
          } catch (err) { status.textContent = errorText(err, tr("Das hat nicht geklappt.")); }
          go.disabled = false;
        });
        body.append(...field(tr("Beispieltexte"), sample), go, status);
      }
      body.append(...field(tr("Name"), name), ...field(tr("Kurzbeschreibung"), description), ...field(tr("Anweisung an mich"), text));
      if (!learn) body.append(status);
      saveStyle = async () => {
        if (!name.value.trim() || !text.value.trim()) { status.textContent = tr("Der Stil braucht einen Namen und eine Anweisung."); return false; }
        const payload = JSON.stringify({ name: name.value, description: description.value, instructions: text.value });
        try {
          saved = existing
            ? await api(`api/styles/${encodeURIComponent(existing.id)}`, { method: "PUT", body: payload })
            : await api("api/styles", { method: "POST", body: payload });
          return true;
        } catch (err) { status.textContent = errorText(err, tr("Das hat nicht geklappt.")); return false; }
      };
    },
    onOk: () => saveStyle(),
  });
  $("sheet-panel").classList.remove("tall");
  return saved;
}
let saveStyle = async () => false;

function stylesPanel(body, alive) {
  const draw = async () => {
    const st = await loadStyles(true);
    if (!alive()) return;
    const parts = [];

    const defaultRow = node("div", "set-row");
    const text = node("div", "set-row-text");
    text.append(node("b", "", tr("Standardstil")), node("span", "", tr("Gilt in jedem Chat, in dem du nichts anderes wählst. Im Chat wählst du den Stil unter dem Eingabefeld.")));
    const select = node("select", "field set-select");
    select.setAttribute("aria-label", tr("Standardstil"));
    select.append(new Option(tr("Kein Stil"), ""));
    for (const x of [...st.presets, ...st.own]) select.append(new Option(x.name, x.id));
    select.value = st.default;
    select.addEventListener("change", async () => {
      try { await api("api/me/style", { method: "PUT", body: JSON.stringify({ style: select.value }) }); st.default = select.value; toast(tr("Standardstil gespeichert.")); }
      catch { toast(tr("Das hat nicht geklappt.")); select.value = st.default; }
    });
    defaultRow.append(text, select);
    parts.push(defaultRow);

    const list = (title, hint, items, own) => {
      const box = node("section", "mem-section style-sec");
      box.append(node("h4", "", title), node("p", "mem-hint", hint));
      if (!items.length) box.append(node("p", "mem-empty", tr("Noch keine eigenen Stile.")));
      for (const x of items) {
        const row = node("div", "mem-entry");
        const t = node("div", "mem-entry-text");
        t.append(node("b", "", x.name), node("span", "mem-hint", x.description || (own ? x.instructions.slice(0, 120) : "")));
        row.append(t);
        if (own) {
          const edit = node("button", "pill ghost small", tr("Bearbeiten"));
          edit.type = "button";
          edit.addEventListener("click", async () => { if (await editStyle(x)) draw(); });
          const del = node("button", "pill ghost small", tr("Löschen"));
          del.type = "button";
          del.addEventListener("click", async () => {
            const yes = await openSheet({ title: tr("Stil löschen?"), sub: tr("„{0}“ wird gelöscht. Chats, die ihn nutzen, antworten danach im Standardstil.", x.name), ok: tr("Löschen"), danger: true });
            if (!yes) return;
            try { await api(`api/styles/${encodeURIComponent(x.id)}`, { method: "DELETE" }); } catch { toast(tr("Löschen hat nicht geklappt.")); }
            draw();
          });
          row.append(edit, del);
        }
        box.append(row);
      }
      return box;
    };
    parts.push(list(tr("Vorgaben"), tr("Diese Stile bringe ich mit."), st.presets, false));
    const mine = list(tr("Eigene Stile"), tr("Du kannst bis zu {0} eigene Stile anlegen.", st.max), st.own, true);
    const bar = node("div", "mem-actions");
    const add = node("button", "pill primary small", tr("Neuer Stil"));
    add.type = "button";
    add.disabled = st.own.length >= st.max;
    add.addEventListener("click", async () => { if (await editStyle(null)) draw(); });
    const learn = node("button", "pill ghost small", tr("Aus Beispieltext lernen"));
    learn.type = "button";
    learn.disabled = st.own.length >= st.max;
    learn.addEventListener("click", async () => { if (await editStyle(null, true)) draw(); });
    bar.append(add, learn);
    mine.append(bar);
    parts.push(mine);
    body.replaceChildren(...parts);
  };
  draw();
}

function memoryPanel(body) {
  const draw = async () => {
    body.classList.add("tall");  // im Fenster mehr Platz für die Liste
    let data;
    try { data = await api("api/memory"); } catch { body.replaceChildren(node("p", "mem-empty", tr("Das Gedächtnis ist gerade nicht erreichbar."))); return; }
    // Die Gruppen mit Einträgen; ``deleteUrl`` löscht einen Eintrag der Gruppe, ``projectId`` gehört zum Speichern
    const groups = [
      { key: "person", title: tr("Mein Gedächtnis"), hint: tr("Nur du siehst das und nur dir gegenüber nutzt die KI es."), entries: data.person, scope: "person", projectId: "", canWrite: true },
      { key: "household", title: tr("Haushalt"), hint: data.household_write ? tr("Gilt für alle im Haushalt.") : tr("Gilt für alle im Haushalt. Du darfst es ansehen, aber nicht ändern."), entries: data.household, scope: "household", projectId: "", canWrite: data.household_write },
    ];
    for (const pr of data.projects || []) {
      if (!pr.entries.length && pr.id !== memUi.focus) continue;
      groups.push({ key: `project:${pr.id}`, title: tr("Projekt: {0}", pr.name), hint: tr("Gilt nur in den Chats dieses Projekts, zusätzlich zu deinem Gedächtnis und dem Haushalt."), entries: pr.entries, scope: "project", projectId: pr.id, canWrite: true });
    }
    for (const g of groups) { g.raw = g.entries; g.entries = memoryChains(g.entries); }
    for (const g of groups) g.deleteUrl = g.scope === "project" ? (e) => `api/projects/${encodeURIComponent(g.projectId)}/memory/${e.id}` : (e) => `api/memory/${g.scope}/${e.id}`;

    // Oben: Suche und „Hinzufügen“
    const top = node("div", "mem-top");
    const search = node("input", "field mem-search");
    search.type = "search";
    search.value = memUi.query;
    search.placeholder = tr("Suchen");
    search.setAttribute("aria-label", tr("Gedächtnis durchsuchen"));
    search.autocomplete = "off";
    const addButton = node("button", "pill primary mem-add-btn");
    addButton.type = "button";
    addButton.append(icon("plus"), node("span", "", tr("Hinzufügen")));
    top.append(search, addButton);
    if (groups.reduce((n, g) => n + g.entries.length, 0) >= 5) {
      const tidy = node("button", "pill ghost mem-tidy-btn", tr("Aufräumen lassen"));
      tidy.type = "button";
      tidy.title = tr("Die KI fasst in einem neuen Chat Doppeltes zusammen und entfernt Veraltetes.");
      tidy.addEventListener("click", tidyMemory);
      top.append(tidy);
    }
    const formBox = node("div", "mem-form-box");
    const list = node("div", "mem-groups");

    // Teile, die ihren Zustand behalten sollen (Eingabe in „Meine Anweisungen“, laufendes Einlesen), werden nur einmal gebaut
    const instructions = instructionsSection(data);
    const overviewPart = data.overview ? overviewSection(data.overview, draw) : null;
    const importPart = memoryImportSection(body, draw);

    const paint = () => {
      const q = foldText(memUi.query.trim());
      const parts = [];
      if (!q) {
        const saved = (data.instructions || "").replace(/\s+/g, " ").trim();
        parts.push(memoryGroup({ key: "instructions", title: tr("Meine Anweisungen"), meta: saved.length > 60 ? `${saved.slice(0, 60)}…` : saved, hint: tr("Gelten in allen deinen Chats, zusätzlich zu den Anweisungen eines Projekts. Nur du siehst sie."), body: instructions, repaint: paint }));
      }
      let found = 0;
      for (const g of groups) {
        const entries = q ? g.entries.filter((e) => foldText(`${e.topic} ${e.content}`).includes(q)) : g.entries;
        if (q && !entries.length) continue;
        found += entries.length;
        const rows = node("div", "mem-list");
        if (!entries.length) rows.append(node("p", "mem-empty", tr("Noch nichts gemerkt.")));
        const view = g;
        for (const e of entries) rows.append(memoryRow(e, view, draw));
        parts.push(memoryGroup({ key: g.key, title: g.title, count: entries.length, hint: g.hint, body: rows, forceOpen: !!q, repaint: paint, onAdd: g.canWrite && !q ? () => openForm(g.key) : null }));
      }
      if (q && !found) parts.push(node("p", "mem-empty", tr("Nichts gefunden für „{0}“.", memUi.query.trim())));
      if (!q) {
        if (overviewPart) parts.push(overviewPart);
        parts.push(memoryGroup({ key: "import", title: tr("Aus Claude übernehmen"), hint: tr("Bei Claude gibt es in den Einstellungen unter „Gedächtnis“ den Export als ZIP-Datei mit Markdown. Wähle sie hier aus (eine einzelne Markdown- oder Textdatei geht auch). Du siehst alles vorher und bestimmst, was übernommen wird."), body: importPart, repaint: paint }));
      }
      list.replaceChildren(...parts);
    };

    // Eintrag selbst hinzufügen: das Formular klappt oben auf, damit man nicht bis ans Ende der Liste scrollen muss
    const closeForm = () => { formBox.replaceChildren(); addButton.setAttribute("aria-expanded", "false"); };
    const openForm = (preset = "person") => {
      const form = node("form", "mem-form");
      form.autocomplete = "off";
      const scope = node("select", "field");
      scope.setAttribute("aria-label", tr("Wo speichern"));
      scope.append(new Option(tr("Mein Gedächtnis"), "person"));
      if (data.household_write) scope.append(new Option(tr("Haushalt"), "household"));
      for (const pr of data.projects || []) scope.append(new Option(tr("Projekt: {0}", pr.name), `project:${pr.id}`));
      if ([...scope.options].some((o) => o.value === preset)) scope.value = preset;
      const topic = node("input", "field");
      topic.placeholder = tr("Thema, z. B. Heizung");
      topic.maxLength = 60;
      topic.setAttribute("aria-label", tr("Thema"));
      const content = node("textarea", "field area");
      content.rows = 3;
      content.maxLength = 2000;
      content.placeholder = tr("Was soll die KI wissen?");
      content.setAttribute("aria-label", tr("Inhalt"));
      const cancel = node("button", "pill ghost", tr("Abbrechen"));
      cancel.type = "button";
      cancel.addEventListener("click", closeForm);
      const add = node("button", "pill primary", tr("Merken"));
      add.type = "submit";
      const bar = node("div", "mem-edit-bar");
      bar.append(cancel, add);
      form.append(node("h4", "", tr("Selbst etwas eintragen")), scope, topic, content, bar);
      form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (topic.value.trim().length < 2 || content.value.trim().length < 3) { toast(tr("Bitte Thema und Inhalt ausfüllen.")); return; }
        add.disabled = true;
        try {
          const [kind, projectId = ""] = scope.value.split(":");
          await api("api/memory", { method: "POST", body: JSON.stringify({ scope: kind, project_id: projectId, topic: topic.value, content: content.value }) });
          memUi.open.add(scope.value === "person" || scope.value === "household" ? scope.value : `project:${projectId}`);  // dort steht der neue Eintrag
          memUi.query = "";
          draw();
        } catch (err) { toast(errorText(err, tr("Speichern hat nicht geklappt."))); add.disabled = false; }
      });
      formBox.replaceChildren(form);
      addButton.setAttribute("aria-expanded", "true");
      form.scrollIntoView({ block: "nearest" });
      topic.focus({ preventScroll: true });
    };
    addButton.addEventListener("click", () => { if (formBox.childElementCount) closeForm(); else openForm("person"); });
    search.addEventListener("input", () => { memUi.query = search.value; paint(); });

    paint();
    body.replaceChildren(top, formBox, list);
  };
  draw();
}

// Gedächtnis aufräumen lassen: ein neuer Chat mit dem Auftrag. Jede Änderung erscheint dort und lässt sich rückgängig machen.
function tidyMemory() {
  closeSheet(null);
  closeSettingsModal(true);
  startNew();
  state.draftKey = "";  // ein angefangener Entwurf für „Neuer Chat“ bleibt gespeichert und wird nicht mitgeschickt
  state.files = [];
  setQuote("");
  renderTray();
  $("input").value = tr("Räum mein Gedächtnis auf: Fasse Doppeltes zusammen und entferne Veraltetes oder Erledigtes. Wenn du unsicher bist, frag mich. Sag mir danach kurz, was du geändert hast.");
  sendMessage().catch(() => {});
}

async function openMemory(projectId = "") {
  // Aus der Projektansicht: die Gruppe des Projekts ist offen, auch wenn sie noch leer ist
  if (projectId) { memUi.open.add(`project:${projectId}`); memUi.focus = projectId; }
  try {
    await openSheet({
      title: tr("Gedächtnis"),
      sub: tr("Die KI merkt sich, was du ihr sagst, und nutzt es in allen Chats. Du kannst jeden Eintrag löschen."),
      ok: tr("Fertig"),
      panel: memoryPanel,
    });
  } finally {
    memUi.focus = "";
  }
}

const KNOWLEDGE_ACCEPT = ".zip,.png,.jpg,.jpeg,.gif,.webp,.pdf,.docx,.xlsx,text/*,.md,.csv,.tsv,.json,.yaml,.yml,.xml,.log,.py,.js,.ts,.sh,.ps1,.ini,.conf,.cfg,.toml,.sql,.html,.css,.jinja,.j2";
const KNOWLEDGE_MAX = 8 * 1024 * 1024;

// Dateien in den Kontext eines Projekts laden (Verwalten-Fenster und „Projekt erstellen“); gibt zurück, was übernommen und übersprungen wurde.
async function uploadContextFiles(projectId, files, progress) {
  const report = { added: 0, skipped: [], noText: [] };
  for (const [i, file] of files.entries()) {
    progress?.(file, i, files.length);
    if (file.size > KNOWLEDGE_MAX) { report.skipped.push({ name: file.name, reason: tr("zu groß (höchstens {0} MB je Datei oder ZIP)", KNOWLEDGE_MAX / 1024 / 1024) }); continue; }
    try {
      const answer = await api(`api/projects/${encodeURIComponent(projectId)}/knowledge`, { method: "POST", body: JSON.stringify({ name: file.name, data: await toBase64(file) }) });
      report.added += answer.added.length;
      report.skipped.push(...answer.skipped);
      report.noText.push(...(answer.no_text || []));
    } catch (err) {
      report.skipped.push({ name: file.name, reason: errorText(err, tr("Hochladen fehlgeschlagen")) });
    }
  }
  return report;
}

function knowledgePanel(project) {
  return (body) => {
    const state2 = { busy: false };
    const draw = async () => {
      let data;
      try { data = await api(`api/projects/${encodeURIComponent(project.id)}/knowledge`); } catch { body.replaceChildren(node("p", "mem-empty", tr("Der Kontext ist gerade nicht erreichbar."))); return; }
      const parts = [];
      const picker = node("input");
      picker.type = "file";
      picker.multiple = true;
      picker.accept = KNOWLEDGE_ACCEPT;
      picker.hidden = true;
      const add = node("button", "pill primary know-add");
      add.type = "button";
      add.append(icon("upload"), node("span", "", tr("Dateien oder ZIP hinzufügen")));
      add.disabled = state2.busy;
      add.addEventListener("click", () => picker.click());
      const status = node("p", "mem-hint know-status");
      status.setAttribute("role", "status");
      picker.addEventListener("change", async () => {
        const files = [...picker.files];
        picker.value = "";
        if (!files.length || state2.busy) return;
        state2.busy = true;
        add.disabled = true;
        const report = await uploadContextFiles(project.id, files, (file, i, total) => { status.textContent = tr("Lade {0} ({1} von {2}) …", file.name, i + 1, total); });
        state2.busy = false;
        await draw();
        const note = body.querySelector(".know-status");
        if (note) {
          const added = trn(report.added, "1 Datei übernommen", "{0} Dateien übernommen");
          note.textContent = report.skipped.length ? tr("{0}, {1} übersprungen.", added, report.skipped.length) : `${added}.`;
          if (report.noText.length) note.textContent += " " + tr("Ohne durchsuchbaren Text, das Original ist gespeichert: {0}.", report.noText.join(", "));
          if (report.skipped.length) {
            const list = node("ul", "know-skipped");
            for (const sk of report.skipped.slice(0, 12)) list.append(node("li", "", `${sk.name}: ${sk.reason}`));
            note.after(list);
          }
        }
        loadAll().catch(() => {});
      });
      parts.push(node("p", "mem-hint", tr("Text, Markdown, YAML, Word, Excel, PDF, Bilder oder ein ZIP davon. Das Original bleibt erhalten. Die KI schlägt bei Bedarf selbst nach, nur in den Chats dieses Projekts, und hält Wichtiges aus euren Gesprächen als Notizen im Ordner KI fest, damit es in allen Chats des Projekts bereitsteht. Notizen lassen sich lesen und bearbeiten.")), add, picker, status);
      const list = node("div", "know-list");
      if (data.files.length === 0) list.append(node("p", "mem-empty", tr("Noch keine Dateien. Importiere zum Beispiel Notizen, Anleitungen oder Konfigurationen.")));
      for (const f of data.files) {
        const row = node("div", "know-file");
        const readable = !f.has_file || (f.mime || "").startsWith("text/");
        const name = node(readable ? "button" : "span", "know-name", f.name);
        name.title = f.name;
        if (readable) {
          name.type = "button";
          name.classList.add("know-open");
          name.addEventListener("click", () => openContextNote(project.id, f.id).catch(() => toast(tr("Die Notiz konnte nicht geöffnet werden."))));
        }
        row.append(icon("file"), name, ...(!f.has_file && f.name.startsWith("KI/") ? [node("small", "know-ai", tr("KI"))] : []), node("small", "mem-meta", f.has_file && !(f.mime || "").startsWith("text/") ? tr("{0} · Original", formatSize(f.file_size)) : tr("{0} Text", formatSize(f.size))));
        if (f.has_file) {
          const get = node("button", "icon-btn");
          get.type = "button";
          get.title = tr("{0} herunterladen", f.name);
          get.setAttribute("aria-label", tr("{0} herunterladen", f.name));
          get.append(icon("download"));
          get.addEventListener("click", () => downloadProjectFile(project, f));
          row.append(get);
        }
        row.append(confirmButton(tr("{0} entfernen", f.name), async () => {
          try {
            await api(`api/projects/${encodeURIComponent(project.id)}/knowledge/${f.id}`, { method: "DELETE" });
            await draw();
            loadAll().catch(() => {});
          } catch { toast(tr("Entfernen hat nicht geklappt.")); }
        }));
        list.append(row);
      }
      parts.push(list);
      if (data.files.length) parts.push(node("p", "mem-hint", tr("{0} von {1} Dateien · {2} Text von {3}", data.files.length, data.max_files, formatSize(data.chars), formatSize(data.max_chars))));
      body.replaceChildren(...parts);
    };
    draw();
  };
}

async function downloadProjectFile(project, entry) {
  try {
    const response = await fetch(`api/projects/${encodeURIComponent(project.id)}/knowledge/${entry.id}/file`, { credentials: "same-origin", headers: { "X-Requested-With": "ki-chat" } });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const blob = await response.blob();
    await saveFile(entry.name.split("/").pop(), blob, blob.type || "application/octet-stream");
  } catch {
    toast(tr("Der Download hat nicht geklappt."));
  }
}

async function openKnowledge(project) {
  await openSheet({
    title: tr("Kontext: {0}", project.name),
    sub: tr("Dateien und Notizen, aus denen die KI in diesem Projekt nachschlagen darf."),
    ok: tr("Fertig"),
    panel: knowledgePanel(project),
  });
}

// ------------------------------------------------------------------- Skills (eigene Seite)

const SKILL_ACCEPT = ".skill,.zip,.md,text/markdown,text/plain";
const SKILL_MAX = 4 * 1024 * 1024;
// section = Filter der Liste (all | connectors | skills), tab = mine | discover | community, q = gemeinsame Suche, onSearch = wer gerade auf die Suche hört
const skillsUi = { mode: "list", section: "all", tab: "mine", q: "", onSearch: null, search: null, category: "all", sort: "popular", detail: null, preview: null, data: null, status: "", busy: false };

async function openSkills(section = "all") {
  if (!state.me) return;
  setView("skills");
  rememberDetail(section);
  detachRun();
  releaseRecent();
  state.activeId = null;
  rememberActive();
  state.newProject = null;
  state.heldUnread = null;
  renderSide();
  closeMenu();
  setTitle(tr("Plugins"));
  Object.assign(skillsUi, { mode: "list", section, tab: "mine", q: "", onSearch: null, search: null, category: "all", detail: null, preview: null, status: "", busy: false });
  Object.assign(connUi, { id: null, form: null, flow: null, setup: null, detailTab: "overview", category: "all" });
  Object.assign(connUi.registry, { q: "", items: [], next: "", loaded: false, error: "" });
  Object.assign(plUi, { data: null, detail: null, preview: null, result: null, busy: false });
  await loadSkills();
  if (connectorsAvailable()) loadConnectors();
  loadPlugins();
  $("skills").scrollTop = 0;
}

async function loadSkills() {
  try { skillsUi.data = await api("api/skills"); } catch (err) { skillsUi.data = null; skillsUi.status = errorText(err, tr("Die Skills sind gerade nicht erreichbar.")); }
  if (state.view === "skills") renderSkills();
}

function skillsGo(mode, extra = {}) {
  Object.assign(skillsUi, { mode, status: "", ...extra });
  renderSkills();
  $("skills").scrollTop = 0;
  $("skills-wrap").querySelector("h2")?.focus();
}

function renderSkills() {
  const wrap = $("skills-wrap");
  wrap.replaceChildren();
  if (skillsUi.mode === "detail") renderSkillDetail(wrap);
  else if (skillsUi.mode === "write") renderSkillWrite(wrap);
  else if (skillsUi.mode === "preview") renderSkillPreview(wrap);
  else if (skillsUi.mode === "connector") renderConnectorDetail(wrap);
  else if (skillsUi.mode === "connector-form") renderConnectorForm(wrap);
  else if (skillsUi.mode === "connector-setup") renderConnectorSetup(wrap);
  else if (skillsUi.mode === "plugin") renderPluginDetail(wrap);
  else if (skillsUi.mode === "plugin-preview") renderPluginPreview(wrap);
  else if (skillsUi.mode === "plugin-result") renderPluginResult(wrap);
  else renderSkillList(wrap);
}

function skillHead(wrap, title, intro, ...buttons) {
  const head = node("div", "skills-top");
  const heading = node("div", "");
  const h = node("h2", "", title);
  h.tabIndex = -1;
  heading.append(h);
  if (intro) heading.append(node("p", "skills-intro", intro));
  head.append(heading);
  if (buttons.length) {
    const box = node("div", "skills-buttons");
    box.append(...buttons);
    head.append(box);
  }
  wrap.append(head);
}

function skillBack(wrap, label = tr("Zurück zu den Plugins")) {
  const back = node("button", "skills-back");
  back.type = "button";
  back.append(icon("chevron"), node("span", "", label));
  back.addEventListener("click", () => skillsGo("list", { detail: null, preview: null }));
  wrap.append(back);
}

function skillSwitch(s, after) {
  const toggle = node("button", "sched-switch");
  toggle.type = "button";
  toggle.setAttribute("role", "switch");
  toggle.setAttribute("aria-checked", String(s.enabled));
  toggle.setAttribute("aria-label", s.enabled ? tr("{0} ausschalten", s.name) : tr("{0} einschalten", s.name));
  toggle.title = s.enabled ? tr("Ausschalten") : tr("Einschalten");
  toggle.append(node("span", "knob"));
  toggle.addEventListener("click", async (event) => {
    event.stopPropagation();
    try {
      await api(`api/skills/${s.id}`, { method: "PATCH", body: JSON.stringify({ enabled: !s.enabled }) });
      s.enabled = !s.enabled;
      await after();
    } catch { toast(tr("Das hat nicht geklappt.")); }
  });
  return toggle;
}

function skillBadges(s) {
  const row = node("div", "skill-badges");
  if (s.standard) row.append(node("span", "skill-badge", tr("Standard")));
  else if (s.recommended || s.origin === "recommended") row.append(node("span", "skill-badge", s.categoryLabel || tr("empfohlen")));
  else row.append(node("span", "skill-badge" + (s.imported ? " ext" : ""), s.imported ? tr("importiert") : tr("selbst geschrieben")));
  return row;
}

// ---- Liste

function connectorsAvailable() {
  return state.me?.connectors !== false;
}

function canAddConnectors() {
  const can = connUi.data?.can_create;
  return !!can && (can.private || can.global);
}

function resetSearch() {
  skillsUi.q = "";
  if (skillsUi.search) { skillsUi.search.value = ""; skillsUi.search.focus(); }
}

// Plugins, Konnektoren und Skills in einer Liste: oben Suche und Filter (Alle, Konnektoren, Skills), darunter „Meine“ und „Entdecken“
function renderSkillList(wrap) {
  const picker = node("input");
  picker.type = "file";
  picker.accept = SKILL_ACCEPT;
  picker.hidden = true;
  picker.addEventListener("change", async () => {
    const file = picker.files[0];
    picker.value = "";
    if (file) await previewSkillFile(file);
  });
  skillHead(wrap, tr("Plugins"), tr("Hier legst du fest, was die KI zusätzlich kann: Konnektoren zu Diensten, Skills als Anleitungen und Plugins als Pakete aus beidem."), picker);

  const filters = [["all", tr("Alle")], ...(connectorsAvailable() ? [["connectors", tr("Konnektoren")]] : []), ["skills", tr("Skills")]];
  if (!filters.some(([id]) => id === skillsUi.section)) skillsUi.section = "all";
  const section = skillsUi.section;
  const canAdd = canAddConnectors();
  const tabs = [["mine", tr("Meine")]];
  if (section !== "connectors" || canAdd) tabs.push(["discover", tr("Entdecken")]);
  if (section === "connectors" && canAdd) tabs.push(["community", tr("Community")]);
  if (!tabs.some(([id]) => id === skillsUi.tab)) skillsUi.tab = "mine";
  skillsUi.onSearch = null;

  const status = node("p", "skills-status");
  status.setAttribute("role", "status");
  status.textContent = skillsUi.status;
  wrap.append(status);

  const bar = node("div", "skills-bar");
  const tabBox = node("div", "skills-tabs");
  tabBox.setAttribute("role", "tablist");
  for (const [id, label] of tabs) {
    const b = node("button", "skills-tab", label);
    b.type = "button";
    b.setAttribute("role", "tab");
    b.setAttribute("aria-selected", String(skillsUi.tab === id));
    b.addEventListener("click", () => { skillsUi.tab = id; skillsUi.status = ""; renderSkills(); });
    tabBox.append(b);
  }
  bar.append(tabBox);
  wrap.append(bar);

  const add = node("button", "pill primary compact-add");
  add.type = "button";
  add.disabled = skillsUi.busy;
  add.setAttribute("aria-haspopup", "menu");
  add.append(icon("plus"), node("span", "", tr("Hinzufügen")));
  add.addEventListener("click", async () => {
    const entries = [];
    if (section !== "connectors") entries.push(
      { value: "skill-import", icon: "upload", label: tr("Skill importieren") },
      { value: "skill-github", icon: "code", label: tr("Skill von GitHub-Link") },
      { value: "skill-write", icon: "edit", label: tr("Skill selbst schreiben") },
    );
    if (section !== "skills" && connectorsAvailable() && canAdd) entries.push(
      { value: "conn-catalog", icon: "stack", label: tr("Konnektor aus dem Katalog") },
      { value: "conn-registry", icon: "globe", label: tr("Konnektor im Register suchen") },
      { value: "conn-own", icon: "bolt", label: tr("Konnektor selbst eintragen") },
    );
    if (section === "all") entries.push({ value: "plugin-github", icon: "link", label: tr("Plugin von GitHub-Link") });
    const choice = wideScreen() ? await openPopover(add, entries) : await openSheet({ title: tr("Hinzufügen"), items: entries });
    if (choice === "skill-import") picker.click();
    else if (choice === "skill-github") await previewSkillGithub();
    else if (choice === "skill-write") skillsGo("write");
    else if (choice === "conn-catalog") { skillsUi.section = "connectors"; skillsUi.tab = "discover"; renderSkills(); }
    else if (choice === "conn-registry") { skillsUi.section = "connectors"; skillsUi.tab = "community"; renderSkills(); }
    else if (choice === "conn-own") connForm(null);
    else if (choice === "plugin-github") await pluginGithub();
  });
  const placeholder = skillsUi.tab === "community" ? tr("Im Register suchen")
    : { all: tr("Plugins, Konnektoren und Skills durchsuchen"), connectors: tr("Konnektoren durchsuchen"), skills: tr("Skills durchsuchen") }[section];
  const tools = node("div", "skills-toolbar");
  const search = searchInput(placeholder, skillsUi.q);
  skillsUi.search = search;
  search.addEventListener("input", () => { skillsUi.q = search.value; skillsUi.onSearch?.(); });
  const searchBox = node("label", "skills-search");
  searchBox.append(icon("search"), search);
  const kinds = node("div", "seg small");
  kinds.setAttribute("role", "group");
  kinds.setAttribute("aria-label", tr("Art"));
  for (const [id, label] of filters) {
    const b = node("button", "", label);
    b.type = "button";
    b.setAttribute("aria-pressed", String(section === id));
    b.addEventListener("click", () => { skillsUi.section = id; skillsUi.category = "all"; skillsUi.status = ""; rememberDetail(id); renderSkills(); });
    kinds.append(b);
  }
  tools.append(searchBox, kinds, add);
  wrap.append(tools);

  const body = node("div", "skills-body");
  wrap.append(body);
  if (skillsUi.tab === "community") renderConnCommunity(body);
  else if (skillsUi.tab === "discover") renderDiscoverTab(body);
  else renderMineTab(body);
  wrap.append(node("p", "skills-note", tr("Ein Plugin legt Skills und Konnektoren an; beim Entfernen verschwindet nur, was es selbst angelegt hat. Was ein Konnektor liefert (Mails, Dokumente, Tickets) und importierte Skills gelten als fremder Inhalt: Danach fragt die KI vor Änderungen in Home Assistant oder bei GitHub und vor Bildern bei dir nach. Skripte in Skills werden nie ausgeführt.")));
}

// ---- Meine: alles, was hinzugefügt wurde (Plugins nur unter „Alle“)

function renderMineTab(wrap) {
  const f = skillsUi.section;
  const wantSkills = f !== "connectors";
  const wantConns = f !== "skills" && connectorsAvailable();
  const wantPlugins = f === "all";
  const canAdd = canAddConnectors();
  const skills = wantSkills ? skillsUi.data : null;
  const conns = wantConns ? connUi.data : null;
  const plugins = wantPlugins ? plUi.data : null;
  wrap.append(node("p", "skills-hint", {
    all: tr("Alles, was du hinzugefügt hast: Plugins, Konnektoren und Skills."),
    connectors: tr("Konnektoren verbinden die KI mit Diensten außerhalb von Home Assistant, zum Beispiel Mail, Kalender oder dein Überwachungssystem."),
    skills: tr("Diese Skills gelten in allen deinen Chats. Die KI nimmt eines von selbst, wenn die Aufgabe zur Beschreibung passt."),
  }[f]));
  const waiting = (wantSkills && !skills && !skillsUi.status) || (wantConns && !conns && connUi.loading) || (wantPlugins && !plugins && plUi.loading);
  if ((wantSkills && !skills && f === "skills") || (wantConns && !conns && f === "connectors") || (!skills && !conns && !plugins)) {
    wrap.append(node("p", "mem-empty", waiting ? tr("Lädt …") : (f === "connectors" ? connUi.error : skillsUi.status) || tr("Die Liste ist gerade nicht erreichbar.")));
    return;
  }
  const count = node("p", "skills-count");
  count.setAttribute("role", "status");
  const body = node("div", "skills-mine");
  wrap.append(count, body);

  const update = () => {
    const q = skillsUi.q;
    const parts = [];
    if (plugins) parts.push({ key: "plugins", title: tr("Plugins"), have: plugins.mine.length, cards: plugins.mine.filter((p) => wordsMatch(q, `${p.name} ${p.description}`)).map((p) => pluginCard(p, "mine")) });
    if (conns) parts.push({ key: "connectors", title: tr("Konnektoren"), have: conns.items.length, cards: conns.items.filter((c) => wordsMatch(q, `${c.name} ${c.description} ${connStatusLabel(c)}`)).map(connCard) });
    if (skills) parts.push({ key: "skills", title: tr("Skills"), have: skills.skills.length, cards: skills.skills.filter((x) => wordsMatch(q, `${x.name} ${x.description}`)).map(skillCard) });
    if (skills && f === "skills") {
      const std = skills.standard.filter((x) => wordsMatch(q, `${x.label} ${x.name} ${x.description}`));
      parts.push({ key: "standard", title: tr("Standard"), hint: tr("Mitgeliefert und immer an. Deine eigenen Skills gehen ihnen vor, wenn sie zur Aufgabe passen."), have: 0, cards: std.map((x) => skillCard({ ...x, standard: true })) });
    }
    const shown = parts.reduce((n, x) => n + x.cards.length, 0);
    const have = parts.reduce((n, x) => n + x.have, 0);
    body.replaceChildren();
    count.textContent = q.trim() ? trn(shown, "1 Treffer", "{0} Treffer") : "";
    if (q.trim() && !shown) {
      body.append(connEmpty(tr("Nichts gefunden."), tr("Versuch es mit einem anderen Wort."), connResetButton(() => { resetSearch(); update(); })));
      return;
    }
    if (!have && !q.trim() && !shown) {
      const go = node("button", "pill ghost", tr("Entdecken"));
      go.type = "button";
      go.addEventListener("click", () => { skillsUi.tab = "discover"; renderSkills(); });
      if (f === "connectors") body.append(canAdd
        ? connEmpty(tr("Noch kein Konnektor."), tr("Such dir bei „Entdecken“ einen Dienst aus oder trage über „Hinzufügen“ einen eigenen MCP-Server ein."), go)
        : connEmpty(tr("Noch kein Konnektor."), tr("Die Administration hat noch keinen Konnektor für alle freigegeben.")));
      else if (f === "skills") body.append(connEmpty(tr("Noch keine eigenen Skills."), tr("Importiere eine SKILL.md oder ein .skill, schreibe selbst eines oder such dir bei „Entdecken“ eines aus."), go));
      else body.append(connEmpty(tr("Noch nichts hinzugefügt."), tr("Such dir bei „Entdecken“ ein Plugin, einen Dienst oder ein Skill aus, oder lege über „Hinzufügen“ eigene an."), go));
      return;
    }
    for (const part of parts) {
      if (!part.cards.length) continue;
      if (f === "all" || part.key === "standard") body.append(node("h3", "skills-section", part.title));
      if (part.hint) body.append(node("p", "skills-hint", part.hint));
      const grid = node("div", "skills-grid");
      grid.append(...part.cards);
      body.append(grid);
    }
  };
  skillsUi.onSearch = update;
  update();
}

// ---- Entdecken: je Art ein Katalog, unter „Alle“ die Anfänge aller drei

function renderDiscoverTab(wrap) {
  const f = skillsUi.section;
  if (f === "connectors") { renderConnDiscover(wrap); return; }
  if (f === "skills") {
    if (!skillsUi.data) { wrap.append(node("p", "mem-empty", skillsUi.status || tr("Die Skills sind gerade nicht erreichbar."))); return; }
    renderDiscover(wrap, skillsUi.data);
    return;
  }
  renderDiscoverAll(wrap);
}

function renderDiscoverAll(wrap) {
  wrap.append(node("p", "skills-hint", tr("Plugins (Pakete aus Skills und Konnektoren), Dienste und Skills zum Hinzufügen. Zu jeder Art siehst du die ersten; „Alle anzeigen“ öffnet die ganze Liste.")));
  const showConns = connectorsAvailable() && canAddConnectors();
  if (showConns && !connUi.catalog && !connUi.catalogError) loadConnCatalog();
  const count = node("p", "skills-count");
  count.setAttribute("role", "status");
  const body = node("div", "skills-mine");
  wrap.append(count, body);

  const update = () => {
    const q = skillsUi.q;
    const parts = [];
    if (plUi.data) {
      const items = plUi.data.catalog.map((p) => ({ ...p, haystack: `${p.label} ${p.summary} ${p.skills.map((x) => x.label).join(" ")} ${p.connectors.map((c) => c.label).join(" ")}` }));
      parts.push({ key: "plugins", title: tr("Plugins"), hits: items.filter((p) => wordsMatch(q, p.haystack)), card: (p) => pluginCard(p, "catalog") });
    }
    if (showConns && connUi.catalog) {
      const cats = new Map(connUi.catalog.categories.map((c) => [c.id, c.label]));
      const have = new Map(connUi.data.items.filter((c) => c.catalog_id).map((c) => [c.catalog_id, c]));
      const items = connUi.catalog.connectors.map((e) => ({ ...e, categoryLabel: cats.get(e.category) || "", haystack: `${e.label} ${e.provider} ${e.summary} ${cats.get(e.category) || ""}` }))
        .sort((a, b) => a.label.localeCompare(b.label, kiLocale));
      parts.push({ key: "connectors", title: tr("Konnektoren"), hits: items.filter((e) => wordsMatch(q, e.haystack)), card: (e) => connCatalogCard(e, have.get(e.id)) });
    }
    if (skillsUi.data) {
      const cats = new Map(skillsUi.data.categories.map((c) => [c.id, c.label]));
      const items = skillsUi.data.recommended.map((x) => ({ ...x, recommended: true, categoryLabel: cats.get(x.category) || "", haystack: `${x.label} ${x.name} ${x.summary} ${cats.get(x.category) || ""}` }))
        .sort((a, b) => (b.installs || 0) - (a.installs || 0) || a.label.localeCompare(b.label, kiLocale));
      parts.push({ key: "skills", title: tr("Skills"), hits: items.filter((x) => wordsMatch(q, x.haystack)), card: skillCard });
    }
    body.replaceChildren();
    const total = parts.reduce((n, x) => n + x.hits.length, 0);
    count.textContent = q.trim() ? trn(total, "1 Treffer", "{0} Treffer") : "";
    if (!parts.length) { body.append(node("p", "mem-empty", plUi.loading || connUi.catalogLoading ? tr("Lädt …") : plUi.error || tr("Die Liste ist gerade nicht erreichbar."))); return; }
    if (!total) { body.append(connEmpty(tr("Nichts gefunden."), tr("Versuch es mit einem anderen Wort."), connResetButton(() => { resetSearch(); update(); }))); return; }
    for (const part of parts) {
      if (!part.hits.length) continue;
      const limit = part.key === "plugins" ? part.hits.length : q.trim() ? 12 : 6;  // Plugins gibt es nur unter „Alle“, dort immer vollständig
      body.append(node("h3", "skills-section", part.title));
      const grid = node("div", "skills-grid");
      for (const item of part.hits.slice(0, limit)) grid.append(part.card(item));
      body.append(grid);
      if (part.hits.length > limit) {
        const more = node("button", "pill ghost", tr("Alle {0} anzeigen", part.hits.length));
        more.type = "button";
        more.addEventListener("click", () => { skillsUi.section = part.key; renderSkills(); });
        body.append(more);
      }
    }
  };
  skillsUi.onSearch = update;
  update();
}

// ---- Plugins: Pakete aus Skills und Konnektoren zu einem Thema

const plUi = { data: null, loading: false, error: "", detail: null, preview: null, result: null, busy: false };

async function loadPlugins() {
  plUi.loading = true;
  try { plUi.data = await api("api/plugins"); plUi.error = ""; } catch (err) { plUi.data = null; plUi.error = errorText(err, tr("Die Plugins sind gerade nicht erreichbar.")); }
  plUi.loading = false;
  if (state.view === "skills") renderSkills();
}

function plStateText(state) {
  return {
    added: tr("Hinzugefügt"), present: tr("Schon da"), missing: tr("Fehlt noch"), taken: tr("Name belegt, dein eigenes bleibt"),
    limit: tr("Grenze erreicht"), setup: tr("Eigene App nötig"), no_rights: tr("Dafür fehlt dir das Recht"), no_access: tr("Nicht freigegeben"),
    failed: tr("Hat nicht geklappt"), replaces: tr("Wird ersetzt"), new: tr("Neu"),
  }[state] || state;
}

function plCounts(skills, connectors) {
  return `${trn(skills, "1 Skill", "{0} Skills")} · ${trn(connectors, "1 Konnektor", "{0} Konnektoren")}`;
}

function pluginCard(p, kind) {
  const mine = kind === "mine";
  const name = mine ? p.name : p.label;
  const card = node("article", "skill-card");
  const top = node("div", "skill-card-top");
  const open = node("button", "skill-open", name);
  open.type = "button";
  const go = () => pluginOpen(kind, p.id);
  open.addEventListener("click", go);
  const who = node("div", "skill-card-id");
  who.append(tile(mine && p.kind === "imported" ? "code" : p.icon || "stack", name), open);
  top.append(who);
  const badges = node("div", "skill-badges");
  if (mine) {
    badges.append(node("span", "skill-badge" + (p.kind === "imported" ? " ext" : ""), p.kind === "imported" ? tr("von GitHub") : tr("aus dem Katalog")));
    if (p.missing) badges.append(node("span", "skill-badge off", trn(p.missing, "1 Teil fehlt", "{0} Teile fehlen")));
  } else if (p.installed) badges.append(node("span", "skill-badge" + (p.complete ? "" : " off"), p.complete ? tr("Hinzugefügt") : tr("Unvollständig")));
  card.append(top, badges, node("p", "skill-desc", mine ? p.description || tr("Ohne Beschreibung.") : p.summary));
  card.append(node("small", "mem-meta", mine ? plCounts(p.skills.length, p.connectors.length) : plCounts(p.skills.length, p.connectors.length)));
  if (!mine) {
    const row = node("div", "skill-add");
    if (p.installed && p.complete) row.append(node("span", "skill-added", tr("Schon hinzugefügt")));
    else {
      const add = node("button", "pill primary", p.installed ? tr("Fehlendes ergänzen") : tr("Hinzufügen"));
      add.type = "button";
      add.addEventListener("click", (event) => { event.stopPropagation(); pluginOpen(kind, p.id); });
      row.append(add);
    }
    card.append(row);
  }
  card.addEventListener("click", (event) => { if (!event.target.closest("button")) go(); });
  return card;
}

function pluginOpen(kind, id) {
  plUi.detail = { kind, id };
  skillsGo("plugin");
}

function pluginRow(parts, name, stateKey, extra, stateText) {
  const row = node("li", "pl-row");
  if (parts) row.append(parts);
  const text = node("span", "pl-name", name);
  row.append(text);
  if (stateKey) row.append(node("span", "pl-state " + stateKey, stateText || plStateText(stateKey)));
  if (extra) row.append(extra);
  return row;
}

function pluginHints(data, hasConnectors) {
  const box = [];
  if (!hasConnectors) return box;
  if (!data.connector_access) box.push(node("p", "skills-warn", tr("Konnektoren sind für dich nicht freigegeben. Es kommen nur die Skills mit.")));
  else if (!data.can_connectors) box.push(node("p", "skills-warn", tr("Du darfst keine eigenen Konnektoren anlegen. Es kommen nur die Skills mit.")));
  return box;
}

function renderPluginDetail(wrap) {
  const data = plUi.data;
  const d = plUi.detail;
  const list = d && data ? (d.kind === "mine" ? data.mine : data.catalog) : [];
  const p = list.find((x) => x.id === d?.id);
  skillBack(wrap, tr("Zurück zu den Plugins"));
  if (!p) { wrap.append(node("p", "mem-empty", tr("Dieses Plugin gibt es nicht mehr."))); return; }
  const mine = d.kind === "mine";
  skillHead(wrap, mine ? p.name : p.label, mine ? p.description : p.summary);
  const panel = node("section", "skills-panel");
  panel.append(node("p", "skills-label", trn(p.skills.length, "1 Skill", "{0} Skills")));
  const skills = node("ul", "pl-list");
  for (const s of p.skills) skills.append(pluginRow(null, mine ? s.name : s.label, mine ? (s.present ? "present" : "missing") : s.state));
  panel.append(skills.children.length ? skills : node("p", "skills-hint", tr("Keine.")));
  panel.append(node("p", "skills-label", trn(p.connectors.length, "1 Konnektor", "{0} Konnektoren")));
  const conns = node("ul", "pl-list");
  for (const c of p.connectors) {
    let open = null;
    let stateKey;
    let stateText = "";
    if (mine) {
      stateKey = c.connector_id ? (c.status === "ok" ? "added" : "present") : "missing";
      if (c.connector_id) {
        stateText = connStatusLabel(c);
        open = node("button", "mem-link", tr("Öffnen"));
        open.type = "button";
        open.addEventListener("click", () => { skillsUi.section = "connectors"; connOpen(c.connector_id); loadConnectors(); });
      }
    } else stateKey = c.state;
    conns.append(pluginRow(connTile({ label: c.label || c.name, icon: c.icon }), c.label || c.name, stateKey, open, stateText));
  }
  panel.append(conns.children.length ? conns : node("p", "skills-hint", tr("Keine.")));
  for (const h of pluginHints(data, p.connectors.length > 0)) panel.append(h);
  if (mine && p.source) panel.append(node("p", "skills-hint", tr("Quelle: {0}", p.source)));
  if (mine && p.notes?.length) {
    const notes = node("ul", "skills-files");
    for (const n of p.notes) notes.append(node("li", "", n));
    panel.append(node("p", "skills-label", tr("Nicht übernommen:")), notes);
  }
  if (!mine && p.connectors.some((c) => c.state === "setup")) panel.append(node("p", "skills-hint", tr("Für Google-Dienste brauchst du eine eigene Google-App. Die Anleitung steht bei den Konnektoren unter „Entdecken“.")));
  const foot = node("div", "skills-buttons");
  if (mine) {
    foot.append(node("span", "pl-remove-hint", tr("Entfernt nur, was dieses Plugin selbst angelegt hat ({0}).", plCounts(p.added.skills, p.added.connectors))));
    foot.append(confirmButton(tr("{0} entfernen", p.name), async () => {
      try {
        const out = await api(`api/plugins/${p.id}`, { method: "DELETE" });
        toast(tr("„{0}“ entfernt ({1}).", p.name, plCounts(out.skills, out.connectors)));
        skillsGo("list", { detail: null });
        await Promise.all([loadPlugins(), loadSkills()]);
        if (connUi.data) loadConnectors();
      } catch (err) { toast(errorText(err, tr("Entfernen hat nicht geklappt."))); }
    }));
  } else if (!(p.installed && p.complete)) {
    const add = node("button", "pill primary", p.installed ? tr("Fehlendes ergänzen") : tr("Hinzufügen"));
    add.type = "button";
    add.addEventListener("click", () => pluginInstall(p, add));
    foot.append(add);
  } else foot.append(node("span", "skill-added", tr("Schon hinzugefügt")));
  panel.append(foot);
  wrap.append(panel);
}

async function pluginInstall(entry, button) {
  button.disabled = true;
  try {
    const result = await api(`api/plugins/catalog/${encodeURIComponent(entry.id)}`, { method: "POST" });
    plUi.result = { name: entry.label, ...result };
    skillsUi.tab = "mine";
    skillsGo("plugin-result");
    await Promise.all([loadPlugins(), loadSkills()]);
    if (connUi.data) loadConnectors();
  } catch (err) { toast(errorText(err, tr("Hinzufügen hat nicht geklappt."))); button.disabled = false; }
}

function renderPluginResult(wrap) {
  const r = plUi.result;
  skillBack(wrap, tr("Zurück zu den Plugins"));
  if (!r) { wrap.append(node("p", "mem-empty", tr("Dieses Plugin gibt es nicht mehr."))); return; }
  skillHead(wrap, tr("„{0}“ ist hinzugefügt", r.name), tr("Das ist passiert:"));
  const panel = node("section", "skills-panel");
  if (r.skills.length) {
    panel.append(node("p", "skills-label", trn(r.skills.length, "1 Skill", "{0} Skills")));
    const skills = node("ul", "pl-list");
    for (const s of r.skills) skills.append(pluginRow(null, s.label || s.name, s.state));
    panel.append(skills);
  }
  if (r.connectors.length) {
    panel.append(node("p", "skills-label", trn(r.connectors.length, "1 Konnektor", "{0} Konnektoren")));
    const conns = node("ul", "pl-list");
    for (const c of r.connectors) {
      const row = pluginRow(connTile({ label: c.label || c.name, icon: c.icon }), c.label || c.name, c.state);
      if (c.message) row.append(node("small", "pl-msg", c.message));
      conns.append(row);
    }
    panel.append(conns);
    const added = r.connectors.some((c) => c.state === "added");
    const setup = r.connectors.some((c) => c.state === "setup");
    if (added) panel.append(node("p", "skills-hint", tr("Die neuen Konnektoren sind noch nicht verbunden. Das machst du bei den Konnektoren mit einem Klick.")));
    if (setup) panel.append(node("p", "skills-hint", tr("Für Google-Dienste brauchst du eine eigene Google-App. Die Anleitung steht bei den Konnektoren unter „Entdecken“.")));
    if (added || setup) {
      const foot = node("div", "skills-buttons");
      const go = node("button", "pill primary", tr("Zu den Konnektoren"));
      go.type = "button";
      go.addEventListener("click", () => {
        skillsUi.section = "connectors";
        skillsUi.tab = added ? "mine" : "discover";
        skillsGo("list");
        loadConnectors();
      });
      foot.append(go);
      panel.append(foot);
    }
  }
  wrap.append(panel);
}

// ---- Claude-Plugin von einem GitHub-Link

async function pluginGithub() {
  if (plUi.busy) return;
  const url = await openSheet({
    title: tr("Plugin von GitHub holen"),
    sub: tr("Link zu einem öffentlichen Plugin-Ordner, zum Beispiel https://github.com/besitzer/repo/tree/main/plugins/name. Übernommen werden nur Skills und Server-Adressen; Befehle, Unteragenten und Skripte nie. Gespeichert wird erst nach der Vorschau."),
    label: tr("GitHub-Link"), value: "", placeholder: "https://github.com/…", ok: tr("Holen"), maxLength: 500,
  });
  if (!url) return;
  plUi.busy = true;
  skillsUi.status = tr("Hole das Plugin von GitHub …");
  renderSkills();
  try {
    const preview = await api("api/plugins/github", { method: "POST", body: JSON.stringify({ url }) });
    plUi.busy = false;
    plUi.preview = preview;
    plUi.pick = {
      skills: new Set(preview.skills.filter((s) => s.state !== "taken").map((s) => s.name)),
      servers: new Map(preview.servers.map((s) => [s.name, { on: !s.present && preview.can_connectors, auth: s.auth }])),
    };
    skillsGo("plugin-preview");
  } catch (err) {
    plUi.busy = false;
    skillsUi.status = errorText(err, tr("Das Plugin konnte nicht von GitHub geholt werden."));
    renderSkills();
  }
}

const PL_AUTH = () => [["none", tr("Keine Anmeldung")], ["bearer", tr("Token (Bearer)")], ["header", tr("Schlüssel in einem Header")], ["oauth", tr("Anmeldung beim Dienst (OAuth)")]];

function renderPluginPreview(wrap) {
  const p = plUi.preview;
  const pick = plUi.pick;
  if (!p || !pick) { skillBack(wrap, tr("Zurück zu den Plugins")); return; }
  skillBack(wrap, tr("Abbrechen"));
  skillHead(wrap, p.name, p.description || tr("So sieht das Plugin aus. Es wird erst nach „Hinzufügen“ gespeichert."));
  const panel = node("section", "skills-panel");
  const add = node("button", "pill primary", tr("Hinzufügen"));
  add.type = "button";
  const refresh = () => { add.disabled = plUi.busy || (!pick.skills.size && ![...pick.servers.values()].some((s) => s.on)); };

  panel.append(node("p", "skills-label", trn(p.skills.length, "1 Skill", "{0} Skills")));
  const skills = node("ul", "pl-list");
  for (const s of p.skills) {
    const row = node("li", "pl-row");
    const label = node("label", "pl-pick");
    const box = node("input");
    box.type = "checkbox";
    box.checked = pick.skills.has(s.name);
    box.disabled = s.state === "taken";
    box.addEventListener("change", () => { if (box.checked) pick.skills.add(s.name); else pick.skills.delete(s.name); refresh(); });
    const text = node("span", "pl-name");
    text.append(node("b", "", s.name), node("small", "mem-meta", s.description));
    label.append(box, text);
    row.append(label, node("span", "pl-state " + s.state, plStateText(s.state)));
    for (const w of s.warnings) row.append(node("small", "pl-msg", w));
    skills.append(row);
  }
  panel.append(p.skills.length ? skills : node("p", "skills-hint", tr("Keine.")));

  panel.append(node("p", "skills-label", trn(p.servers.length, "1 Konnektor (Server-Adresse)", "{0} Konnektoren (Server-Adressen)")));
  const servers = node("ul", "pl-list");
  for (const s of p.servers) {
    const cfg = pick.servers.get(s.name);
    const row = node("li", "pl-row");
    const label = node("label", "pl-pick");
    const box = node("input");
    box.type = "checkbox";
    box.checked = cfg.on;
    box.disabled = s.present || !p.can_connectors;
    box.addEventListener("change", () => { cfg.on = box.checked; refresh(); });
    const text = node("span", "pl-name");
    text.append(node("b", "", s.name), node("small", "mem-meta pl-url", s.url));
    label.append(box, text);
    row.append(label);
    if (s.present) row.append(node("span", "pl-state present", plStateText("present")));
    else if (!s.catalog_id) {
      const sel = node("select", "field pl-auth");
      sel.setAttribute("aria-label", tr("Anmeldung für {0}", s.name));
      for (const [value, text2] of PL_AUTH()) {
        const o = node("option", "", text2);
        o.value = value;
        sel.append(o);
      }
      sel.value = cfg.auth;
      sel.addEventListener("change", () => { cfg.auth = sel.value; });
      row.append(sel);
    } else row.append(node("span", "pl-state present", tr("Aus dem Katalog bekannt")));
    servers.append(row);
  }
  panel.append(p.servers.length ? servers : node("p", "skills-hint", tr("Keine.")));
  if (p.servers.length && !p.can_connectors) panel.append(node("p", "skills-warn", tr("Du darfst keine eigenen Konnektoren anlegen. Es kommen nur die Skills mit.")));
  if (p.servers.some((s) => !s.present && !s.catalog_id)) panel.append(node("p", "skills-hint", tr("Die Anmeldeart ist geraten. Stimmt sie nicht, kannst du sie später beim Konnektor ändern.")));

  const left = [...(p.notes || []), ...p.skipped.map((s) => `${s.name}: ${s.reason}`)];
  if (left.length) {
    const list = node("ul", "skills-files");
    for (const n of left.slice(0, 20)) list.append(node("li", "", n));
    panel.append(node("p", "skills-label", tr("Nicht übernommen:")), list);
  }
  if (p.ignored?.length) {
    const list = node("ul", "skills-files");
    for (const n of p.ignored) list.append(node("li", "", n));
    panel.append(node("p", "skills-label", tr("Gibt es im Plugin, wird aber nie geladen:")), list);
  }
  if (p.source) panel.append(node("p", "skills-hint", tr("Quelle: {0}", p.source)));
  if (p.replaces) panel.append(node("p", "skills-warn", tr("Dieses Plugin hast du schon. Es wird aktualisiert.")));
  panel.append(node("p", "skills-hint", tr("Skills und Konnektoren aus einem fremden Plugin gelten als fremder Inhalt. Hat die KI einen genutzt, fragt sie vor Änderungen in Home Assistant oder bei GitHub und vor Bildern erst bei dir nach.")));

  const foot = node("div", "skills-buttons");
  const cancel = node("button", "pill ghost", tr("Abbrechen"));
  cancel.type = "button";
  cancel.addEventListener("click", () => skillsGo("list", { preview: null }));
  add.addEventListener("click", async () => {
    plUi.busy = true;
    refresh();
    try {
      const body = {
        data: p.data, source: p.source, skills: [...pick.skills],
        servers: p.servers.filter((s) => pick.servers.get(s.name)?.on).map((s) => ({ name: s.name, auth: pick.servers.get(s.name).auth })),
      };
      const result = await api("api/plugins/import", { method: "POST", body: JSON.stringify(body) });
      plUi.busy = false;
      plUi.result = { name: p.name, skills: result.skills, connectors: result.connectors };
      plUi.preview = null;
      skillsUi.tab = "mine";
      skillsGo("plugin-result");
      await Promise.all([loadPlugins(), loadSkills()]);
      if (connUi.data) loadConnectors();
    } catch (err) { plUi.busy = false; toast(errorText(err, tr("Hinzufügen hat nicht geklappt."))); refresh(); }
  });
  refresh();
  foot.append(add, cancel);
  panel.append(foot);
  wrap.append(panel);
}

// Entdecken: Suche, Kategorien und Sortierung über die mitgelieferten Skills
function renderDiscover(wrap, data) {
  wrap.append(node("p", "skills-hint", tr("Geprüfte Skills, mitgeliefert und frei nutzbar. Mit „Hinzufügen“ landen sie bei „Meine“; dort kannst du sie jederzeit ausschalten oder entfernen.")));
  const cats = new Map(data.categories.map((c) => [c.id, c.label]));
  const all = data.recommended.map((s) => ({ ...s, recommended: true, categoryLabel: cats.get(s.category) || "", haystack: `${s.label} ${s.name} ${s.summary} ${cats.get(s.category) || ""}` }));

  const controls = node("div", "skills-filter sort-only");
  const sort = node("select", "field");
  sort.setAttribute("aria-label", tr("Sortierung"));
  for (const [id, label] of [["popular", tr("Beliebteste")], ["az", tr("A bis Z")]]) {
    const o = node("option", "", label);
    o.value = id;
    sort.append(o);
  }
  sort.value = skillsUi.sort;
  controls.append(sort);
  const chips = node("div", "skills-cats");
  chips.setAttribute("role", "group");
  chips.setAttribute("aria-label", tr("Kategorien"));
  const count = node("p", "skills-count");
  count.setAttribute("role", "status");
  const grid = node("div", "skills-grid");
  wrap.append(controls, chips, count, grid);

  const update = () => {
    const hits = all.filter((s) => wordsMatch(skillsUi.q, s.haystack));
    const per = new Map();
    for (const s of hits) per.set(s.category, (per.get(s.category) || 0) + 1);
    if (skillsUi.category !== "all" && !cats.has(skillsUi.category)) skillsUi.category = "all";
    chips.replaceChildren();
    for (const [id, label] of [["all", tr("Alle")], ...cats]) {
      const n = id === "all" ? hits.length : per.get(id) || 0;
      const chip = node("button", "skills-cat", `${label} · ${n.toLocaleString(kiLocale)}`);
      chip.type = "button";
      chip.setAttribute("aria-pressed", String(skillsUi.category === id));
      if (!n && skillsUi.category !== id) chip.disabled = true;
      chip.addEventListener("click", () => { skillsUi.category = id; update(); });
      chips.append(chip);
    }
    const shown = hits.filter((s) => skillsUi.category === "all" || s.category === skillsUi.category);
    shown.sort(skillsUi.sort === "az"
      ? (a, b) => a.label.localeCompare(b.label, kiLocale)
      : (a, b) => (b.installs || 0) - (a.installs || 0) || a.label.localeCompare(b.label, kiLocale));
    grid.replaceChildren();
    if (!shown.length) {
      const none = node("div", "skills-empty");
      none.append(node("p", "", tr("Nichts gefunden.")), node("p", "skills-hint", tr("Versuch es mit einem anderen Wort oder wähle eine andere Kategorie.")), connResetButton(() => { skillsUi.category = "all"; resetSearch(); update(); }));
      grid.append(none);
      return;
    }
    for (const s of shown) grid.append(skillCard(s));
  };
  skillsUi.onSearch = update;
  sort.addEventListener("change", () => { skillsUi.sort = sort.value; update(); });
  update();
}

function skillSource(s) {
  const by = tr("von {0}", s.author);
  return by;
}

// Symbol je Kategorie (empfohlene Skills); eigene und importierte Skills haben das Skill-Symbol, die Standard-Skills den Stift
const SKILL_ICONS = { marketing: "megaphone", design: "pen", office: "file", tech: "code", data: "chart", product: "cube", support: "headset", people: "users" };

function skillIcon(s) {
  if (s.standard) return "stack";
  return SKILL_ICONS[s.category] || "skill";
}

function skillCard(s) {
  const card = node("article", "skill-card" + (s.enabled === false ? " off" : ""));
  const top = node("div", "skill-card-top");
  const open = node("button", "skill-open", s.standard || s.recommended ? s.label : s.name);
  open.type = "button";
  open.addEventListener("click", () => openSkillDetail(s));
  const who = node("div", "skill-card-id");
  who.append(tile(skillIcon(s)), open);
  top.append(who);
  if (!s.standard && !s.recommended) top.append(skillSwitch(s, renderSkills));
  card.append(top, skillBadges(s), node("p", "skill-desc", s.recommended ? s.summary : s.description));
  if (s.recommended) card.append(node("small", "mem-meta", skillSource(s)), skillAddRow(s));
  if (!s.standard && !s.recommended) card.append(node("small", "mem-meta", `${trn(s.files, "1 Datei", "{0} Dateien")} · ${tr("{0} Text", formatSize(s.size))}`));
  card.addEventListener("click", (event) => { if (!event.target.closest("button")) openSkillDetail(s); });
  return card;
}

// Empfohlene Skills: Hinzufügen mit einem Klick (die Skills sind mitgeliefert und geprüft)
async function addRecommended(s, button) {
  button.disabled = true;
  try {
    await api(`api/skills/recommended/${encodeURIComponent(s.id)}`, { method: "POST" });
    toast(tr("Skill „{0}“ hinzugefügt.", s.label));
    await loadSkills();
    const fresh = skillsUi.data?.recommended.find((r) => r.id === s.id);
    if (skillsUi.mode === "detail" && fresh) openSkillDetail({ ...fresh, recommended: true, categoryLabel: s.categoryLabel });
  } catch (err) { toast(errorText(err, tr("Hinzufügen hat nicht geklappt."))); button.disabled = false; }
}

function skillAddRow(s) {
  const row = node("div", "skill-add");
  if (s.installed) { row.append(node("span", "skill-added", tr("Schon hinzugefügt"))); return row; }
  if (s.taken) { row.append(node("span", "skill-added", tr("Ein Skill mit diesem Namen gibt es schon."))); return row; }
  const add = node("button", "pill primary", tr("Hinzufügen"));
  add.type = "button";
  add.addEventListener("click", (event) => { event.stopPropagation(); addRecommended(s, add); });
  row.append(add);
  return row;
}

// ---- Import mit Vorschau

async function previewSkillFile(file) {
  if (skillsUi.busy) return;
  if (file.size > SKILL_MAX) { skillsUi.status = tr("„{0}“ ist zu groß (höchstens {1} MB).", file.name, SKILL_MAX / 1024 / 1024); renderSkills(); return; }
  skillsUi.busy = true;
  skillsUi.status = tr("Prüfe {0} …", file.name);
  renderSkills();
  try {
    const data = await toBase64(file);
    const preview = await api("api/skills/preview", { method: "POST", body: JSON.stringify({ name: file.name, data }) });
    skillsUi.busy = false;
    skillsGo("preview", { preview: { ...preview, data, file: file.name } });
  } catch (err) {
    skillsUi.busy = false;
    skillsUi.status = `${file.name}: ${errorText(err, tr("Das Skill konnte nicht gelesen werden."))}`;
    renderSkills();
  }
}

// Skill von einem öffentlichen GitHub-Link holen; danach dieselbe Vorschau wie beim Hochladen
async function previewSkillGithub() {
  if (skillsUi.busy) return;
  const url = await openSheet({
    title: tr("Skill von GitHub holen"),
    sub: tr("Link zu einem öffentlichen Skill-Ordner, zum Beispiel https://github.com/besitzer/repo/tree/main/skills/name. Gespeichert wird erst nach der Vorschau."),
    label: tr("GitHub-Link"), value: "", placeholder: "https://github.com/…", ok: tr("Holen"), maxLength: 500,
  });
  if (!url) return;
  skillsUi.busy = true;
  skillsUi.status = tr("Hole das Skill von GitHub …");
  renderSkills();
  try {
    const preview = await api("api/skills/github", { method: "POST", body: JSON.stringify({ url }) });
    skillsUi.busy = false;
    skillsGo("preview", { preview });
  } catch (err) {
    skillsUi.busy = false;
    skillsUi.status = errorText(err, tr("Das Skill konnte nicht von GitHub geholt werden."));
    renderSkills();
  }
}

function renderSkillPreview(wrap) {
  const p = skillsUi.preview;
  skillBack(wrap, tr("Abbrechen"));
  skillHead(wrap, p.name, tr("So sieht das Skill aus. Es wird erst nach „Hinzufügen“ gespeichert."));
  const card = node("section", "skills-panel");
  card.append(node("p", "skills-label", tr("Beschreibung (so sieht die KI es)")), node("p", "skill-desc full", p.description));
  card.append(node("p", "skills-label", tr("Inhalt")));
  const files = node("ul", "skills-files");
  for (const f of p.files) files.append(node("li", "", `${f.path} · ${formatSize(f.size)}`));
  card.append(files);
  if (p.source) card.append(node("p", "skills-hint", tr("Quelle: {0}", p.source)));
  if (p.replaces) card.append(node("p", "skills-warn", tr("Ein Skill mit diesem Namen gibt es schon. Es wird ersetzt.")));
  for (const w of p.warnings) card.append(node("p", "skills-warn", w));
  if (p.skipped.length) {
    const list = node("ul", "skills-files");
    for (const sk of p.skipped.slice(0, 12)) list.append(node("li", "", `${sk.name}: ${sk.reason}`));
    card.append(node("p", "skills-label", tr("Nicht übernommen:")), list);
  }
  if (p.excerpt) card.append(node("p", "skills-label", tr("Anfang der Anleitung")), node("pre", "skill-text", p.excerpt));
  card.append(node("p", "skills-hint", tr("Ein importiertes Skill gilt als fremder Inhalt. Hat die KI eines genutzt, fragt sie vor Änderungen in Home Assistant oder bei GitHub und vor Bildern erst bei dir nach.")));
  const foot = node("div", "skills-buttons");
  const add = node("button", "pill primary", tr("Hinzufügen"));
  add.type = "button";
  const cancel = node("button", "pill ghost", tr("Abbrechen"));
  cancel.type = "button";
  cancel.addEventListener("click", () => skillsGo("list", { preview: null }));
  add.addEventListener("click", async () => {
    add.disabled = true;
    try {
      await api("api/skills", { method: "POST", body: JSON.stringify({ name: p.file, data: p.data }) });
      toast(tr("Skill „{0}“ hinzugefügt.", p.name));
      skillsUi.tab = "mine";
      skillsGo("list", { preview: null });
      await loadSkills();
    } catch (err) { toast(errorText(err, tr("Hinzufügen hat nicht geklappt."))); add.disabled = false; }
  });
  foot.append(add, cancel);
  card.append(foot);
  wrap.append(card);
}

// ---- Selbst schreiben

function renderSkillWrite(wrap) {
  skillBack(wrap, tr("Abbrechen"));
  skillHead(wrap, tr("Neues Skill"), tr("Schreibe auf, wie die KI bei einer bestimmten Aufgabe vorgehen soll. Sie liest die Anleitung erst, wenn die Aufgabe zur Beschreibung passt."));
  const form = node("form", "skills-panel skills-form");
  form.autocomplete = "off";
  const field = (label, hint, control) => {
    const box = node("label", "f-field");
    box.append(node("span", "f-label", label), control, node("span", "f-hint", hint));
    return box;
  };
  const name = node("input", "field");
  name.maxLength = 64;
  name.placeholder = tr("z. B. angebote-schreiben");
  const description = node("textarea", "field area");
  description.rows = 3;
  description.maxLength = 1024;
  description.placeholder = tr("z. B. Wenn ich ein Angebot für einen Kunden brauche");
  const instructions = node("textarea", "field area skills-editor");
  instructions.rows = 14;
  instructions.maxLength = 40000;
  instructions.placeholder = tr("1. Frage nach Kunde und Leistung …");
  form.append(
    field(tr("Name"), tr("Kleinbuchstaben, Ziffern und Bindestriche. Leer lassen: der Name entsteht aus der Beschreibung."), name),
    field(tr("Wann soll die KI es nutzen?"), tr("Das liest die KI immer. Nenne Aufgaben und Stichwörter, bei denen sie das Skill laden soll."), description),
    field(tr("Anleitung"), tr("Schritte, Regeln und Beispiele. Die KI liest das erst, wenn sie das Skill lädt."), instructions),
  );
  const foot = node("div", "skills-buttons");
  const save = node("button", "pill primary", tr("Speichern"));
  save.type = "submit";
  const cancel = node("button", "pill ghost", tr("Abbrechen"));
  cancel.type = "button";
  cancel.addEventListener("click", () => skillsGo("list"));
  foot.append(save, cancel);
  form.append(foot);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!description.value.trim() || !instructions.value.trim()) { toast(tr("Bitte Beschreibung und Anleitung ausfüllen.")); return; }
    save.disabled = true;
    try {
      await api("api/skills/new", { method: "POST", body: JSON.stringify({ name: name.value, description: description.value, instructions: instructions.value }) });
      toast(tr("Skill gespeichert."));
      skillsUi.tab = "mine";
      skillsGo("list");
      await loadSkills();
    } catch (err) { toast(errorText(err, tr("Speichern hat nicht geklappt."))); save.disabled = false; }
  });
  wrap.append(form);
  name.focus();
}

// ---- Ansicht eines Skills

function openSkillDetail(s) {
  skillsGo("detail", { detail: s });
  loadSkillDetail(s);
}

async function loadSkillDetail(s) {
  let info;
  try {
    info = s.standard
      ? { text: (await api(`api/skills/standard/${encodeURIComponent(s.name)}`)).text, files_list: [] }
      : await api(s.recommended ? `api/skills/recommended/${encodeURIComponent(s.id)}` : `api/skills/${s.id}`);
  } catch { info = null; }
  if (skillsUi.mode !== "detail" || skillsUi.detail !== s) return;
  const slot = $("skills-wrap").querySelector(".skills-body");
  if (!slot) return;
  if (!info) { slot.replaceChildren(node("p", "mem-empty", tr("Das Skill ist gerade nicht erreichbar."))); return; }
  const parts = [node("p", "skills-label", s.standard ? tr("Regeln") : tr("Anleitung (SKILL.md)")), node("pre", "skill-text", s.standard ? info.text : info.skill_md)];
  const others = (info.files_list || []).filter((f) => f.path !== "SKILL.md");
  if (others.length) {
    parts.push(node("p", "skills-label", tr("Weitere Dateien")));
    const list = node("div", "skills-filelist");
    for (const f of others) {
      const box = node("details", "skill-more");
      box.append(node("summary", "", `${f.path} · ${formatSize(f.size)}`));
      const pre = node("pre", "skill-text");
      box.append(pre);
      let loaded = false;
      box.addEventListener("toggle", async () => {
        if (!box.open || loaded) return;
        loaded = true;
        pre.textContent = tr("Lädt …");
        try { pre.textContent = (await api(`api/skills/${s.recommended ? "recommended/" + encodeURIComponent(s.id) : s.id}/file?path=${encodeURIComponent(f.path)}`)).text; } catch { loaded = false; pre.textContent = tr("Das Skill ist gerade nicht erreichbar."); }
      });
      list.append(box);
    }
    parts.push(list);
  }
  slot.replaceChildren(...parts);
}

function renderSkillDetail(wrap) {
  const s = skillsUi.detail;
  skillBack(wrap);
  skillHead(wrap, s.standard || s.recommended ? s.label : s.name);
  wrap.lastElementChild.classList.add("with-tile");
  wrap.lastElementChild.prepend(tile(skillIcon(s)));
  const card = node("section", "skills-panel");
  const meta = node("div", "skills-detail-meta");
  meta.append(skillBadges(s));
  if (!s.standard && !s.recommended) {
    const switchBox = node("label", "skills-onoff");
    const rerender = async () => { renderSkills(); loadSkillDetail(s); };
    switchBox.append(skillSwitch(s, rerender), node("span", "", s.enabled ? tr("An") : tr("Aus")));
    meta.append(switchBox);
  }
  if (s.recommended) card.append(meta, node("p", "skill-desc full", s.summary));
  else card.append(meta);
  card.append(node("p", "skills-label", tr("Beschreibung (so sieht die KI es)")), node("p", "skill-desc full", s.description));
  if (s.standard) {
    card.append(node("p", "skills-hint", tr("Mitgeliefert und immer an. Deine eigenen Skills gehen ihnen vor, wenn sie zur Aufgabe passen.")));
  } else if (s.recommended) {
    const source = node("a", "", s.source);
    source.href = s.source;
    source.target = "_blank";
    source.rel = "noopener noreferrer";
    const from = node("p", "skill-desc full");
    from.append(`${skillSource(s)} · ${tr("Lizenz {0}", s.license)} · `, source);
    card.append(node("p", "skills-label", tr("Herkunft")), from, skillAddRow(s));
    card.append(node("p", "skills-hint", tr("Der Inhalt ist aus der Quelle übernommen; der Lizenztext liegt als LICENSE.txt dabei.")));
  } else {
    const tools = node("div", "skills-buttons");
    const exp = node("button", "pill ghost");
    exp.type = "button";
    exp.append(icon("download"), node("span", "", tr("Als .skill sichern")));
    exp.addEventListener("click", async () => {
      try { await downloadFrom(`api/skills/${s.id}/export`, `${s.name}.skill`); } catch { toast(tr("Sichern hat nicht geklappt.")); }
    });
    tools.append(exp, confirmButton(tr("{0} entfernen", s.name), async () => {
      try {
        await api(`api/skills/${s.id}`, { method: "DELETE" });
        toast(tr("Skill „{0}“ entfernt.", s.name));
        skillsGo("list", { detail: null });
        await loadSkills();
      } catch { toast(tr("Entfernen hat nicht geklappt.")); }
    }));
    card.append(tools);
  }
  const body = node("div", "skills-body");
  body.append(node("p", "mem-empty", tr("Lädt …")));
  card.append(body);
  wrap.append(card);
}

// ------------------------------------------------------------------- Konnektoren (Filter „Konnektoren“ der Plugins-Seite)

const connUi = {
  data: null, catalog: null, catalogError: "", catalogLoading: false, category: "all",
  registry: { q: "", items: [], next: "", loading: false, error: "", loaded: false, seq: 0 },
  id: null, form: null, flow: null, setup: null, error: "", loading: false, detailTab: "overview",
  toolOpen: new Set(),  // aufgeklappte Werkzeuge in „Berechtigungen“ („<Konnektor>:<Werkzeug>“)
  toolsOpen: new Set(),  // aufgeklappte Werkzeug-Gruppen („<Konnektor>:read“, „<Konnektor>:write“); zu ist der Standard
};

async function loadConnectors() {
  connUi.loading = true;
  try { connUi.data = await api("api/connectors"); connUi.error = ""; } catch (err) { connUi.data = null; connUi.error = errorText(err, tr("Die Konnektoren sind gerade nicht erreichbar.")); }
  connUi.loading = false;
  if (state.view === "skills") renderSkills();
}

async function loadConnCatalog() {
  if (connUi.catalog || connUi.catalogLoading) return;
  connUi.catalogLoading = true;
  try { connUi.catalog = await api("api/connectors/catalog"); connUi.catalogError = ""; } catch (err) { connUi.catalogError = errorText(err, tr("Der Katalog ist gerade nicht erreichbar.")); }
  connUi.catalogLoading = false;
  if (state.view === "skills") renderSkills();
}

function connKeep(view) {
  const items = connUi.data?.items || [];
  const at = items.findIndex((c) => c.id === view.id);
  if (at >= 0) items[at] = view; else items.push(view);
  return view;
}

function connStatusLabel(c) {
  return { ok: tr("Verbunden"), new: tr("Nicht verbunden"), reauth: tr("Neu anmelden"), error: tr("Fehler") }[c.status] || c.status;
}

function connBadges(c) {
  const row = node("div", "skill-badges");
  row.append(node("span", "skill-badge", c.scope === "global" ? tr("Für alle") : tr("Privat")));
  row.append(node("span", "skill-badge" + (c.status === "ok" ? " ext" : c.status === "new" ? " off" : ""), c.status === "ok" && !c.enabled ? tr("Ausgeschaltet") : connStatusLabel(c)));
  return row;
}

// Kachel mit Logo: eigenes Bild, mitgeliefertes Marken-Logo (weiße Kachel, damit dunkle Logos auch im dunklen Theme lesbar bleiben) oder Anfangsbuchstaben
function connTile(item) {
  const box = node("span", "tile");
  box.setAttribute("aria-hidden", "true");
  const name = item.name || item.label || "";
  let src = "";
  if (item.icon && typeof item.icon === "object") {
    if (item.icon.kind === "custom") src = `api/connectors/${item.id}/icon?v=${item.icon.rev}`;
    else if (item.icon.kind === "brand" && item.icon.slug) src = `static/connector-icons/${encodeURIComponent(item.icon.slug)}.svg`;
  } else if (typeof item.icon === "string" && item.icon) src = `static/connector-icons/${encodeURIComponent(item.icon)}.svg`;
  if (!src) { box.textContent = initials(name); return box; }
  box.classList.add("logo");
  const img = node("img");
  img.src = src;
  img.alt = "";
  img.decoding = "async";
  img.addEventListener("error", () => { box.classList.remove("logo"); box.replaceChildren(); box.textContent = initials(name); });
  box.append(img);
  return box;
}

function connSwitch(on, label, handler) {
  const toggle = node("button", "sched-switch");
  toggle.type = "button";
  toggle.setAttribute("role", "switch");
  toggle.setAttribute("aria-checked", String(on));
  toggle.setAttribute("aria-label", label);
  toggle.append(node("span", "knob"));
  toggle.addEventListener("click", async (event) => {
    event.stopPropagation();
    toggle.disabled = true;
    try { await handler(!on); } catch (err) { toast(errorText(err, tr("Das hat nicht geklappt."))); toggle.disabled = false; }
  });
  return toggle;
}

function connCard(c) {
  const card = node("article", "skill-card" + (c.status === "ok" && !c.enabled ? " off" : ""));
  const top = node("div", "skill-card-top");
  const open = node("button", "skill-open", c.name);
  open.type = "button";
  open.addEventListener("click", () => connOpen(c.id));
  const who = node("div", "skill-card-id");
  who.append(connTile(c), open);
  top.append(who);
  if (c.status === "ok") top.append(connSwitch(c.enabled, c.enabled ? tr("{0} ausschalten", c.name) : tr("{0} einschalten", c.name), async (on) => {
    connKeep(await api(`api/connectors/${c.id}/account`, { method: "PATCH", body: JSON.stringify({ enabled: on }) }));
    renderSkills();
  }));
  card.append(top);
  if (c.description) card.append(node("p", "skill-desc", c.description));
  // Unten in der Kachel (bei allen auf einer Linie): Art und Stand als Marken, danach die Zahl der Werkzeuge
  const on = c.tools.filter((t) => t.enabled).length;
  if (c.status !== "ok") card.append(node("small", "mem-meta", c.message || tr("Noch nicht verbunden.")));
  const foot = node("div", "conn-foot");
  foot.append(connBadges(c));
  if (c.status === "ok") foot.append(node("small", "mem-meta", tr("{0} von {1} Werkzeugen an", on, c.tools.length)));
  card.append(foot);
  card.addEventListener("click", (event) => { if (!event.target.closest("button")) connOpen(c.id); });
  return card;
}

function connEmpty(title, hint, ...buttons) {
  const box = node("div", "skills-empty");
  box.append(node("p", "", title));
  if (hint) box.append(node("p", "skills-hint", hint));
  box.append(...buttons);
  return box;
}

function connResetButton(reset) {
  const b = node("button", "pill ghost", tr("Suche zurücksetzen"));
  b.type = "button";
  b.addEventListener("click", reset);
  return b;
}

// Meine: eigene Konnektoren zuerst, danach die für alle freigegebenen
// ---- Entdecken: Katalog mit Suche und Kategorien

function renderConnDiscover(wrap) {
  wrap.append(node("p", "skills-hint", tr("Dienste, für die ich die Adresse und die Anmeldung kenne. Mit „Hinzufügen“ landen sie bei „Meine“; verbunden wird danach mit einem Klick.")));
  const cat = connUi.catalog;
  if (!cat) {
    wrap.append(node("p", "mem-empty", connUi.catalogError || tr("Lädt …")));
    loadConnCatalog();
    return;
  }
  const have = new Map(connUi.data.items.filter((c) => c.catalog_id).map((c) => [c.catalog_id, c]));
  const cats = new Map(cat.categories.map((c) => [c.id, c.label]));
  const all = cat.connectors.map((e) => ({ ...e, categoryLabel: cats.get(e.category) || "", haystack: `${e.label} ${e.provider} ${e.summary} ${cats.get(e.category) || ""}` }))
    .sort((a, b) => a.label.localeCompare(b.label, kiLocale));
  const chips = node("div", "skills-cats");
  chips.setAttribute("role", "group");
  chips.setAttribute("aria-label", tr("Kategorien"));
  const count = node("p", "skills-count");
  count.setAttribute("role", "status");
  const grid = node("div", "skills-grid");
  wrap.append(chips, count, grid);
  const update = () => {
    const hits = all.filter((e) => wordsMatch(skillsUi.q, e.haystack));
    const per = new Map();
    for (const e of hits) per.set(e.category, (per.get(e.category) || 0) + 1);
    if (connUi.category !== "all" && !cats.has(connUi.category)) connUi.category = "all";
    chips.replaceChildren();
    for (const [id, label] of [["all", tr("Alle")], ...cats]) {
      const n = id === "all" ? hits.length : per.get(id) || 0;
      const chip = node("button", "skills-cat", `${label} · ${n.toLocaleString(kiLocale)}`);
      chip.type = "button";
      chip.setAttribute("aria-pressed", String(connUi.category === id));
      if (!n && connUi.category !== id) chip.disabled = true;
      chip.addEventListener("click", () => { connUi.category = id; update(); });
      chips.append(chip);
    }
    const shown = hits.filter((e) => connUi.category === "all" || e.category === connUi.category);
    grid.replaceChildren();
    if (!shown.length) {
      grid.append(connEmpty(tr("Nichts gefunden."), tr("Versuch es mit einem anderen Wort oder wähle eine andere Kategorie."), connResetButton(() => { connUi.category = "all"; resetSearch(); update(); })));
      return;
    }
    for (const e of shown) grid.append(connCatalogCard(e, have.get(e.id)));
  };
  skillsUi.onSearch = update;
  update();
}

function connCatalogCard(e, installed) {
  const card = node("article", "skill-card");
  const top = node("div", "skill-card-top");
  const open = node("button", "skill-open", e.label);
  open.type = "button";
  const go = () => (installed ? connOpen(installed.id) : connSetup(e));
  open.addEventListener("click", go);
  const who = node("div", "skill-card-id");
  who.append(connTile(e), open);
  top.append(who);
  const badges = node("div", "skill-badges");
  badges.append(node("span", "skill-badge", e.categoryLabel));
  if (e.preview) badges.append(node("span", "skill-badge off", tr("Vorschau")));
  if (e.kind === "guide") badges.append(node("span", "skill-badge off", tr("Anleitung")));
  card.append(top, badges, node("p", "skill-desc", e.summary), node("small", "mem-meta", tr("von {0}", e.provider)));
  const row = node("div", "skill-add");
  if (installed) row.append(node("span", "skill-added", tr("Schon hinzugefügt")));
  else {
    const add = node("button", "pill primary", e.kind === "guide" ? tr("Anleitung ansehen") : tr("Hinzufügen"));
    add.type = "button";
    add.addEventListener("click", (event) => { event.stopPropagation(); connSetup(e); });
    row.append(add);
  }
  card.append(row);
  card.addEventListener("click", (event) => { if (!event.target.closest("button")) go(); });
  return card;
}

// ---- Einrichten aus dem Katalog

function connSetup(entry) {
  connUi.setup = entry;
  skillsGo("connector-setup");
}

function connSourceHint(e) {
  if (e.source === "list") return tr("Die Adresse stammt aus der Liste der Konnektoren von Anthropic. Ich habe sie nicht selbst ausprobiert.");
  if (e.source === "known") return tr("Die Adresse ist mir bekannt, ich konnte sie aber nicht selbst prüfen. Klappt die Anmeldung nicht, steht der Grund in der Meldung.");
  return "";
}

function copyField(value) {
  const row = node("div", "conn-copy");
  const input = node("input", "field");
  input.readOnly = true;
  input.value = value;
  input.addEventListener("focus", () => input.select());
  const copy = node("button", "pill ghost");
  copy.type = "button";
  copy.append(icon("copy"), node("span", "", tr("Kopieren")));
  copy.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(value); toast(tr("Kopiert.")); } catch { input.select(); toast(tr("Zum Kopieren Strg+C drücken.")); }
  });
  row.append(input, copy);
  return row;
}

function renderConnectorSetup(wrap) {
  const e = connUi.setup;
  const data = connUi.data;
  if (!e || !data) { skillsGo("list"); return; }
  const guide = connUi.catalog?.guides?.[e.guide];
  const can = data.can_create;
  const redirect = data.redirect_uri || "";
  skillBack(wrap, tr("Zurück zu den Konnektoren"));
  skillHead(wrap, e.label, e.summary);
  wrap.lastElementChild.classList.add("with-tile");
  wrap.lastElementChild.prepend(connTile(e));
  const card = node("section", "skills-panel skills-form");
  if (e.note) card.append(node("p", "skills-warn", e.note));
  const hint = connSourceHint(e);
  if (hint) card.append(node("p", "skills-hint", hint));
  if (guide) {
    if (guide.warn) card.append(node("p", "skills-warn", guide.warn));
    card.append(node("p", "skills-label", e.kind === "guide" ? tr("So gehst du vor") : tr("Vorbereitung beim Dienst")));
    const steps = node("ol", "conn-steps");
    for (const line of guide.steps) steps.append(node("li", "", line.replaceAll("{redirect}", redirect || tr("(Adresse dieses Add-ons) /connectors/callback"))));
    card.append(steps);
    if (guide.steps.some((s) => s.includes("{redirect}")) && redirect) card.append(field(tr("Weiterleitungs-URI"), copyField(redirect), tr("Muss beim Dienst genau so eingetragen sein."), "div"));
  }
  if (e.apis?.length) card.append(node("p", "skills-hint", tr("APIs, die du bei Google einschalten musst: {0}", e.apis.join(", "))));
  if (e.docs) {
    const link = node("a", "skills-link", tr("Dokumentation des Anbieters"));
    link.href = e.docs;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    card.append(link);
  }

  const foot = node("div", "skills-buttons");
  const cancel = node("button", "pill ghost", tr("Abbrechen"));
  cancel.type = "button";
  cancel.addEventListener("click", () => skillsGo("list"));
  if (e.kind === "guide") {
    const next = node("button", "pill primary", tr("Weiter"));
    next.type = "button";
    next.addEventListener("click", () => connForm({ scope: "private", name: e.label, description: e.summary, url: "", auth: e.auth, mode: "per_user" }));
    foot.append(next, cancel);
    card.append(foot);
    wrap.append(card);
    return;
  }

  const form = node("form", "skills-form conn-setup");
  form.noValidate = true;
  const name = node("input", "field");
  name.maxLength = 40;
  name.value = e.label;
  const scope = node("select", "field");
  scope.append(new Option(tr("Privat: nur ich"), "private"), new Option(tr("Für alle: jede Person kann ihn nutzen"), "global"));
  scope.disabled = !can.global || !can.private;
  scope.value = can.private ? "private" : "global";
  form.append(field(tr("Name"), name));
  if (can.global && can.private) form.append(field(tr("Wer darf ihn nutzen?"), scope));
  let clientId, clientSecret, scopes;
  if (e.pre_registered) {
    clientId = node("input", "field");
    clientId.maxLength = 300;
    clientSecret = node("input", "field");
    clientSecret.type = "password";
    clientSecret.maxLength = 500;
    scopes = node("input", "field");
    scopes.maxLength = 400;
    scopes.value = e.scopes || "";
    scopes.placeholder = tr("durch Leerzeichen getrennt");
    form.append(
      field(tr("Client-ID"), clientId, tr("Aus der App, die du beim Dienst angelegt hast.")),
      field(tr("Client-Secret"), clientSecret, tr("Wird verschlüsselt im Add-on gespeichert und nie wieder angezeigt.")),
      field(tr("Berechtigungen (Scopes)"), scopes, e.scopes_from_user ? tr("Hier musst du die Berechtigungen laut Dokumentation des Anbieters eintragen.") : tr("Vorgabe laut Anbieter; ändere sie nur, wenn du es genau weißt.")),
    );
  } else if (e.auth === "bearer" || e.auth === "header") {
    form.append(node("p", "skills-hint", tr("Das Token trägst du nach dem Hinzufügen ein.")));
  }
  const save = node("button", "pill primary", tr("Hinzufügen"));
  save.type = "submit";
  foot.append(save, cancel);
  form.append(foot);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!name.value.trim()) { toast(tr("Bitte einen Namen eingeben.")); return; }
    if (e.pre_registered && !clientId.value.trim()) { toast(tr("Bitte die Client-ID eintragen.")); return; }
    if (e.scopes_from_user && !scopes.value.trim()) { toast(tr("Bitte die Berechtigungen eintragen.")); return; }
    const body = { catalog_id: e.id, name: name.value.trim(), scope: can.global && can.private ? scope.value : can.private ? "private" : "global" };
    if (e.pre_registered) {
      body.client_id = clientId.value.trim();
      body.scopes = scopes.value.trim();
      if (clientSecret.value) body.client_secret = clientSecret.value;
    }
    save.disabled = true;
    try {
      const view = connKeep(await api("api/connectors", { method: "POST", body: JSON.stringify(body) }));
      toast(tr("Konnektor „{0}“ hinzugefügt.", view.name));
      connUi.setup = null;
      connOpen(view.id);
    } catch (err) { toast(errorText(err, tr("Hinzufügen hat nicht geklappt."))); save.disabled = false; }
  });
  card.append(form);
  wrap.append(card);
  (e.pre_registered ? clientId : name).focus();
}

// ---- Community: Suche im offenen MCP-Register

async function connRegistrySearch(more, paint) {
  const r = connUi.registry;
  const seq = ++r.seq;
  r.loading = true;
  r.error = "";
  if (!more) { r.items = []; r.next = ""; }
  paint();
  try {
    const out = await api(`api/connectors/registry?q=${encodeURIComponent(r.q)}${more && r.next ? `&cursor=${encodeURIComponent(r.next)}` : ""}`);
    if (seq !== r.seq) return;
    const seen = new Set(r.items.map((i) => i.id));
    r.items = [...r.items, ...out.items.filter((i) => !seen.has(i.id))];
    r.next = out.next || "";
    r.loaded = true;
  } catch (err) {
    if (seq !== r.seq) return;
    r.error = errorText(err, tr("Die Suche hat nicht geklappt."));
  }
  r.loading = false;
  paint();
}

function connRegistryCard(item) {
  const card = node("article", "skill-card");
  const top = node("div", "skill-card-top");
  const who = node("div", "skill-card-id");
  const title = node("span", "skill-open static", item.name);
  who.append(connTile({ name: item.name }), title);
  top.append(who);
  const badges = node("div", "skill-badges");
  badges.append(node("span", "skill-badge off", item.auth === "none" ? tr("ohne Anmeldung") : tr("Token nötig")));
  let host = "";
  try { host = new URL(item.url).host; } catch { host = ""; }
  card.append(top, badges, node("p", "skill-desc", item.description || tr("Keine Beschreibung.")), node("small", "mem-meta", host));
  const row = node("div", "skill-add");
  const add = node("button", "pill primary", tr("Hinzufügen"));
  add.type = "button";
  add.addEventListener("click", () => connForm({
    scope: "private", name: item.name, description: item.description.slice(0, 300), url: item.url, auth: item.auth, header_name: item.header_name,
    mode: "per_user", icon_url: item.icon_url, from_registry: true,
  }));
  row.append(add);
  if (item.website) {
    const link = node("a", "skills-link", tr("Webseite"));
    link.href = item.website;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    row.append(link);
  }
  card.append(row);
  return card;
}

function renderConnCommunity(wrap) {
  const r = connUi.registry;
  wrap.append(node("p", "skills-hint", tr("Hier suchst du im offenen Register für MCP-Server. Es zeigt nur Server, die du über das Internet erreichst.")));
  wrap.append(node("p", "skills-warn", tr("Nicht geprüft: Im Register kann jede Person etwas eintragen. Füge nur hinzu, was du kennst und wem du vertraust. Alles, was ein solcher Server liefert, gilt als fremder Inhalt.")));
  r.q = skillsUi.q.trim();
  const body = node("div", "skills-mine");
  wrap.append(body);
  const paint = () => {
    body.replaceChildren();
    if (r.error) body.append(connEmpty(r.error, "", (() => { const b = node("button", "pill ghost", tr("Noch einmal versuchen")); b.type = "button"; b.addEventListener("click", () => connRegistrySearch(false, paint)); return b; })()));
    else if (r.loaded && !r.items.length && !r.loading) body.append(connEmpty(tr("Nichts gefunden."), tr("Versuch es mit einem anderen Wort.")));
    if (r.items.length) {
      const grid = node("div", "skills-grid");
      for (const item of r.items) grid.append(connRegistryCard(item));
      body.append(grid);
    }
    if (r.loading) body.append(node("p", "mem-empty", tr("Suche …")));
    else if (r.next && !r.error) {
      const more = node("button", "pill ghost", tr("Mehr laden"));
      more.type = "button";
      more.addEventListener("click", () => connRegistrySearch(true, paint));
      body.append(more);
    }
  };
  let timer = 0;
  skillsUi.onSearch = () => {
    clearTimeout(timer);
    timer = setTimeout(() => { r.q = skillsUi.q.trim(); connRegistrySearch(false, paint); }, 400);
  };
  paint();
  if (!r.loaded && !r.loading && !r.error) connRegistrySearch(false, paint);
}

function connOpen(id) {
  connUi.id = id;
  connUi.flow = null;
  connUi.detailTab = "overview";
  skillsGo("connector");
}

// ---- Ansicht eines Konnektors

function renderConnectorDetail(wrap) {
  const c = connUi.data?.items.find((x) => x.id === connUi.id);
  if (!c) { skillsGo("list"); return; }
  skillBack(wrap);
  skillHead(wrap, c.name);
  wrap.lastElementChild.classList.add("with-tile");
  wrap.lastElementChild.prepend(connTile(c));
  if (c.status !== "ok") connUi.detailTab = "overview";
  if (c.status === "ok") {
    const bar = node("div", "skills-bar");
    const tabs = node("div", "skills-tabs");
    tabs.setAttribute("role", "tablist");
    for (const [id, label] of [["overview", tr("Übersicht")], ["permissions", tr("Berechtigungen")]]) {
      const tab = node("button", "skills-tab", label);
      tab.type = "button";
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-selected", String(connUi.detailTab === id));
      tab.addEventListener("click", () => { connUi.detailTab = id; renderSkills(); });
      tabs.append(tab);
    }
    bar.append(tabs);
    wrap.append(bar);
    if (connUi.detailTab === "permissions") { wrap.append(connPermissions(c)); return; }
  }
  const card = node("section", "skills-panel");
  const meta = node("div", "skills-detail-meta");
  meta.append(connBadges(c));
  if (c.status === "ok") {
    const box = node("label", "skills-onoff");
    box.append(connSwitch(c.enabled, c.enabled ? tr("{0} ausschalten", c.name) : tr("{0} einschalten", c.name), async (on) => {
      connKeep(await api(`api/connectors/${c.id}/account`, { method: "PATCH", body: JSON.stringify({ enabled: on }) }));
      renderSkills();
    }), node("span", "", c.enabled ? tr("An") : tr("Aus")));
    meta.append(box);
  }
  card.append(meta);
  if (c.description) card.append(node("p", "skill-desc full", c.description));
  if (c.can_edit && c.url) card.append(node("p", "skills-label", tr("Adresse")), node("p", "skill-desc full", c.url));
  if (c.message && c.status !== "ok") card.append(node("p", "skills-warn", c.message));
  else if (c.message) card.append(node("p", "skills-hint", c.message));

  const actions = node("div", "skills-buttons");
  const shot = (label, iconName, run, primary = false) => {
    const b = node("button", "pill " + (primary ? "primary" : "ghost"));
    b.type = "button";
    if (iconName) b.append(icon(iconName));
    b.append(node("span", "", label));
    b.addEventListener("click", async () => {
      b.disabled = true;
      try { await run(); } catch (err) { skillsUi.status = errorText(err, tr("Das hat nicht geklappt.")); await loadConnectors(); }
      b.disabled = false;
    });
    return b;
  };
  if (c.status !== "ok") {
    if (c.auth === "oauth") actions.append(shot(c.status === "reauth" ? tr("Neu anmelden") : tr("Anmelden"), "globe", () => connStartOAuth(c), true));
    else if (!c.needs_secret) actions.append(shot(tr("Verbinden"), "bolt", () => connConnect(c, ""), true));
  }
  if (c.status === "ok") actions.append(shot(tr("Neu einlesen"), "fold", async () => {
    connKeep(await api(`api/connectors/${c.id}/refresh`, { method: "POST" }));
    skillsUi.status = tr("Die Werkzeuge sind neu eingelesen.");
    renderSkills();
  }));
  if (c.status !== "new") actions.append(shot(tr("Trennen"), "logout", async () => {
    await api(`api/connectors/${c.id}/disconnect`, { method: "POST" });
    skillsUi.status = tr("Getrennt.");
    await loadConnectors();
  }));
  if (c.can_edit) {
    actions.append(shot(tr("Bearbeiten"), "edit", async () => connForm(c)));
    actions.append(confirmButton(tr("{0} entfernen", c.name), async () => {
      try {
        await api(`api/connectors/${c.id}`, { method: "DELETE" });
        toast(tr("Konnektor „{0}“ entfernt.", c.name));
        skillsGo("list");
        await loadConnectors();
      } catch (err) { toast(errorText(err, tr("Entfernen hat nicht geklappt."))); }
    }));
  }
  if (actions.children.length) card.append(actions);
  if (c.needs_secret && c.status !== "ok") card.append(connSecretForm(c));
  if (connUi.flow && connUi.flow.id === c.id) card.append(connFlowPanel(c));

  if (c.status === "ok") card.append(connToolSummary(c));
  wrap.append(card);
}

function connSecretForm(c) {
  const form = node("form", "skills-form conn-secret");
  form.autocomplete = "off";
  const input = node("input", "field");
  input.type = "password";
  input.autocomplete = "off";
  input.maxLength = 4000;
  input.placeholder = c.auth === "header" ? tr("Schlüssel") : tr("Token");
  const go = node("button", "pill primary", tr("Verbinden"));
  go.type = "submit";
  form.append(field(c.auth === "header" ? tr("Schlüssel") : tr("Zugangs-Token"), input, tr("Wird verschlüsselt im Add-on gespeichert und nie wieder angezeigt.")), go);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    go.disabled = true;
    try { await connConnect(c, input.value); } catch (err) { skillsUi.status = errorText(err, tr("Das hat nicht geklappt.")); await loadConnectors(); }
  });
  return form;
}

async function connConnect(c, secret) {
  connKeep(await api(`api/connectors/${c.id}/connect`, { method: "POST", body: JSON.stringify({ secret }) }));
  skillsUi.status = tr("Verbunden.");
  renderSkills();
}

async function connStartOAuth(c) {
  const flow = await api(`api/connectors/${c.id}/oauth/start`, { method: "POST" });
  connUi.flow = { id: c.id, ...flow };
  renderSkills();
  if (!flow.manual) connWatch(c.id);
}

// Mit Domain-Zugang kehrt der Browser von selbst zurück: ab und zu nachsehen, ob die Anmeldung angekommen ist
function connWatch(id) {
  let tries = 0;
  const timer = setInterval(async () => {
    tries += 1;
    if (state.view !== "skills" || connUi.id !== id || !connUi.flow || tries > 60) { clearInterval(timer); return; }
    try {
      const data = await api("api/connectors");
      const now = data.items.find((x) => x.id === id);
      if (now && now.status === "ok") {
        clearInterval(timer);
        connUi.data = data;
        connUi.flow = null;
        skillsUi.status = tr("Verbunden.");
        renderSkills();
      }
    } catch { /* beim nächsten Mal noch einmal */ }
  }, 3000);
}

function connFlowPanel(c) {
  const flow = connUi.flow;
  const box = node("div", "conn-flow");
  const link = node("a", "pill primary", tr("Beim Dienst anmelden"));
  link.href = flow.url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  box.append(
    node("p", "skills-label", tr("Anmeldung")),
  );
  if (flow.manual) {
    const steps = node("ol", "conn-steps");
    for (const line of [tr("Öffne den Link und melde dich an."), tr("Am Ende zeigt der Browser eine Fehlerseite (localhost). Das ist normal."), tr("Kopiere die ganze Adresse aus der Adresszeile und füge sie unten ein.")]) steps.append(node("li", "", line));
    box.append(steps);
  } else {
    box.append(node("p", "skills-hint", tr("Öffne den Link, melde dich an und stimme zu. Danach geht es hier von selbst weiter.")));
  }
  box.append(link);
  if (flow.manual) {
    const form = node("form", "skills-form");
    form.autocomplete = "off";
    const input = node("input", "field");
    input.placeholder = "http://localhost/connectors/callback?code=…";
    input.maxLength = 3000;
    const done = node("button", "pill primary", tr("Anmeldung abschließen"));
    done.type = "submit";
    form.append(field(tr("Adresse aus dem Browser"), input), done);
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (!input.value.trim()) return;
      done.disabled = true;
      try {
        connKeep(await api("api/connectors/oauth/finish", { method: "POST", body: JSON.stringify({ redirect_url: input.value.trim() }) }));
        connUi.flow = null;
        skillsUi.status = tr("Verbunden.");
      } catch (err) { skillsUi.status = errorText(err, tr("Das hat nicht geklappt.")); connUi.flow = null; }
      renderSkills();
    });
    box.append(form);
  } else {
    const cancel = node("button", "pill ghost", tr("Abbrechen"));
    cancel.type = "button";
    cancel.addEventListener("click", () => { connUi.flow = null; renderSkills(); });
    box.append(cancel);
  }
  return box;
}

function connLevelMeta(level) {
  return {
    allow: { icon: "check", label: tr("Immer erlauben") },
    ask: { icon: "bell", label: tr("Genehmigung erforderlich") },
    block: { icon: "close", label: tr("Blockiert") },
  }[level];
}

// Übersicht: kurze Zusammenfassung der Werkzeuge; Einzelheiten und Einstellungen stehen bei „Berechtigungen“
function connToolSummary(c) {
  const box = node("div", "conn-summary");
  if (!c.tools.length) { box.append(node("p", "skills-hint", tr("Der Server meldet keine Werkzeuge."))); return box; }
  box.append(node("p", "skills-label", tr("Werkzeuge")));
  for (const [label, list] of [[tr("Lesen"), c.tools.filter((t) => t.read_only)], [tr("Ändern"), c.tools.filter((t) => !t.read_only)]]) {
    if (!list.length) continue;
    const names = list.slice(0, 3).map((t) => t.title).join(", ") + (list.length > 3 ? ", …" : "");
    const row = node("p", "conn-sum-row");
    row.append(node("strong", "", label), node("span", "", names));
    box.append(row);
  }
  const n = (level) => c.tools.filter((t) => t.level === level).length;
  box.append(node("p", "skills-hint", tr("{0} immer erlaubt · {1} mit Genehmigung · {2} blockiert", n("allow"), n("ask"), n("block"))));
  const all = node("button", "pill ghost", tr("Alle {0} anzeigen", c.tools.length));
  all.type = "button";
  all.addEventListener("click", () => { connUi.detailTab = "permissions"; renderSkills(); });
  box.append(all);
  return box;
}

// Auswahl der Stufe: Knopf mit Menü (Immer erlauben, Genehmigung erforderlich, Blockiert); ``mixed`` zeigt „Gemischt“ ohne Haken
function connLevelButton(current, label, pick, mixed = false) {
  const b = node("button", "pill ghost level-btn");
  b.type = "button";
  b.setAttribute("aria-haspopup", "menu");
  b.setAttribute("aria-label", label);
  const meta = mixed ? { icon: "more", label: tr("Gemischt") } : connLevelMeta(current);
  b.append(icon(meta.icon), node("span", "", meta.label), icon("chevron"));
  b.addEventListener("click", async (event) => {
    event.stopPropagation();
    const entries = ["allow", "ask", "block"].map((level) => ({ value: level, icon: connLevelMeta(level).icon, label: connLevelMeta(level).label, active: !mixed && level === current }));
    const choice = wideScreen() ? await openPopover(b, entries) : await openSheet({ title: label, items: entries });
    if (!choice || (!mixed && choice === current)) return;
    b.disabled = true;
    try { await pick(choice); } catch (err) { skillsUi.status = errorText(err, tr("Das hat nicht geklappt.")); }
    renderSkills();
  });
  return b;
}

async function connSetLevels(c, levels) {
  connKeep(await api(`api/connectors/${c.id}/account`, { method: "PATCH", body: JSON.stringify({ tools: levels }) }));
}

function connToolRow(c, t) {
  const id = `${c.id}:${t.name}`;
  const open = connUi.toolOpen.has(id);
  const row = node("div", "conn-tool-row");
  const head = node("div", "conn-tool-head");
  const toggle = node("button", "conn-tool-open");
  toggle.type = "button";
  toggle.setAttribute("aria-expanded", String(open));
  const text = node("span", "conn-tool-text");
  text.append(node("strong", "", t.title), node("small", "mem-meta", t.description || t.name));
  toggle.append(icon("chevron"), text);
  toggle.addEventListener("click", () => { if (open) connUi.toolOpen.delete(id); else connUi.toolOpen.add(id); renderSkills(); });
  head.append(toggle, connLevelButton(t.level, tr("Stufe von „{0}“", t.title), (level) => connSetLevels(c, { [t.name]: level })));
  row.append(head);
  if (open) {
    const detail = node("div", "conn-tool-detail");
    detail.append(node("p", "skill-desc full", t.description || tr("Keine Beschreibung vom Server.")));
    const name = node("p", "conn-tool-name");
    name.append(node("span", "skills-label", tr("Name des Werkzeugs")), node("code", "", t.name));
    detail.append(name);
    if (t.inputs?.length) {
      detail.append(node("p", "skills-label", tr("Eingaben")));
      const list = node("ul", "conn-inputs");
      for (const input of t.inputs) {
        const li = node("li", "");
        li.append(node("code", "", input.name));
        if (input.type) li.append(node("em", "", input.type));
        if (input.required) li.append(node("span", "skill-badge", tr("Pflicht")));
        if (input.description) li.append(node("span", "conn-input-desc", input.description));
        list.append(li);
      }
      detail.append(list);
    }
    row.append(detail);
  }
  return row;
}

// Berechtigungen: je Gruppe (Lesen, Ändern) eine Stufe für alle Werkzeuge, darunter jedes Werkzeug mit eigener Stufe und aufklappbarer Beschreibung
function connPermissions(c) {
  const box = node("section", "skills-panel conn-perms");
  box.append(node("p", "skills-hint", tr("Lege fest, wann die KI die Werkzeuge dieses Konnektors nutzen darf. „Immer erlauben“: ohne Rückfrage. „Genehmigung erforderlich“: die KI fragt im Chat nach, dort kannst du auch „In diesem Chat immer zulassen“ wählen. „Blockiert“: die KI bekommt das Werkzeug gar nicht erst.")));
  if (!c.tools.length) { box.append(node("p", "skills-hint", tr("Der Server meldet keine Werkzeuge."))); return box; }
  const part = (key, title, hint, list, emptyHint = "") => {
    if (!list.length && !emptyHint) return;
    const head = node("div", "conn-group-head");
    const id = `${c.id}:${key}`;
    const open = !list.length || connUi.toolsOpen.has(id);  // eine leere Gruppe hat nichts zum Einklappen: ihr Hinweis bleibt sichtbar
    let name;
    if (list.length) {
      name = node("button", "conn-group-name conn-group-toggle");
      name.type = "button";
      name.setAttribute("aria-expanded", String(open));
      name.append(icon("chevron"), node("span", "skills-label", title), node("span", "conn-count", String(list.length)));
      name.addEventListener("click", () => { if (open) connUi.toolsOpen.delete(id); else connUi.toolsOpen.add(id); renderSkills(); });
    } else {
      name = node("div", "conn-group-name");
      name.append(node("span", "skills-label", title), node("span", "conn-count", "0"));
    }
    head.append(name);
    if (list.length) {
      const levels = new Set(list.map((t) => t.level));
      const same = levels.size === 1 ? list[0].level : "";
      head.append(connLevelButton(same, tr("Alle Werkzeuge der Gruppe „{0}“", title), (level) => connSetLevels(c, Object.fromEntries(list.map((t) => [t.name, level]))), !same));
    }
    box.append(head);
    if (!open) return;
    box.append(node("p", "skills-hint", list.length ? hint : emptyHint));
    for (const t of list) box.append(connToolRow(c, t));
  };
  part("read", tr("Lesen"), tr("Diese Werkzeuge verändern nichts."), c.tools.filter((t) => t.read_only));
  part("write", tr("Ändern"), tr("Diese Werkzeuge können etwas verändern oder senden. Sie sind erst an, wenn du sie freigibst. Bei „Immer erlauben“ führt die KI die Änderung auch aus, wenn sie vorher fremde Inhalte gelesen hat (zum Beispiel eine Mail)."), c.tools.filter((t) => !t.read_only), tr("Dieser Server bietet keine ändernden Werkzeuge an. Das liegt meist am Server selbst: Er darf nur lesen (zum Beispiel „Read-only“ oder eingeschränkte Rechte des Zugangs) oder zeigt nur lesende Werkzeuge an."));
  return box;
}

// ---- Logo wählen: Link oder Upload (nur Rasterbilder, höchstens 128 kB; das prüft der Server noch einmal)

const ICON_MAX = 128 * 1024;
const ICON_TYPES = ["image/png", "image/jpeg", "image/gif", "image/webp"];

function connLogoField(c, nameInput) {
  const box = node("div", "conn-logo");
  const brand = c.icon?.kind === "brand" ? c.icon : null;
  let tileBox = connTile(c);
  let data = "";
  let clear = false;
  const link = node("input", "field");
  link.type = "url";
  link.maxLength = 500;
  link.placeholder = "https://…/logo.png";
  link.value = c.icon_url || "";
  const initialLink = link.value;
  const picker = node("input");
  picker.type = "file";
  picker.accept = ICON_TYPES.join(",");
  picker.hidden = true;
  const upload = node("button", "pill ghost");
  upload.type = "button";
  upload.append(icon("upload"), node("span", "", tr("Bild hochladen")));
  upload.addEventListener("click", () => picker.click());
  const remove = node("button", "pill ghost", tr("Logo entfernen"));
  remove.type = "button";
  const hint = node("p", "f-hint", tr("Ein Link wird beim Speichern abgerufen. Oder lade ein Bild hoch: PNG, JPEG, GIF oder WebP, höchstens 128 kB. Ohne Logo zeigt die Kachel die Anfangsbuchstaben."));
  const swap = (next) => { tileBox.replaceWith(next); tileBox = next; };
  const showRemove = () => { remove.hidden = !(data || link.value.trim() || (c.icon?.kind === "custom" && !clear)); };
  picker.addEventListener("change", () => {
    const file = picker.files[0];
    picker.value = "";
    if (!file) return;
    if (!ICON_TYPES.includes(file.type)) { toast(tr("Das Logo muss ein PNG-, JPEG-, GIF- oder WebP-Bild sein.")); return; }
    if (file.size > ICON_MAX) { toast(tr("Das Logo ist zu groß (höchstens {0} kB).", ICON_MAX / 1024)); return; }
    const reader = new FileReader();
    reader.onload = () => {
      data = String(reader.result || "");
      clear = false;
      link.value = "";
      const preview = node("span", "tile logo");
      preview.setAttribute("aria-hidden", "true");
      const img = node("img");
      img.alt = "";
      img.src = data;
      preview.append(img);
      swap(preview);
      showRemove();
    };
    reader.onerror = () => toast(tr("Das Logo konnte nicht gelesen werden."));
    reader.readAsDataURL(file);
  });
  link.addEventListener("input", () => { if (link.value.trim()) { data = ""; clear = false; } showRemove(); });
  remove.addEventListener("click", () => {
    data = "";
    link.value = "";
    clear = true;
    swap(connTile({ name: nameInput.value || c.name, icon: brand || {} }));
    showRemove();
  });
  const controls = node("div", "conn-logo-controls");
  controls.append(link, node("div", "skills-buttons", ""), hint);
  controls.children[1].append(upload, remove);
  box.append(tileBox, controls, picker);
  showRemove();
  return {
    el: box,
    value() {
      if (data) return { icon_data: data };
      const url = link.value.trim();
      if (url) return c.from_registry && url === initialLink ? { icon_url: url, icon_best_effort: true } : { icon_url: url };
      return clear ? { clear_icon: true } : {};
    },
  };
}

// ---- Anlegen und Bearbeiten

function connForm(c) {
  connUi.form = c ? { ...c } : { scope: "private", name: "", description: "", url: "", auth: "none", mode: "per_user" };
  skillsGo("connector-form");
}

function renderConnectorForm(wrap) {
  const c = connUi.form;
  const editing = !!c.id;
  const can = connUi.data.can_create;
  skillBack(wrap, tr("Abbrechen"));
  skillHead(wrap, editing ? tr("Konnektor bearbeiten") : tr("Neuer Konnektor"), tr("Verbinde einen MCP-Server (Streamable HTTP). Die Adresse endet oft auf „/mcp“."));
  const form = node("form", "skills-panel skills-form");
  form.autocomplete = "off";
  form.noValidate = true;
  if (c.from_registry) form.append(node("p", "skills-warn", tr("Diese Angaben stammen aus dem Register und sind nicht geprüft. Die Anmeldeart kann falsch sein: Verlangt der Server eine Anmeldung, wähle „Anmeldung beim Dienst (OAuth)“.")));
  const text = (value, max, placeholder = "") => {
    const i = node("input", "field");
    i.maxLength = max;
    i.value = value || "";
    i.placeholder = placeholder;
    return i;
  };
  const select = (options, value) => {
    const s = node("select", "field");
    for (const [v, label] of options) s.append(new Option(label, v));
    s.value = value;
    return s;
  };
  const name = text(c.name, 40, tr("z. B. Zabbix"));
  const description = text(c.description, 300, tr("Wofür ist das gut? (optional)"));
  const logo = connLogoField(c, name);
  const url = text(c.url, 500, "https://…/mcp");
  const scope = select([["private", tr("Privat: nur ich")], ["global", tr("Für alle: jede Person kann ihn nutzen")]], c.scope);
  scope.disabled = editing || !can.global;
  const auth = select([["none", tr("Keine Anmeldung")], ["bearer", tr("Token (Bearer)")], ["header", tr("Schlüssel in einem Header")], ["oauth", tr("Anmeldung beim Dienst (OAuth)")]], c.auth);
  const header = text(c.header_name, 60, "X-API-Key");
  const mode = select([["per_user", tr("Jede Person meldet sich selbst an")], ["shared", tr("Ein gemeinsamer Zugang für alle")]], c.mode || "per_user");
  const shared = text("", 4000);
  shared.type = "password";
  shared.placeholder = c.has_shared_secret ? tr("gespeichert; leer lassen, um ihn zu behalten") : tr("Token oder Schlüssel");
  const local = node("input");
  local.type = "checkbox";
  local.checked = !!c.local_ok;
  const clientId = text(c.client_id, 300);
  const clientSecret = text("", 500);
  clientSecret.type = "password";
  clientSecret.placeholder = c.has_client_secret ? tr("gespeichert; leer lassen, um es zu behalten") : "";
  const scopes = text(c.scopes, 400, tr("durch Leerzeichen getrennt, leer = Vorgabe des Dienstes"));
  const authEndpoint = text(c.authorization_endpoint, 500, "https://…/authorize");
  const tokenEndpoint = text(c.token_endpoint, 500, "https://…/token");
  const params = node("textarea", "field area");
  params.rows = 3;
  params.maxLength = 800;
  params.placeholder = "access_type=offline\nprompt=consent";
  params.value = Object.entries(c.auth_params || {}).map(([k, v]) => `${k}=${v}`).join("\n");

  const rows = {
    scope: field(tr("Wer darf ihn nutzen?"), scope, editing ? tr("Lässt sich nach dem Anlegen nicht mehr ändern.") : can.global ? "" : tr("Für alle freigeben darf nur eine Person mit der Stufe „global“.")),
    header: field(tr("Name des Headers"), header, tr("In diesem Header sendet die KI den Schlüssel, z. B. X-API-Key.")),
    mode: field(tr("Zugang"), mode, tr("Bei „gemeinsam“ hinterlegst du den Zugang einmal; alle nutzen ihn, ohne ihn zu sehen.")),
    shared: field(tr("Gemeinsamer Zugang"), shared, tr("Wird verschlüsselt gespeichert und nie wieder angezeigt.")),
    local: field(tr("Heimnetz"), (() => { const l = node("label", "conn-check"); l.append(local, node("span", "", tr("Adresse im Heimnetz oder ohne https erlauben"))); return l; })(), tr("Nur für Adressen, die du kennst und kontrollierst. Das Add-on spricht dann auch Geräte in deinem Netz an.")),
  };
  rows.local.hidden = !!connUi.data.allow_private;
  const oauthBox = node("details", "skill-more conn-oauth");
  oauthBox.open = !!(c.client_id || c.authorization_endpoint);
  oauthBox.append(
    node("summary", "", tr("Erweitert: eigene App beim Dienst (OAuth)")),
    node("p", "skills-hint", tr("Ohne diese Angaben meldet sich das Add-on beim Dienst selbst an, wenn der das anbietet. Dienste wie Google verlangen eine eigene App: Trage deren Client-ID und das Secret ein.")),
    field(tr("Client-ID"), clientId), field(tr("Client-Secret"), clientSecret), field(tr("Berechtigungen (Scopes)"), scopes),
    field(tr("Anmelde-Adresse"), authEndpoint, tr("Nur nötig, wenn der Dienst sie nicht selbst mitteilt.")), field(tr("Token-Adresse"), tokenEndpoint),
    field(tr("Zusätzliche Angaben"), params, tr("Eine pro Zeile als name=wert.")),
  );

  const sync = () => {
    const global = scope.value === "global";
    rows.header.hidden = auth.value !== "header";
    rows.mode.hidden = !(global && auth.value !== "oauth");
    rows.shared.hidden = rows.mode.hidden || mode.value !== "shared";
    rows.local.hidden = !can.global;
    oauthBox.hidden = auth.value !== "oauth";
  };
  for (const el of [scope, auth, mode]) el.addEventListener("change", sync);
  form.append(
    field(tr("Name"), name), field(tr("Beschreibung"), description), field(tr("Logo"), logo.el, "", "div"), field(tr("Adresse des MCP-Servers"), url, connUi.data.allow_private ? tr("Auch Adressen im Heimnetz und mit http sind erlaubt.") : tr("Aus Sicherheitsgründen nur https und öffentliche Adressen, außer du erlaubst unten das Heimnetz.")),
    rows.scope, field(tr("Anmeldung"), auth), rows.header, rows.mode, rows.shared, oauthBox, rows.local,
  );
  const foot = node("div", "skills-buttons");
  const save = node("button", "pill primary", tr("Speichern"));
  save.type = "submit";
  const cancel = node("button", "pill ghost", tr("Abbrechen"));
  cancel.type = "button";
  cancel.addEventListener("click", () => skillsGo(editing ? "connector" : "list"));
  foot.append(save, cancel);
  form.append(foot);
  sync();

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!name.value.trim() || !url.value.trim()) { toast(tr("Bitte Name und Adresse eintragen.")); return; }
    const body = { name: name.value, description: description.value, url: url.value, auth: auth.value, mode: rows.mode.hidden ? "per_user" : mode.value };
    if (!editing) body.scope = scope.value;
    if (auth.value === "header") body.header_name = header.value;
    if (!rows.shared.hidden && shared.value) body.shared_secret = shared.value;
    if (can.global && !connUi.data.allow_private) body.local_ok = local.checked;
    if (auth.value === "oauth") {
      body.client_id = clientId.value;
      body.scopes = scopes.value;
      body.authorization_endpoint = authEndpoint.value;
      body.token_endpoint = tokenEndpoint.value;
      if (clientSecret.value) body.client_secret = clientSecret.value;
      const extra = {};
      for (const line of params.value.split("\n")) {
        const at = line.indexOf("=");
        if (at > 0) extra[line.slice(0, at).trim()] = line.slice(at + 1).trim();
      }
      body.auth_params = extra;
    }
    Object.assign(body, logo.value());
    save.disabled = true;
    try {
      const view = editing
        ? await api(`api/connectors/${c.id}`, { method: "PATCH", body: JSON.stringify(body) })
        : await api("api/connectors", { method: "POST", body: JSON.stringify(body) });
      connKeep(view);
      toast(tr("Konnektor gespeichert."));
      connOpen(view.id);
    } catch (err) { toast(errorText(err, tr("Speichern hat nicht geklappt."))); save.disabled = false; }
  });
  wrap.append(form);
  name.focus();
}

// ------------------------------------------------------------- Nachrichten

function greeting() {
  const hour = new Date().getHours();
  const part = hour < 5 ? tr("Gute Nacht") : hour < 11 ? tr("Guten Morgen") : hour < 17 ? tr("Guten Tag") : hour < 22 ? tr("Guten Abend") : tr("Gute Nacht");
  return state.me ? `${part},\n${state.me.label}` : part;
}

const STARTERS = [
  { icon: "bolt", label: tr("Automatisierung planen"), hint: tr("Ablauf und YAML entwerfen"), prompt: tr("Hilf mir, eine Home-Assistant-Automatisierung zu planen. Das soll sie tun: ") },
  { icon: "bug", label: tr("Fehler eingrenzen"), hint: tr("Meldung oder Log einfügen"), prompt: tr("Ich habe einen Fehler und brauche Hilfe bei der Eingrenzung. Hier ist die Meldung:\n\n") },
  { icon: "code", label: tr("Skript schreiben"), hint: tr("Python, Bash, PowerShell"), prompt: tr("Schreib mir ein Skript, das ") },
];

function showHello() {
  const thread = $("thread");
  thread.replaceChildren();
  thread.classList.add("empty");
  const hello = node("div", "hello");
  const project = projectOf(state.newProject);
  // Das Logo steht in Home Assistant auf dem Handy hier (die Seitenleiste fehlt dort); sonst blendet CSS es aus.
  const mark = node("img", "mark hello-mark");
  mark.src = document.querySelector(".brand .mark")?.getAttribute("src") || "";
  mark.alt = "";
  mark.width = mark.height = 44;
  if (state.incognito) {
    const ghost = icon("ghost");
    ghost.setAttribute("class", "icon hello-ghost");
    const facts = node("ul", "incognito-facts");
    for (const line of [
      tr("Der Chat steht in keiner Liste und keiner Suche und wird nicht exportiert."),
      tr("Ich lese und ändere kein Gedächtnis: weder deins noch das des Haushalts oder eines Projekts."),
      tr("Er wird gelöscht, sobald du ihn verlässt oder die Seite schließt. Dateien, die ich erstelle, verschwinden mit ihm."),
    ]) facts.append(node("li", "", line));
    hello.append(
      ghost,
      node("h2", "", tr("Inkognito-Chat")),
      node("p", "", tr("Hier bleibt nichts zurück.")),
      facts,
      node("p", "hello-note", tr("Zum Antworten verarbeitet der KI-Anbieter deine Nachrichten trotzdem. Was ich in Home Assistant oder anderen Diensten ausführe, steht dort weiterhin im Protokoll.")),
    );
    thread.append(hello);
    return;
  }
  hello.classList.add("hello-start");  // Handy: Begrüßung zentriert, ohne Vorschläge (siehe CSS)
  hello.append(
    mark,
    node("h2", "", greeting()),
    node("p", "", project ? tr("Neuer Chat im Projekt „{0}“", project.name) : tr("Womit kann ich helfen?")),
  );
  if (project?.instructions) hello.append(node("p", "hello-note", tr("Die Projektanweisungen gelten für diesen Chat.")));
  const grid = node("div", "starters");
  for (const starter of STARTERS) {
    const card = node("button", "starter");
    card.type = "button";
    const text = node("span", "starter-text");
    text.append(node("b", "", starter.label), node("small", "", starter.hint));
    card.append(text);
    card.addEventListener("click", () => {
      const input = $("input");
      input.value = starter.prompt;
      autosize();
      input.focus();
      input.setSelectionRange(input.value.length, input.value.length);
    });
    grid.append(card);
  }
  hello.append(grid);
  thread.append(hello);
}

// ---------------------------------------------- Dateien und Vorschau aus Antworten
// Antworten bestehen aus Text. Codeblöcke lassen sich als Datei speichern, vollständige HTML-Seiten
// als abgeschottete Vorschau anzeigen (Server: nur im Arbeitsspeicher, siehe previews.py).

async function saveFile(name, text, mime) {
  const file = new File([text], name, { type: mime });
  const touch = window.matchMedia("(pointer: coarse)").matches;
  if (touch && navigator.canShare?.({ files: [file] })) {
    // Auf dem Handy ist das Teilen-Fenster („In Dateien sichern“) der verlässliche Weg.
    try { await navigator.share({ files: [file] }); return true; } catch (err) { if (err.name === "AbortError") return false; }
  }
  const url = URL.createObjectURL(file);
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
  return true;
}

function toolIcon(button, name, label) {
  button.replaceChildren(icon(name));
  button.title = label;
  button.setAttribute("aria-label", label);
}

// HTML aus Antworten läuft in einer festen, abgeschotteten Rahmenseite (preview-frame). Der Text geht erst hier im
// Browser per postMessage hinein; der Server bekommt ihn dafür nicht und gibt ihn nie als Seite zurück.
const previewPages = new WeakMap(); // Rahmen -> HTML
window.addEventListener("message", (event) => {
  if (event.data?.type !== "preview-ready") return;
  for (const frame of document.querySelectorAll("iframe[data-preview]")) {
    if (frame.contentWindow === event.source) frame.contentWindow.postMessage({ type: "render", html: previewPages.get(frame) }, "*");
  }
});

function previewFrame(html, title) {
  const frame = document.createElement("iframe");
  frame.setAttribute("sandbox", "allow-scripts");
  frame.setAttribute("referrerpolicy", "no-referrer");
  frame.dataset.preview = "1";
  frame.title = title;
  previewPages.set(frame, html);
  frame.src = "preview-frame";
  return frame;
}

function togglePreview(anchor, button, html) {
  const open = anchor.nextElementSibling?.classList.contains("preview") ? anchor.nextElementSibling : null;
  if (open) { open.remove(); toolIcon(button, "eye", tr("Vorschau")); return; }
  const box = node("div", "preview");
  const bar = node("div", "preview-bar");
  const full = node("button", "", tr("Vollbild"));
  full.type = "button";
  full.addEventListener("click", () => { box.classList.toggle("full"); full.textContent = box.classList.contains("full") ? tr("Schließen") : tr("Vollbild"); });
  bar.append(node("span", "", tr("Vorschau (ohne Netzwerkzugriff)")), full);
  box.append(bar, previewFrame(html, tr("Vorschau")));
  anchor.after(box);
  toolIcon(button, "eyeOff", tr("Schließen"));
  box.scrollIntoView({ block: "center", behavior: "smooth" });
}

window.kiFile = { save: saveFile, preview: togglePreview };
window.kiIcon = icon;

// Inhalt eines eingefügten Textes in einem Fenster zeigen (mit Kopieren).
function openPasted(file) {
  openSheet({
    title: file.name,
    sub: tr("{0} Zeichen", file.text.length.toLocaleString(kiLocale)),
    ok: tr("Schließen"),
    wide: true,
    panel: (body) => {
      const copy = node("button", "pill ghost small pasted-copy", tr("Kopieren"));
      copy.type = "button";
      copy.addEventListener("click", async () => {
        try { await navigator.clipboard.writeText(file.text); toast(tr("Kopiert.")); } catch { toast(tr("Kopieren nicht möglich.")); }
      });
      body.append(node("pre", "pasted-view", file.text), copy);
    },
  });
}

// Jeder Anhang ist eine gleich große Karte (wie bei Claude): eingefügter Text zeigt seinen Anfang, ein Bild sich selbst, andere
// Dateien Symbol und Namen. Unten links steht die Art („Eingefügt“, „Bild“, „PDF“ …), rechts bei eingefügtem Text der Stift.
// Antippen öffnet Text oder Bild in einem Fenster; der Stift (nur vor dem Senden) bearbeitet den Text.
function openImage(file, group = [file]) {
  const images = group.filter((f) => f.kind === "image");
  if (!images.includes(file)) images.push(file);
  const many = images.length > 1;
  let index = images.indexOf(file);
  let url = "";
  const subText = (f) => [f.size ? formatSize(f.size) : "", many ? `${index + 1}/${images.length}` : ""].filter(Boolean).join(" · ");
  let show = () => {};
  openSheet({
    title: file.name,
    sub: subText(file),
    ok: tr("Schließen"),
    wide: true,
    panel: (body) => {
      const stage = node("div", "image-stage");
      const draw = (f) => {
        if (url) { URL.revokeObjectURL(url); url = ""; }
        stage.querySelector(".image-view, .image-gone")?.remove();
        if (f.blob) url = URL.createObjectURL(f.blob);
        if (url || f.thumb) {
          const img = node("img", "image-view");
          img.alt = f.name;
          img.src = url || f.thumb;
          img.draggable = false;
          stage.prepend(img);
        } else if (f.file_id && !f.gone) {
          // Nach dem Neuladen liegt das Bild nur noch auf dem Server (Kopie im Chat, Aufbewahrung wie bei Bildern der KI)
          const img = node("img", "image-view");
          img.alt = f.name;
          img.draggable = false;
          stage.prepend(img);
          imageUrl({ id: f.file_id }).then(
            (src) => { if (img.isConnected) img.src = src; },
            () => { if (img.isConnected) img.replaceWith(node("p", "image-gone", tr("Das Bild ist nicht mehr verfügbar."))); },
          );
        } else if (f.file_id) {
          stage.prepend(node("p", "image-gone", tr("Das Bild ist nicht mehr verfügbar.")));
        } else {
          stage.prepend(node("p", "image-gone", tr("Das Bild liegt nicht mehr vor. Es wurde nur für die Antwort der KI verwendet.")));
        }
      };
      show = (i) => {
        index = (i + images.length) % images.length;
        const f = images[index];
        $("sheet-title").textContent = f.name;
        $("sheet-sub").textContent = subText(f);
        draw(f);
      };
      draw(file);
      body.append(stage);
      if (many) {
        const nav = (label, cls, step) => {
          const b = node("button", `image-nav ${cls}`);
          b.type = "button";
          b.title = label;
          b.setAttribute("aria-label", label);
          b.append(icon("chevron"));
          b.addEventListener("click", () => show(index + step));
          return b;
        };
        stage.append(nav(tr("Vorheriges Bild"), "prev flip", -1), nav(tr("Nächstes Bild"), "next", 1));
        // Wischen am Handy: nach links = nächstes, nach rechts = vorheriges Bild
        let from = null;
        stage.addEventListener("touchstart", (event) => { from = event.touches.length === 1 ? event.touches[0].clientX : null; }, { passive: true });
        stage.addEventListener("touchend", (event) => {
          if (from === null) return;
          const dx = event.changedTouches[0].clientX - from;
          from = null;
          if (Math.abs(dx) > 50) show(index + (dx < 0 ? 1 : -1));
        }, { passive: true });
      }
    },
  });
  const onKey = (event) => {
    if (!many || $("sheet").hidden || /^(INPUT|TEXTAREA)$/.test(event.target?.tagName || "")) return;
    if (event.key === "ArrowLeft") { event.preventDefault(); show(index - 1); }
    else if (event.key === "ArrowRight") { event.preventDefault(); show(index + 1); }
  };
  document.addEventListener("keydown", onKey);
  const release = new MutationObserver(() => {
    if (!$("sheet").hidden) return;
    if (url) URL.revokeObjectURL(url);
    document.removeEventListener("keydown", onKey);
    release.disconnect();
  });
  release.observe($("sheet"), { attributes: true, attributeFilter: ["hidden"] });
}

function attachCard(file, { onEdit = null, onRemove = null, group = null } = {}) {
  const pasted = !!(file.pasted && file.text);
  const isImage = file.kind === "image";
  const card = node("div", `paste-card${isImage ? " is-image" : ""}${pasted ? "" : isImage ? "" : " is-file"}`);
  const label = pasted ? tr("Eingefügt") : (KIND_LABEL[file.kind] || tr("Datei"));
  card.title = `${file.name} · ${formatSize(file.size ?? file.text?.length ?? 0)}`;
  if (pasted) card.append(node("div", "paste-snippet", file.text.slice(0, 280)));
  else if (isImage) {
    const pic = node("div", "paste-pic");
    if (file.thumb) pic.style.backgroundImage = `url("${file.thumb}")`;
    else pic.append(icon("picture"));
    if (!file.thumb && file.file_id && !file.gone) {
      // geladener Chat: Das Bild kommt aus der Kopie auf dem Server
      imageUrl({ id: file.file_id }).then((src) => { pic.style.backgroundImage = `url("${src}")`; pic.replaceChildren(); }, () => {});
    }
    card.append(pic);
  } else {
    const info = node("div", "paste-file");
    info.append(icon("file"), node("span", "paste-file-name", file.name));
    card.append(info);
  }
  const foot = node("div", "paste-foot");
  foot.append(node("span", "paste-tag", label));
  const button = (cls, name, text, handler) => {
    const b = node("button", cls);
    b.type = "button";
    b.setAttribute("aria-label", text);
    b.title = text;
    b.append(icon(name));
    b.addEventListener("click", (event) => { event.stopPropagation(); handler(); });
    return b;
  };
  if (onEdit && pasted) foot.append(button("paste-btn", "edit", tr("Eingefügten Text bearbeiten"), onEdit));
  card.append(foot);
  if (onRemove) card.append(button("paste-x", "close", tr("{0} entfernen", file.name), onRemove));
  const open = pasted ? () => openPasted(file) : isImage ? () => openImage(file, group || [file]) : null;
  if (open) {
    card.tabIndex = 0;
    card.setAttribute("role", "button");
    card.setAttribute("aria-label", tr("{0} ansehen", file.name));
    card.classList.add("viewable");
    card.addEventListener("click", open);
    card.addEventListener("keydown", (event) => { if ((event.key === "Enter" || event.key === " ") && event.target === card) { event.preventDefault(); open(); } });
  }
  return card;
}

// Text eines eingefügten Anhangs ändern (im Eingabefeld oder beim Bearbeiten einer Nachricht).
function editPasted(file, after) {
  let area = null;
  openSheet({
    title: tr("Eingefügten Text bearbeiten"),
    ok: tr("Speichern"),
    panel: (body) => {
      area = document.createElement("textarea");
      area.className = "field area pasted-area";
      area.value = file.text;
      area.maxLength = PASTE_MAX_CHARS;
      area.spellcheck = false;
      area.setAttribute("aria-label", tr("Eingefügter Text"));
      body.append(area);
    },
    onOk: async () => {
      if (!area.value.trim()) { toast(tr("Der Text darf nicht leer sein.")); return false; }
      file.text = area.value;
      if ("blob" in file) { file.blob = new Blob([file.text], { type: "text/plain;charset=utf-8" }); file.size = file.blob.size; }
      after();
      return true;
    },
  });
}

function fileChip(file, removable, group = null) {
  return attachCard(file, { group, ...(removable ? { onEdit: () => editPasted(file, renderTray), onRemove: () => removeFile(file) } : {}) });
}

// Aktionen der KI (Home Assistant, Server, Web, Dateien …): eine Zeile mit Zusammenfassung und Pfeil, aufgeklappt die ganze Liste (wie bei Claude).
// Sie ist auch während der Antwort eingeklappt; was gerade läuft, zeigt die Warteanzeige darunter (makeBusy). Die Liste aktualisiert sich laufend.
const ACTION_TEXT = {
  running: tr("läuft …"), waiting: tr("wartet auf deine Antwort"), ok: "", error: tr("fehlgeschlagen"), denied: tr("abgelehnt"), abgebrochen: tr("abgebrochen"),
};

// Aktionsarten, die in der Zusammenfassung der Liste eine eigene Angabe haben; alle anderen zählen als „weitere Schritte“.
const ACTION_KINDS = ["read", "execute", "write", "knowledge", "knowledge-write", "memory", "memory-read", "skill", "skill-ext", "skill-write", "file", "file-edit", "file-read", "code", "schedule", "image", "web", "gh-read", "gh-write", "mcp-read", "mcp-write", "srv-read", "srv-write"];

// Was in der Schrittzeile steht: Gedächtnis-Änderungen (Hinweis unter der Antwort), Artefakte (Karten), der Modellwechsel und Rückfragen haben ihren eigenen Platz.
const isStep = (a) => !(a.kind === "memory" && a.status === "ok") && a.kind !== "artifact" && a.kind !== "model" && a.kind !== "question";

function actionsEl(list = [], open = false) {
  const box = document.createElement("details");
  box.className = "act-log";
  box.open = open;
  const head = document.createElement("summary");
  box.append(head, node("ul", "act-list"));
  const thumbs = new Map(); // behalten, damit Miniaturen bei jeder neuen Aktion nicht neu laden
  let shots = [];
  const thumbFor = (file, where) => {
    const key = `${where}:${file.id}`;
    if (!thumbs.has(key)) thumbs.set(key, shotThumb(file, () => shots));
    return thumbs.get(key);
  };
  box.update = (all) => {
    // Gelungene Gedächtnis-Änderungen zeigt der Hinweis unter der Antwort (memoryNoteEl); hier stehen sie nicht doppelt.
    const items = all.filter(isStep);
    const ha = items.filter((a) => ["read", "execute", "write"].includes(a.kind));
    const changes = ha.filter((a) => a.kind !== "read").length;
    const kontext = items.filter((a) => a.kind === "knowledge").length;
    const memory = items.filter((a) => a.kind === "memory").length;
    const noted = items.filter((a) => a.kind === "knowledge-write" && a.status === "ok").length;
    const skillsSaved = items.filter((a) => a.kind === "skill-write" && a.status === "ok").length;
    const skillsUsed = items.filter((a) => (a.kind === "skill" || a.kind === "skill-ext") && a.label.startsWith(tr("Skill genutzt"))).length;
    const made = items.filter((a) => a.kind === "file" && a.status === "ok").length;
    const edited = items.filter((a) => a.kind === "file-edit" && a.status === "ok").length;
    const looked = items.filter((a) => a.kind === "file-read").length;
    const pics = items.filter((a) => a.kind === "image" && a.status === "ok").length;
    const gh = items.filter((a) => a.kind === "gh-read" || a.kind === "gh-write");
    const ghChanges = gh.filter((a) => a.kind === "gh-write" && a.status === "ok").length;
    const mcp = items.filter((a) => a.kind === "mcp-read" || a.kind === "mcp-write");
    const mcpChanges = mcp.filter((a) => a.kind === "mcp-write" && a.status === "ok").length;
    const other = items.filter((a) => a.kind === "memory-read").length;
    const srv = items.filter((a) => a.kind === "srv-read" || a.kind === "srv-write");
    const srvChanges = srv.filter((a) => a.kind === "srv-write" && a.status === "ok").length;
    const web = items.filter((a) => a.kind === "web");
    const searches = web.filter((a) => a.label.startsWith(tr("Websuche"))).length;
    const pages = web.length - searches;
    const parts = [];
    if (web.length) {
      const bits = [];
      if (searches) bits.push(trn(searches, "1 Suche", "{0} Suchen"));
      if (pages) bits.push(trn(pages, "1 Seite gelesen", "{0} Seiten gelesen"));
      parts.push(tr("Recherche im Web ({0})", bits.join(", ")));
    }
    if (ha.length) parts.push(trn(ha.length, "1 Aktion in Home Assistant", "{0} Aktionen in Home Assistant") + (changes ? trn(changes, ", davon 1 Änderung", ", davon {0} Änderungen") : ""));
    if (gh.length) parts.push(trn(gh.length, "1 Aktion bei GitHub", "{0} Aktionen bei GitHub") + (ghChanges ? trn(ghChanges, ", davon 1 Änderung", ", davon {0} Änderungen") : ""));
    if (mcp.length) parts.push(trn(mcp.length, "1 Aktion über Konnektoren", "{0} Aktionen über Konnektoren") + (mcpChanges ? trn(mcpChanges, ", davon 1 Änderung", ", davon {0} Änderungen") : ""));
    if (srv.length) parts.push(trn(srv.length, "1 Aktion auf Servern", "{0} Aktionen auf Servern") + (srvChanges ? trn(srvChanges, ", davon 1 Änderung", ", davon {0} Änderungen") : ""));
    if (kontext) parts.push(trn(kontext, "im Kontext nachgeschlagen", "{0}× im Kontext nachgeschlagen"));
    if (skillsSaved) parts.push(trn(skillsSaved, "Skill gespeichert", "{0} Skills gespeichert"));
    if (skillsUsed) parts.push(trn(skillsUsed, "Skill genutzt", "{0} Skills genutzt"));
    if (memory) parts.push(trn(memory, "Gedächtnis aktualisiert", "Gedächtnis {0}× aktualisiert"));
    if (noted) parts.push(trn(noted, "Im Projektkontext gespeichert", "{0}× im Projektkontext gespeichert"));
    if (made) parts.push(trn(made, "Datei erstellt", "{0} Dateien erstellt"));
    if (edited) parts.push(trn(edited, "Datei bearbeitet", "{0} Dateien bearbeitet"));
    const coded = items.filter((a) => a.kind === "code").length;
    if (coded) parts.push(trn(coded, "Code ausgeführt", "{0}× Code ausgeführt"));
    const planned = items.filter((a) => a.kind === "schedule" && a.status === "ok").length;
    if (planned) parts.push(trn(planned, "Aufgabe geplant", "{0} Aufgaben geplant"));
    if (pics) parts.push(trn(pics, "Bild erzeugt", "{0} Bilder erzeugt"));
    else if (items.some((a) => a.kind === "image")) parts.push(tr("Bild erzeugen"));
    const tried = items.filter((a) => a.kind === "file").length;
    if (!made && tried) parts.push(tr("Datei erstellen"));
    const triedEdit = items.filter((a) => a.kind === "file-edit").length;
    if (!edited && triedEdit) parts.push(tr("Datei bearbeiten"));
    if (looked && !made && !edited && !triedEdit) parts.push(trn(looked, "Datei angesehen", "{0} Dateien angesehen"));
    const lookedUp = items.filter((a) => a.kind === "memory-read" && a.label.startsWith(tr("Smarthome-Überblick"))).length;
    if (!parts.length && other - lookedUp > 0) parts.push(tr("Gedächtnis angesehen"));
    if (!parts.length && lookedUp) parts.push(tr("Smarthome-Überblick nachgesehen"));
    // Arten ohne eigene Zeile oben zählen als „weitere Schritte“; die Zusammenfassung ist nie leer (sonst bliebe nur der Pfeil)
    const rest = items.filter((a) => !ACTION_KINDS.includes(a.kind)).length;
    if (rest) parts.push(trn(rest, "1 weiterer Schritt", "{0} weitere Schritte"));
    if (!parts.length && items.length) parts.push(trn(items.length, "1 Schritt", "{0} Schritte"));
    const problems = items.filter((a) => ["error", "denied", "abgebrochen"].includes(a.status)).length;
    head.textContent = parts.join(" · ");
    if (problems) head.append(parts.length ? " · " : "", node("span", "act-problem", trn(problems, "1 nicht ausgeführt", "{0} nicht ausgeführt"))); // nur dieser Teil ist rot
    box.hidden = items.length === 0;
    shots = shotsOf(items);
    head.classList.toggle("has-shot", shots.length > 0);
    if (shots.length) {
      const strip = node("span", "act-shots");
      if (shots.length > 3) strip.append(node("span", "act-shot-more", `+${shots.length - 3}`));
      strip.append(...shots.slice(-3).map((f) => thumbFor(f, "head")));
      const text = node("span", "act-head-text");
      text.append(...head.childNodes);
      head.append(text, strip);
    }
    // Aufgeklappte Einzelheiten bleiben beim laufenden Aktualisieren offen (Schritte behalten ihre Reihenfolge)
    const openAt = new Set([...box.lastChild.children].flatMap((li, i) => (li.classList.contains("open") ? [i] : [])));
    box.lastChild.replaceChildren(...items.map((a) => {
      const li = actionLine(a);
      for (const file of shotsOf([a])) li.firstChild.append(thumbFor(file, "row"));
      return li;
    }));
    for (const i of openAt) box.lastChild.children[i]?.querySelector(".act-toggle")?.click();
  };
  box.update(list);
  return box;
}

function actionLine(a) {
  const li = node("li", `act-line ${a.status} ${a.kind}`);
  const mark = a.status === "running" ? node("span", "run-spin")
    : a.status === "ok" ? icon("check")
    : a.status === "waiting" ? icon("bolt")
    : icon("close");
  const row = node("div", "act-row");
  row.append(mark, node("span", "act-label", a.label));
  const text = a.status === "error" && a.note ? a.note : ACTION_TEXT[a.status] || "";
  if (text) row.append(node("span", "act-state", text));
  if (a.link && a.link.startsWith("https://github.com/")) {
    const link = node("a", "act-link", tr("Öffnen"));
    link.href = a.link;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    row.append(link);
  }
  li.append(row);
  if (a.detail) {
    // Einzelheiten des Schritts wie bei Claude: Zeile klappt auf und zeigt die „Anfrage“ als Code
    li.classList.add("has-detail");
    const head = node("button", "act-toggle");
    head.type = "button";
    head.setAttribute("aria-expanded", "false");
    head.setAttribute("aria-label", tr("Einzelheiten anzeigen"));
    const box = node("div", "act-detail");
    box.hidden = true;
    const pre = node("pre", "act-code");
    pre.textContent = a.detail;
    box.append(node("div", "act-detail-title", tr("Anfrage")), pre);
    head.addEventListener("click", () => {
      const open = box.hidden;
      box.hidden = !open;
      li.classList.toggle("open", open);
      head.setAttribute("aria-expanded", String(open));
    });
    row.append(head);
    li.append(box);
  }
  return li;
}

// Bildschirmfotos der KI (Seite angesehen): kein großes Bild im Chat, sondern eine Miniatur rechts an der Aktion; Klick vergrößert.
function shotThumb(file, group) {
  const button = node("button", "act-shot");
  button.type = "button";
  button.disabled = !!file.gone;
  button.title = file.gone ? tr("{0} (abgelaufen)", file.name) : tr("Bildschirmfoto ansehen");
  button.setAttribute("aria-label", file.gone ? tr("{0} (abgelaufen)", file.name) : tr("Bildvorschau öffnen: {0}", file.name));
  if (file.gone) button.append(icon("picture"));
  else {
    const pic = document.createElement("img");
    pic.alt = "";
    pic.decoding = "async";
    button.append(pic);
    imageUrl(file).then((url) => { pic.src = url; }, () => button.replaceChildren(icon("picture")));
  }
  button.addEventListener("click", (event) => {
    event.preventDefault(); // sonst klappt die Schrittzeile mit auf
    event.stopPropagation();
    openImageView(group(), file.id, button);
  });
  return button;
}

const shotsOf = (items) => items.filter((a) => a.file && a.file.engine === "screen" && a.status === "ok").map((a) => a.file);

// Dateien, die die KI erzeugt hat (Word, Excel, PDF …): eine Karte je Datei unter der Antwort, Download über den Server.
const FILE_TYPES = {
  docx: [tr("Word-Dokument"), "doc"], xlsx: [tr("Excel-Tabelle"), "sheet"], pptx: [tr("Präsentation"), "slides"], pdf: [tr("PDF-Dokument"), "pdf"],
  ps1: [tr("PowerShell-Skript"), "code"], psm1: [tr("PowerShell-Modul"), "code"], sh: [tr("Shell-Skript"), "code"], bash: [tr("Shell-Skript"), "code"],
  bat: [tr("Batch-Datei"), "code"], cmd: [tr("Batch-Datei"), "code"], py: [tr("Python-Skript"), "code"], js: ["JavaScript", "code"],
  csv: [tr("CSV-Tabelle"), "sheet"], tsv: [tr("Tabelle"), "sheet"], json: [tr("JSON-Datei"), "code"], yaml: [tr("YAML-Datei"), "code"], yml: [tr("YAML-Datei"), "code"],
  md: [tr("Markdown"), "doc"], txt: [tr("Textdatei"), "doc"], html: [tr("HTML-Seite"), "code"], xml: [tr("XML-Datei"), "code"],
};

function fileTypeOf(name) {
  const ext = (name.split(".").pop() || "").toLowerCase();
  return FILE_TYPES[ext] || [tr("{0}-Datei", ext.toUpperCase()), "code"];
}

async function downloadOutFile(file, card) {
  card.classList.add("busy-dl");
  try {
    const response = await fetch(`api/files/${encodeURIComponent(file.id)}`, { credentials: "same-origin", headers: { "X-Requested-With": "ki-chat" } });
    if (response.status === 404) { card.classList.add("gone"); toast(tr("Diese Datei ist abgelaufen.")); return; }
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const blob = await response.blob();
    await saveFile(file.name, blob, blob.type || "application/octet-stream");
  } catch {
    toast(tr("Der Download hat nicht geklappt."));
  } finally {
    card.classList.remove("busy-dl");
  }
}

// Klick auf die Karte öffnet die Datei im Fenster neben dem Chat (Vorschau, Bearbeiten, Kopieren); der Pfeil rechts lädt sie herunter.
function fileCard(file) {
  const [label, tone] = fileTypeOf(file.name);
  const card = node("div", `out-card file-card tone-${tone}${file.gone ? " gone" : ""}${fileUi.id && fileUi.file && fileUi.file.id === file.id ? " open" : ""}`);
  card.dataset.file = file.id;
  const open = node("button", "out-open");
  open.type = "button";
  open.disabled = !!file.gone;
  open.setAttribute("aria-label", file.gone ? tr("{0} (abgelaufen)", file.name) : tr("{0} öffnen", file.name));
  const tile = node("span", "out-tile");
  tile.append(icon("file"));
  const meta = node("span", "out-meta");
  meta.append(node("b", "", file.name), node("small", "", file.gone ? tr("Abgelaufen") : `${label} · ${formatSize(file.size)}`));
  open.append(tile, meta);
  const get = node("button", "out-get");
  get.type = "button";
  get.disabled = !!file.gone;
  get.title = tr("Herunterladen");
  get.setAttribute("aria-label", file.gone ? tr("{0} (abgelaufen)", file.name) : tr("{0} herunterladen", file.name));
  get.append(icon("download"));
  open.addEventListener("click", () => openFile(file, card).catch(() => toast(tr("Die Datei konnte nicht geöffnet werden."))));
  get.addEventListener("click", () => downloadOutFile(file, card));
  card.append(open, get);
  return card;
}

// In einem Projekt-Chat steht neben der Dateikarte ein Knopf, der die Datei im Projekt ablegt (dann bleibt sie, statt nach einigen Tagen abzulaufen).
async function saveFileToProject(file, button) {
  const chat = state.chats.find((c) => c.id === state.activeId);
  if (!chat) return;
  button.disabled = true;
  try {
    const answer = await api(`api/chats/${encodeURIComponent(chat.id)}/files/${encodeURIComponent(file.id)}/to-project`, { method: "POST" });
    button.classList.add("done");
    toast(answer.replaced ? tr("Im Projekt ersetzt: {0}", answer.name) : tr("Im Projekt abgelegt: {0}", answer.name));
    loadAll().catch(() => {});
  } catch (err) {
    button.disabled = false;
    toast(errorText(err, tr("Ablegen hat nicht geklappt.")));
  }
}

function fileCardWithSave(file) {
  const card = fileCard(file);
  const chat = state.chats.find((c) => c.id === state.activeId);
  if (!chat || !chat.project_id || file.gone || file.image) return card;
  const wrap = node("div", "out-wrap");
  const save = node("button", "icon-btn out-save");
  save.type = "button";
  save.title = tr("Im Projekt ablegen");
  save.setAttribute("aria-label", tr("{0} im Projekt ablegen", file.name));
  save.append(icon("stack"));
  save.addEventListener("click", () => saveFileToProject(file, save));
  wrap.append(card, save);
  return wrap;
}

// ------------------------------------------------- Bilder
// Bilder (von OpenAI, Google oder als SVG gezeichnet) erscheinen als Vorschaukarte; ein Klick öffnet die Bildvorschau.
const imageUrls = new Map(); // Datei-ID -> Promise mit der Blob-Adresse (die Anfrage braucht den Header, ein <img src> kann ihn nicht senden)
const IMAGE_CACHE = 40;

function imageUrl(file) {
  if (!imageUrls.has(file.id)) {
    const loading = fetch(`api/files/${encodeURIComponent(file.id)}`, { credentials: "same-origin", headers: { "X-Requested-With": "ki-chat" } })
      .then(async (response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return URL.createObjectURL(await response.blob());
      })
      .catch((err) => { imageUrls.delete(file.id); throw err; });
    imageUrls.set(file.id, loading);
    if (imageUrls.size > IMAGE_CACHE) {
      const [oldId, old] = imageUrls.entries().next().value;
      imageUrls.delete(oldId);
      old.then((url) => URL.revokeObjectURL(url), () => {});
    }
  }
  return imageUrls.get(file.id);
}

const IMAGE_ENGINES = { openai: "OpenAI", google: "Google" };
function imageInfo(file) {
  const bits = [file.engine === "svg" ? tr("gezeichnet (SVG)") : file.engine === "screen" ? tr("Bildschirmfoto") : IMAGE_ENGINES[file.engine] || ""];
  if (file.version > 1) bits.push(tr("Version {0}", file.version));
  if (file.w && file.h) bits.push(`${file.w}×${file.h}`);
  return bits.filter(Boolean).join(" · ");
}

function imageCard(file, group) {
  const card = node("button", `img-card${file.gone ? " gone" : ""}`);
  card.type = "button";
  card.disabled = !!file.gone;
  card.setAttribute("aria-label", file.gone ? tr("{0} (abgelaufen)", file.name) : tr("Bildvorschau öffnen: {0}", file.name));
  const frame = node("span", "img-frame");
  if (file.w && file.h) {
    frame.style.aspectRatio = `${file.w} / ${file.h}`;
    frame.style.width = `min(100%, 360px, ${Math.round((320 * file.w) / file.h)}px)`;
  }
  const pic = document.createElement("img");
  pic.alt = "";
  pic.decoding = "async";
  frame.append(pic);
  const caption = node("span", "img-cap");
  caption.append(node("b", "", file.name), node("small", "", file.gone ? tr("Abgelaufen") : imageInfo(file)));
  card.append(frame, caption);
  if (file.gone) frame.classList.add("failed");
  else {
    imageUrl(file).then((url) => { pic.src = url; frame.classList.add("loaded"); }, () => frame.classList.add("failed"));
    card.addEventListener("click", () => openImageView(card.group(), file.id, card));
  }
  card.group = () => group();
  card.fileId = file.id;
  return card;
}

function imagePending(action) {
  const drawing = action.label.startsWith(tr("Bild zeichnen"));
  const waiting = action.status === "waiting";
  const card = node("div", `img-card pending${waiting ? " waiting" : ""}`);
  card.setAttribute("role", "status");
  const frame = node("span", "img-frame");
  frame.append(icon("picture"));
  const caption = node("span", "img-cap");
  caption.append(
    node("b", "", waiting ? tr("Wartet auf deine Freigabe") : drawing ? tr("Bild wird gezeichnet …") : tr("Bild wird erzeugt …")),
    node("small", "", action.label.replace(/^[^:]*:\s*/, "")),
  );
  card.append(frame, caption);
  return card;
}

let imageView = null;

function closeImageView() {
  if (!imageView) return;
  const { back, onKey, opener } = imageView;
  document.removeEventListener("keydown", onKey, true);
  document.body.classList.remove("imgview-open");
  back.remove();
  imageView = null;
  if (opener?.isConnected) opener.focus();
}

// Bildvorschau: das Bild groß, Herunterladen, Schließen; bei mehreren Bildern einer Antwort blättern (Pfeiltasten).
function openImageView(files, id, opener) {
  closeImageView();
  let index = Math.max(0, files.findIndex((f) => f.id === id));
  const back = node("div", "imgview");
  back.setAttribute("role", "dialog");
  back.setAttribute("aria-modal", "true");
  back.setAttribute("aria-label", tr("Bildvorschau"));
  const bar = node("div", "imgview-bar");
  const title = node("div", "imgview-title");
  const name = node("b");
  const info = node("small");
  title.append(name, info);
  const tool = (label, iconName, cls = "") => {
    const b = node("button", `imgview-btn ${cls}`.trim());
    b.type = "button";
    b.title = label;
    b.setAttribute("aria-label", label);
    b.append(icon(iconName));
    return b;
  };
  const prev = tool(tr("Vorheriges Bild"), "chevron", "flip");
  const next = tool(tr("Nächstes Bild"), "chevron");
  const save = tool(tr("Herunterladen"), "download");
  const close = tool(tr("Schließen"), "close");
  bar.append(title, ...(files.length > 1 ? [prev, next] : []), save, close);
  const stage = node("div", "imgview-stage");
  const pic = document.createElement("img");
  pic.alt = "";
  pic.draggable = false;
  const note = node("p", "imgview-note");
  stage.append(pic, note);
  back.append(bar, stage);
  const show = (i) => {
    index = (i + files.length) % files.length;
    const file = files[index];
    name.textContent = file.name;
    info.textContent = files.length > 1 ? `${imageInfo(file)} · ${index + 1}/${files.length}` : imageInfo(file);
    stage.classList.remove("zoom", "failed");
    pic.removeAttribute("src");
    note.textContent = tr("Bild wird geladen …");
    imageUrl(file).then((url) => { if (files[index] === file) { pic.src = url; note.textContent = ""; } }, () => { stage.classList.add("failed"); note.textContent = tr("Das Bild ist nicht mehr verfügbar."); });
  };
  prev.addEventListener("click", () => show(index - 1));
  next.addEventListener("click", () => show(index + 1));
  save.addEventListener("click", () => downloadOutFile(files[index], save));
  close.addEventListener("click", closeImageView);
  // Klick auf das Bild: Originalgröße (zum Verschieben scrollbar) und zurück; Klick daneben schließt.
  pic.addEventListener("click", () => stage.classList.toggle("zoom"));
  stage.addEventListener("click", (event) => { if (event.target === stage) closeImageView(); });
  const onKey = (event) => {
    if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); closeImageView(); }
    else if (event.key === "ArrowLeft" && files.length > 1) { event.preventDefault(); show(index - 1); }
    else if (event.key === "ArrowRight" && files.length > 1) { event.preventDefault(); show(index + 1); }
    else if (event.key === "Tab") {
      const stops = [...back.querySelectorAll("button")];
      const at = stops.indexOf(document.activeElement);
      event.preventDefault();
      stops[(at + (event.shiftKey ? -1 : 1) + stops.length) % stops.length].focus();
    }
  };
  document.addEventListener("keydown", onKey, true);
  document.body.classList.add("imgview-open");
  document.body.append(back);
  imageView = { back, onKey, opener };
  show(index);
  close.focus();
}

function fileCardsEl(actions) {
  const box = node("div", "out-cards");
  const made = new Map(); // Bildkarten behalten, damit sie bei jeder neuen Aktion nicht neu geladen werden
  let images = [];
  box.update = (items) => {
    const files = items.filter((a) => a.file && a.status === "ok").map((a) => a.file);
    const pending = items.filter((a) => a.kind === "image" && (a.status === "running" || a.status === "waiting"));
    images = files.filter((f) => f.image && f.engine !== "screen");
    const cards = images.map((f) => {
      if (!made.has(f.id)) made.set(f.id, imageCard(f, () => images));
      return made.get(f.id);
    });
    const others = files.filter((f) => !f.image);
    box.hidden = cards.length === 0 && others.length === 0 && pending.length === 0;
    box.replaceChildren(...cards, ...pending.map(imagePending), ...others.map(fileCardWithSave));
  };
  box.update(actions);
  return box;
}

// ----------------------------------------------------------------------------------------------------------------
// Artefakte: eigenständige Ergebnisse der KI (Seite, Grafik, Dokument, Code). Unter der Antwort steht eine Karte, daneben
// öffnet sich ein Fenster mit Vorschau und Code. HTML läuft in der abgeschotteten Vorschau (kein Netzwerk), SVG nur als Bild.
const artifactKinds = () => ({
  html: [tr("Seite"), "globe"], svg: [tr("Grafik"), "picture"], markdown: [tr("Dokument"), "note"], code: [tr("Code"), "code"], mermaid: [tr("Diagramm"), "diagram"],
});

function artifactKindText(a) {
  const [label] = artifactKinds()[a.kind] || [tr("Artefakt"), "code"];
  return a.kind === "code" && a.language && a.language !== "text" ? `${label} · ${a.language}` : label;
}

const artifactUi = { id: null, data: null, tab: "preview", seen: new Set(), editing: false };
// Erzeugte Dateien öffnen im selben Fenster wie Artefakte; es ist immer nur eins von beiden offen.
const fileUi = { id: null, data: null, file: null, tab: "preview", editing: false, versions: null, view: null, viewError: "" };

function artifactCard(a) {
  const [, ic] = artifactKinds()[a.kind] || [0, "code"];
  const card = node("button", `out-card art-card${artifactUi.id === a.id ? " open" : ""}`);
  card.type = "button";
  card.dataset.artifact = a.id;
  card.setAttribute("aria-label", tr("{0} öffnen", a.title));
  const tile = node("span", "out-tile");
  tile.append(icon(ic));
  const meta = node("span", "out-meta");
  meta.append(node("b", "", a.title), node("small", "", `${artifactKindText(a)} · ${tr("Version {0}", a.version)}`));
  card.append(tile, meta);
  card.addEventListener("click", () => openArtifact(a.id).catch(() => toast(tr("Das Artefakt konnte nicht geöffnet werden."))));
  return card;
}

function artifactPendingCard(label) {
  const card = node("div", "out-card art-card pending");
  const tile = node("span", "out-tile");
  tile.append(node("span", "run-spin"));
  const meta = node("span", "out-meta");
  meta.append(node("b", "", label), node("small", "", tr("Wird geschrieben …")));
  card.append(tile, meta);
  return card;
}

// Karten unter der Antwort: je Artefakt eine (zuletzt gemeldete Version), solange es entsteht eine Wartekarte
function artifactCardsEl(actions) {
  const box = node("div", "out-cards art-cards");
  box.update = (items) => {
    const done = new Map();
    for (const a of items) if (a.kind === "artifact" && a.artifact && a.status === "ok") done.set(a.artifact.id, a.artifact);
    const pending = items.filter((a) => a.kind === "artifact" && a.status === "running");
    box.hidden = done.size === 0 && pending.length === 0;
    box.replaceChildren(...[...done.values()].map(artifactCard), ...pending.map((a) => artifactPendingCard(a.label)));
  };
  box.update(actions);
  return box;
}

function resetFileUi() {
  Object.assign(fileUi, { id: null, data: null, file: null, editing: false, versions: null, view: null, viewError: "" });
}

function closeArtifact() {
  const panel = $("artifact-panel");
  artifactUi.id = null;
  artifactUi.data = null;
  resetFileUi();
  document.querySelectorAll(".file-card.open").forEach((c) => c.classList.remove("open"));
  panel.hidden = true;
  panel.replaceChildren();
  $("app").classList.remove("with-artifact");
  document.querySelectorAll(".art-card.open").forEach((c) => c.classList.remove("open"));
}

async function openArtifact(id, version = null, tab = null) {
  const data = await api(`api/artifacts/${encodeURIComponent(id)}${version ? `?version=${version}` : ""}`);
  resetFileUi();
  document.querySelectorAll(".file-card.open").forEach((c) => c.classList.remove("open"));
  artifactUi.id = id;
  artifactUi.data = data;
  artifactUi.editing = false;
  artifactUi.tab = tab || (data.kind === "code" ? "code" : "preview");
  $("app").classList.add("with-artifact");
  $("artifact-panel").hidden = false;
  document.querySelectorAll(".art-card").forEach((c) => c.classList.toggle("open", c.dataset.artifact === id));
  drawArtifact();
}

// Mermaid-Diagramm: eine abgeschottete Seite (kein Netzwerk, kein Zugriff auf diese Oberfläche) zeichnet es; der Text geht per postMessage hinein.
function mermaidFrame(data) {
  const box = node("div", "art-mermaid-box");
  const frame = document.createElement("iframe");
  frame.setAttribute("sandbox", "allow-scripts");
  frame.setAttribute("referrerpolicy", "no-referrer");
  frame.title = data.title;
  frame.src = "mermaid-frame";
  const problem = node("p", "art-mermaid-error");
  problem.hidden = true;
  const listener = (event) => {
    if (!frame.isConnected) { window.removeEventListener("message", listener); return; }
    if (event.source !== frame.contentWindow || !event.data) return;
    if (event.data.type === "ready") {
      frame.contentWindow.postMessage({ type: "render", source: data.content }, "*");
    } else if (event.data.type === "done") {
      problem.hidden = true;
      frame.hidden = false;
    } else if (event.data.type === "error") {
      frame.hidden = true;
      problem.hidden = false;
      problem.textContent = tr("Das Diagramm enthält einen Fehler: {0}", String(event.data.message || "").split("\n")[0].slice(0, 200));
    }
  };
  window.addEventListener("message", listener);
  box.append(frame, problem);
  // Für den Export zeichnet der Rahmen das Diagramm noch einmal ohne HTML-Beschriftungen (reines SVG, das jedes Programm und jeder Browser darstellt).
  box.exportSvg = () => new Promise((resolve, reject) => {
    const id = `${Date.now()}-${Math.random()}`;
    const finish = (fn, value) => { clearTimeout(timer); window.removeEventListener("message", answer); fn(value); };
    const answer = (event) => {
      if (event.source !== frame.contentWindow || !event.data || event.data.type !== "svg" || event.data.id !== id) return;
      if (event.data.error || typeof event.data.svg !== "string") finish(reject, new Error(String(event.data.error || "")));
      else finish(resolve, { text: event.data.svg, width: Number(event.data.width) || 800, height: Number(event.data.height) || 600 });
    };
    const timer = setTimeout(() => finish(reject, new Error("timeout")), 15000);
    window.addEventListener("message", answer);
    frame.contentWindow.postMessage({ type: "export", id }, "*");
  });
  return box;
}

// Mermaid als Bild speichern: SVG (Vektor) oder PNG (Pixel), immer auf weißem Grund wie in der Vorschau. Das fertige SVG kommt aus dem abgeschotteten Rahmen.
async function mermaidPng(svg) {
  const url = URL.createObjectURL(new Blob([svg.text], { type: "image/svg+xml;charset=utf-8" }));
  try {
    const img = new Image();
    await new Promise((resolve, reject) => { img.onload = resolve; img.onerror = () => reject(new Error("img")); img.src = url; });
    const scale = Math.max(1, Math.min(3, 4000 / Math.max(svg.width, svg.height)));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(svg.width * scale);
    canvas.height = Math.round(svg.height * scale);
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
    if (!blob) throw new Error("png");
    return blob;
  } finally { URL.revokeObjectURL(url); }
}

async function exportMermaid(data, anchor) {
  const box = document.querySelector("#artifact-panel .art-mermaid-box");
  if (!box || !box.exportSvg) { toast(tr("Wechsle zur Vorschau, um das Diagramm als Bild zu speichern.")); return; }
  const choice = await openPopover(anchor, [
    { value: "png", icon: "picture", label: tr("Als PNG speichern"), detail: tr("Pixelbild") },
    { value: "svg", icon: "code", label: tr("Als SVG speichern"), detail: tr("Vektor") },
  ], { compact: true });
  if (!choice) return;
  const base = (data.title || "diagram").replace(/[^\p{L}\p{N}._-]+/gu, "-").replace(/^-+|-+$/g, "").slice(0, 60) || "diagram";
  try {
    const svg = await box.exportSvg();
    if (choice === "svg") await saveFile(`${base}.svg`, svg.text, "image/svg+xml");
    else await saveFile(`${base}.png`, await mermaidPng(svg), "image/png");
  } catch (err) {
    toast(tr("Das Bild konnte nicht erstellt werden. Das Diagramm bleibt als Text (.mmd) erhalten."));
  }
}

function artifactPreview(data) {
  const wrap = node("div", "art-preview");
  if (data.kind === "html") {
    wrap.append(previewFrame(data.content, data.title), node("p", "art-note", tr("Vorschau ohne Netzwerkzugriff")));
  } else if (data.kind === "mermaid") {
    wrap.classList.add("art-mermaid");
    wrap.append(mermaidFrame(data), node("p", "art-note", tr("Gezeichnet im Browser, ohne Netzwerkzugriff")));
  } else if (data.kind === "svg") {
    const img = document.createElement("img");
    img.alt = data.title;
    img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(data.content)}`;
    wrap.classList.add("art-svg");
    wrap.append(img);
  } else {
    const doc = node("div", "art-doc md");
    doc.append(window.renderMarkdown(data.content));
    wrap.append(doc);
  }
  return wrap;
}

function drawArtifact() {
  const data = artifactUi.data;
  const panel = $("artifact-panel");
  if (!data) return;
  const head = node("div", "art-head");
  const titleBox = node("div", "art-titles");
  titleBox.append(node("h2", "art-title", data.title), node("small", "art-sub", artifactKindText(data)));
  const close = node("button", "icon-btn art-close");
  close.type = "button";
  close.title = tr("Schließen");
  close.setAttribute("aria-label", tr("Schließen"));
  close.append(icon("close"));
  close.addEventListener("click", closeArtifact);
  head.append(titleBox);
  if (data.versions.length > 1) {
    const select = node("select", "field art-versions");
    select.setAttribute("aria-label", tr("Version"));
    for (const v of [...data.versions].reverse()) {
      const option = node("option", "", `${tr("Version {0}", v.n)}${v.n === data.latest ? ` (${tr("aktuell")})` : ""}`);
      option.value = String(v.n);
      option.selected = v.n === data.version;
      select.append(option);
    }
    select.addEventListener("change", () => openArtifact(data.id, Number(select.value), artifactUi.tab).catch(() => {}));
    head.append(select);
  }
  head.append(close);

  const bar = node("div", "art-bar");
  const tabs = node("div", "art-tabs");
  tabs.setAttribute("role", "tablist");
  const tabList = data.kind === "code" ? [["code", tr("Code")]] : [["preview", tr("Vorschau")], ["code", tr("Code")]];
  for (const [key, label] of tabList) {
    const tab = node("button", "skills-tab", label);
    tab.type = "button";
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", String(artifactUi.tab === key));
    tab.addEventListener("click", () => { artifactUi.tab = key; drawArtifact(); });
    tabs.append(tab);
  }
  const actions = node("div", "art-actions");
  const copy = actionButton(tr("Code kopieren"), "copy", "msg-act", async () => {
    try {
      await navigator.clipboard.writeText(data.content);
      copy.replaceChildren(icon("check"));
      setTimeout(() => copy.replaceChildren(icon("copy")), 1600);
    } catch { toast(tr("Kopieren nicht möglich.")); }
  });
  const download = actionButton(tr("Herunterladen"), "download", "msg-act", () => {
    const link = document.createElement("a");
    link.href = `api/artifacts/${encodeURIComponent(data.id)}/download?version=${data.version}`;
    link.rel = "noopener";
    document.body.append(link);
    link.click();
    link.remove();
  });
  const asImage = data.kind === "mermaid" && artifactUi.tab === "preview" && !artifactUi.editing
    ? actionButton(tr("Als Bild speichern"), "picture", "msg-act", (button) => exportMermaid(data, button)) : null;
  const del = actionButton(tr("Artefakt löschen"), "trash", "msg-act", async () => {
    if (!del.classList.contains("confirm")) {
      del.classList.add("confirm");
      del.title = tr("Wirklich löschen?");
      setTimeout(() => { del.classList.remove("confirm"); del.title = tr("Artefakt löschen"); }, 4000);
      return;
    }
    try {
      await api(`api/artifacts/${encodeURIComponent(data.id)}`, { method: "DELETE" });
      closeArtifact();
      toast(tr("Artefakt gelöscht."));
      if (state.activeId) { try { renderMessages(await api(`api/chats/${encodeURIComponent(state.activeId)}/messages`)); } catch { /* bleibt */ } }
    } catch { toast(tr("Löschen hat nicht geklappt.")); }
  });
  const canEdit = artifactUi.tab === "code" && data.version === data.latest && !artifactUi.editing;
  const edit = canEdit ? actionButton(tr("Selbst bearbeiten"), "edit", "msg-act", () => { artifactUi.editing = true; drawArtifact(); }) : null;
  const toProject = data.project_id
    ? actionButton(tr("Im Projekt ablegen"), "folder", "msg-act", async () => {
      try {
        const r = await api(`api/artifacts/${encodeURIComponent(data.id)}/to-project`, { method: "POST" });
        toast(r.replaced ? tr("„{0}“ im Projekt aktualisiert.", r.name) : tr("„{0}“ im Projekt abgelegt.", r.name));
      } catch (err) { toast(errorText(err, tr("Ablegen hat nicht geklappt."))); }
    })
    : null;
  const shareBtn = canShare() ? actionButton(tr("Artefakt teilen"), "share", "msg-act", () => shareArtifact(data)) : null;
  actions.append(...[edit, copy, asImage, download, toProject, shareBtn, del].filter(Boolean));
  bar.append(tabs, actions);

  const body = node("div", "art-body");
  let foot;
  if (artifactUi.editing) {
    const area = node("textarea", "art-edit");
    area.value = data.content;
    area.spellcheck = false;
    area.setAttribute("aria-label", tr("Inhalt bearbeiten"));
    body.append(area);
    foot = node("div", "art-foot art-foot-row");
    const save = node("button", "pill primary small", tr("Speichern"));
    save.type = "button";
    save.addEventListener("click", async () => {
      if (area.value === data.content) { artifactUi.editing = false; drawArtifact(); return; }
      save.disabled = true;
      try {
        artifactUi.data = await api(`api/artifacts/${encodeURIComponent(data.id)}`, { method: "PUT", body: JSON.stringify({ content: area.value }) });
        artifactUi.editing = false;
        toast(tr("Gespeichert als neue Version."));
        drawArtifact();
        refreshArtifactCards(data.id);
      } catch (err) { save.disabled = false; toast(errorText(err, tr("Speichern hat nicht geklappt."))); }
    });
    const cancel = node("button", "pill ghost small", tr("Abbrechen"));
    cancel.type = "button";
    cancel.addEventListener("click", () => { artifactUi.editing = false; drawArtifact(); });
    foot.append(node("span", "art-foot-text", tr("Beim Speichern entsteht eine neue Version.")), cancel, save);
  } else {
    if (artifactUi.tab === "preview" && data.kind !== "code") body.append(artifactPreview(data));
    else {
      const pre = node("pre", "art-code");
      pre.tabIndex = 0;
      pre.append(node("code", "", data.content));
      body.append(pre);
    }
    if (data.version < data.latest) {
      foot = node("div", "art-foot art-foot-row");
      const restore = node("button", "pill ghost small", tr("Diese Version wiederherstellen"));
      restore.type = "button";
      restore.addEventListener("click", async () => {
        restore.disabled = true;
        try {
          artifactUi.data = await api(`api/artifacts/${encodeURIComponent(data.id)}`, { method: "PUT", body: JSON.stringify({ restore: data.version }) });
          toast(tr("Version {0} ist wieder die aktuelle.", data.version));
          drawArtifact();
          refreshArtifactCards(data.id);
        } catch (err) { restore.disabled = false; toast(errorText(err, tr("Wiederherstellen hat nicht geklappt."))); }
      });
      foot.append(node("span", "art-foot-text", tr("Das ist eine frühere Version.")), restore);
    } else foot = node("p", "art-foot", tr("Aktuelle Version"));
  }
  panel.replaceChildren(head, bar, body, foot);
}

// ----------------------------------------------------------------------------------------------------------------
// Dateien im Fenster: Textdateien (Skripte, Markdown, CSV, HTML …) mit Vorschau, Code, Bearbeiten, Kopieren und Herunterladen.
// Word, Excel, PowerPoint und PDF zeigen ihren Text (nur lesen). Jede eigene Änderung legt auf dem Server eine neue Fassung unter demselben Namen an.
const FILE_PREVIEW = { md: "markdown", html: "html", htm: "html", svg: "svg", csv: "table", tsv: "table" };

function csvRows(text, delimiter) {
  const rows = [];
  let row = [], cell = "", quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') { cell += '"'; i++; }
      else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"' && !cell) quoted = true;
    else if (c === delimiter) { row.push(cell); cell = ""; }
    else if (c === "\n") { row.push(cell); rows.push(row); row = []; cell = ""; }
    else cell += c;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows;
}

function tablePreview(text, delimiter) {
  const wrap = node("div", "art-preview art-table-wrap");
  const all = csvRows(text, delimiter);
  const rows = all.slice(0, 500);
  const table = node("table", "art-table");
  const width = Math.max(1, ...rows.map((r) => r.length));
  rows.forEach((r, index) => {
    const tr_ = node("tr");
    for (let i = 0; i < width; i++) tr_.append(node(index === 0 ? "th" : "td", "", r[i] ?? ""));
    table.append(tr_);
  });
  wrap.append(table);
  if (all.length > rows.length) wrap.append(node("p", "art-note", tr("Gezeigt werden die ersten {0} Zeilen.", rows.length)));
  return wrap;
}

function filePreview(data) {
  const ext = (data.name.split(".").pop() || "").toLowerCase();
  if (data.kind === "extract") {
    const wrap = node("div", "art-preview");
    if (!data.content) wrap.append(node("p", "mem-empty", tr("In dieser Datei wurde kein Text gefunden.")));
    else {
      const pre = node("pre", "art-code art-extract");
      pre.tabIndex = 0;
      pre.append(node("code", "", data.content));
      wrap.append(pre);
    }
    if (fileUi.viewError) wrap.append(node("p", "art-note", fileUi.viewError));
    wrap.append(node("p", "art-note", tr("Textvorschau: Formatierung und Layout siehst du in der heruntergeladenen Datei.")));
    return wrap;
  }
  const mode = FILE_PREVIEW[ext];
  if (mode === "table") return tablePreview(data.content, ext === "tsv" ? "\t" : ",");
  return artifactPreview({ kind: mode, content: data.content, title: data.name });
}

async function openFile(file, card = null) {
  let data = await api(`api/files/${encodeURIComponent(file.id)}/text`).catch(async (err) => {
    if (err && err.status === 404) { card?.classList.add("gone"); toast(tr("Diese Datei ist abgelaufen.")); return null; }
    if (err && err.status === 415) { toast(errorText(err, tr("Für diese Dateiart gibt es keine Vorschau."))); if (card) await downloadOutFile(file, card); return null; }
    throw err;
  });
  if (!data) return;
  if (data.latest_id !== data.id) data = await api(`api/files/${encodeURIComponent(data.latest_id)}/text`); // immer die neueste Fassung zeigen
  closeArtifactOnly();
  fileUi.file = file;
  fileUi.id = data.id;
  fileUi.data = data;
  fileUi.editing = false;
  fileUi.versions = null;
  fileUi.view = null;
  fileUi.viewError = "";
  fileUi.tab = defaultFileTab(data);
  $("app").classList.add("with-artifact");
  $("artifact-panel").hidden = false;
  document.querySelectorAll(".file-card").forEach((c) => c.classList.toggle("open", c.dataset.file === file.id));
  drawFile();
  loadFileVersions();
}

// Welcher Reiter zuerst: bei Office und PDF die echte Vorschau (wenn es sie gibt), sonst der Text; bei Textdateien Vorschau oder Code.
function defaultFileTab(data) {
  if (data.kind === "extract") return data.view ? "preview" : "text";
  return FILE_PREVIEW[(data.name.split(".").pop() || "").toLowerCase()] ? "preview" : "code";
}

async function loadFileVersions() {
  const id = fileUi.id;
  if (!id) return;
  try {
    const answer = await api(`api/files/${encodeURIComponent(id)}/versions`);
    if (fileUi.id !== id) return;
    fileUi.versions = answer.versions;
  } catch { fileUi.versions = null; }
  if (fileUi.id === id && !fileUi.editing) drawFile();
}

// Die Karten im Chat halten nur eine Kennung; nach einer neuen Fassung zeigen sie auf diese.
function retargetFileCards(newId) {
  const known = new Set([...(fileUi.versions || []).map((v) => v.id), fileUi.id, fileUi.file && fileUi.file.id].filter(Boolean));
  document.querySelectorAll(".file-card").forEach((c) => { if (known.has(c.dataset.file)) c.dataset.file = newId; });
  if (fileUi.file) fileUi.file.id = newId;
}

async function showFileVersion(id) {
  try {
    const data = await api(`api/files/${encodeURIComponent(id)}/text`);
    fileUi.id = data.id;
    fileUi.data = data;
    fileUi.editing = false;
    fileUi.view = null;
    fileUi.viewError = "";
    const valid = data.kind === "extract" ? (data.view ? ["preview", "text"] : ["text"]) : FILE_PREVIEW[(data.name.split(".").pop() || "").toLowerCase()] ? ["preview", "code"] : ["code"];
    if (!valid.includes(fileUi.tab)) fileUi.tab = defaultFileTab(data);
    drawFile();
  } catch (err) { toast(errorText(err, tr("Diese Fassung konnte nicht geöffnet werden."))); }
}

async function restoreFileVersion(data, button) {
  button.disabled = true;
  try {
    const saved = await api(`api/files/${encodeURIComponent(data.id)}/restore`, { method: "POST" });
    retargetFileCards(saved.id);
    fileUi.id = saved.id;
    fileUi.data = await api(`api/files/${encodeURIComponent(saved.id)}/text`);
    fileUi.view = null;
    fileUi.viewError = "";
    fileUi.editing = false;
    await loadFileVersions();
    toast(tr("Die Fassung ist wiederhergestellt und jetzt die neueste."));
    drawFile();
  } catch (err) { button.disabled = false; toast(errorText(err, tr("Wiederherstellen hat nicht geklappt."))); }
}

// Echte Vorschau: Seiten als Bild (PDF, Word, PowerPoint) oder Tabellenblätter (Excel). Gibt es sie nicht, bleibt der Text.
function viewPreview(data) {
  const wrap = node("div", "art-preview art-view");
  const show = (view) => {
    wrap.replaceChildren(view.mode === "sheets" ? sheetsView(view) : pagesView(view, data));
  };
  const cached = fileUi.view && fileUi.view.id === data.id ? fileUi.view.payload : null;
  if (cached) { show(cached); return wrap; }
  wrap.append(node("p", "art-note art-wait", tr("Wird aufbereitet …")));
  api(`api/files/${encodeURIComponent(data.id)}/view`).then((view) => {
    if (fileUi.id !== data.id) return;
    fileUi.view = { id: data.id, payload: view };
    if (wrap.isConnected) show(view);
  }).catch((err) => {
    if (fileUi.id !== data.id) return;
    fileUi.viewError = errorText(err, tr("Die Vorschau ist nicht möglich."));
    fileUi.tab = "text";
    drawFile();
  });
  return wrap;
}

function pagesView(view, data) {
  const column = node("div", "art-pages");
  const width = (window.devicePixelRatio || 1) > 1.5 ? 1400 : 1000;
  view.pages.forEach(([w, h], index) => {
    const page = node("figure", "art-page");
    page.style.aspectRatio = `${w} / ${h}`;
    const img = document.createElement("img");
    img.loading = "lazy";
    img.decoding = "async";
    img.alt = tr("Seite {0}", index + 1);
    img.src = `api/files/${encodeURIComponent(data.id)}/page/${index + 1}?w=${width}`;
    img.addEventListener("error", () => { page.classList.add("failed"); page.replaceChildren(node("span", "art-page-fail", tr("Diese Seite konnte nicht geladen werden."))); });
    page.append(img, node("figcaption", "art-page-no", `${index + 1} / ${view.total}`));
    column.append(page);
  });
  if (view.total > view.pages.length) column.append(node("p", "art-note", tr("Gezeigt werden die ersten {0} Seiten.", view.pages.length)));
  return column;
}

function columnName(index) {
  let name = "";
  for (let n = index + 1; n > 0; n = Math.floor((n - 1) / 26)) name = String.fromCharCode(65 + ((n - 1) % 26)) + name;
  return name;
}

function sheetsView(view) {
  const wrap = node("div", "art-sheets");
  const holder = node("div", "art-sheet-scroll");
  const notes = node("div", "art-sheet-notes");
  let current = 0;
  const draw = () => {
    const sheet = view.sheets[current];
    const covered = new Set();
    const origin = new Map();
    for (const [r1, c1, r2, c2] of sheet.merges) {
      origin.set(`${r1},${c1}`, [r2 - r1 + 1, c2 - c1 + 1]);
      for (let r = r1; r <= r2; r++) for (let c = c1; c <= c2; c++) if (r !== r1 || c !== c1) covered.add(`${r},${c}`);
    }
    const table = node("table", "art-grid");
    const cols = document.createElement("colgroup");
    const corner = document.createElement("col");
    corner.style.width = "42px";
    cols.append(corner);
    for (const w of sheet.widths) { const col = document.createElement("col"); col.style.width = `${w}px`; cols.append(col); }
    const head = node("tr");
    head.append(node("th", "art-grid-corner"));
    sheet.widths.forEach((_, i) => head.append(node("th", "art-grid-col", columnName(i))));
    const thead = document.createElement("thead");
    thead.append(head);
    const tbody = document.createElement("tbody");
    let formulas = false;
    sheet.rows.forEach((line, r) => {
      const row = node("tr");
      row.append(node("th", "art-grid-row", String(r + 1)));
      line.forEach((cell, c) => {
        if (covered.has(`${r + 1},${c + 1}`)) return;
        const [text, style] = Array.isArray(cell) ? cell : [cell, -1];
        const td = node("td", "", text);
        const span = origin.get(`${r + 1},${c + 1}`);
        if (span) { td.rowSpan = span[0]; td.colSpan = span[1]; }
        const look = style >= 0 ? view.styles[style] : null;
        if (look) {
          if (look.b) td.style.fontWeight = "600";
          if (look.i) td.style.fontStyle = "italic";
          if (look.c) td.style.color = look.c;
          if (look.f) td.style.backgroundColor = look.f;
          if (look.a) td.style.textAlign = look.a;
          if (look.w) td.style.whiteSpace = "pre-wrap";
        }
        if (!look && text.startsWith("=")) { td.classList.add("fx"); formulas = true; }
        row.append(td);
      });
      tbody.append(row);
    });
    table.style.width = `${42 + sheet.widths.reduce((sum, w) => sum + w, 0)}px`;
    table.append(cols, thead, tbody);
    holder.replaceChildren(table);
    const lines = [];
    if (sheet.truncated) lines.push(tr("Gezeigt werden die ersten {0} Zeilen und {1} Spalten.", Math.min(sheet.rows_total, view.limit.rows), Math.min(sheet.cols_total, view.limit.cols)));
    if (formulas) lines.push(tr("Formeln ohne gespeicherten Wert werden als Formel angezeigt."));
    if (sheet.extras.charts || sheet.extras.images) lines.push(tr("Diagramme und Bilder dieses Blatts siehst du in der heruntergeladenen Datei."));
    notes.replaceChildren(...lines.map((line) => node("p", "art-note", line)));
  };
  const tabs = node("div", "art-sheet-tabs");
  tabs.setAttribute("role", "tablist");
  if (view.sheets.length > 1) {
    view.sheets.forEach((sheet, index) => {
      const tab = node("button", "art-sheet-tab", sheet.name);
      tab.type = "button";
      tab.setAttribute("role", "tab");
      tab.setAttribute("aria-selected", String(index === current));
      tab.addEventListener("click", () => {
        current = index;
        tabs.querySelectorAll(".art-sheet-tab").forEach((t, i) => t.setAttribute("aria-selected", String(i === current)));
        draw();
      });
      tabs.append(tab);
    });
  }
  draw();
  wrap.append(holder, notes);
  if (view.sheets.length > 1) wrap.append(tabs);
  return wrap;
}

// Ein geöffnetes Artefakt weicht der Datei, ohne das Fenster zu schließen.
function closeArtifactOnly() {
  artifactUi.id = null;
  artifactUi.data = null;
  artifactUi.editing = false;
  document.querySelectorAll(".art-card.open").forEach((c) => c.classList.remove("open"));
}

function drawFile() {
  const data = fileUi.data;
  const panel = $("artifact-panel");
  if (!data) return;
  const [kindLabel] = fileTypeOf(data.name);
  const head = node("div", "art-head");
  const titleBox = node("div", "art-titles");
  titleBox.append(node("h2", "art-title", data.name), node("small", "art-sub", `${kindLabel} · ${formatSize(data.size)}`));
  const close = node("button", "icon-btn art-close");
  close.type = "button";
  close.title = tr("Schließen");
  close.setAttribute("aria-label", tr("Schließen"));
  close.append(icon("close"));
  close.addEventListener("click", closeArtifact);
  head.append(titleBox);
  if (fileUi.versions && fileUi.versions.length > 1) {
    const select = node("select", "field art-versions");
    select.setAttribute("aria-label", tr("Fassung"));
    for (const v of [...fileUi.versions].reverse()) {
      const when = new Date(v.created_at).toLocaleString(kiLocale, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
      const option = node("option", "", `${tr("Fassung {0}", v.n)} · ${when}${v.latest ? ` (${tr("neueste")})` : ""}`);
      option.value = v.id;
      option.selected = v.id === data.id;
      select.append(option);
    }
    select.addEventListener("change", () => showFileVersion(select.value));
    head.append(select);
  }
  head.append(close);

  const bar = node("div", "art-bar");
  const tabs = node("div", "art-tabs");
  tabs.setAttribute("role", "tablist");
  const ext = (data.name.split(".").pop() || "").toLowerCase();
  const tabList = data.kind === "extract"
    ? (data.view && !fileUi.viewError ? [["preview", tr("Vorschau")], ["text", tr("Text")]] : [["text", tr("Vorschau")]])
    : FILE_PREVIEW[ext] ? [["preview", tr("Vorschau")], ["code", tr("Code")]] : [["code", tr("Code")]];
  for (const [key, label] of tabList) {
    const tab = node("button", "skills-tab", label);
    tab.type = "button";
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", String(fileUi.tab === key));
    tab.addEventListener("click", () => { fileUi.tab = key; fileUi.editing = false; drawFile(); });
    tabs.append(tab);
  }
  const actions = node("div", "art-actions");
  const canEdit = data.editable && fileUi.tab === "code" && !fileUi.editing;
  const edit = canEdit ? actionButton(tr("Selbst bearbeiten"), "edit", "msg-act", () => { fileUi.editing = true; drawFile(); }) : null;
  const copy = actionButton(data.kind === "extract" ? tr("Text kopieren") : tr("Code kopieren"), "copy", "msg-act", async () => {
    try {
      await navigator.clipboard.writeText(data.content);
      copy.replaceChildren(icon("check"));
      setTimeout(() => copy.replaceChildren(icon("copy")), 1600);
    } catch { toast(tr("Kopieren nicht möglich.")); }
  });
  const download = actionButton(tr("Herunterladen"), "download", "msg-act", (button) => downloadOutFile({ id: data.id, name: data.name }, button));
  const chat = state.chats.find((c) => c.id === state.activeId);
  const toProject = chat && chat.project_id
    ? actionButton(tr("Im Projekt ablegen"), "folder", "msg-act", (button) => saveFileToProject({ id: data.id, name: data.name }, button))
    : null;
  actions.append(...[edit, copy, download, toProject].filter(Boolean));
  bar.append(tabs, actions);

  const body = node("div", "art-body");
  let foot;
  if (fileUi.editing) {
    const area = node("textarea", "art-edit");
    area.value = data.content;
    area.spellcheck = false;
    area.setAttribute("aria-label", tr("Inhalt bearbeiten"));
    body.append(area);
    foot = node("div", "art-foot art-foot-row");
    const save = node("button", "pill primary small", tr("Speichern"));
    save.type = "button";
    save.addEventListener("click", async () => {
      if (area.value === data.content) { fileUi.editing = false; drawFile(); return; }
      if (!area.value.trim()) { toast(tr("Der Text darf nicht leer sein.")); return; }
      save.disabled = true;
      try {
        const saved = await api(`api/files/${encodeURIComponent(data.id)}/text`, { method: "PUT", body: JSON.stringify({ content: area.value }) });
        // Die Karte im Chat zeigt ab jetzt die neue Fassung (sie hält nur die Kennung der Datei).
        retargetFileCards(saved.id);
        if (fileUi.file) fileUi.file.size = saved.size;
        fileUi.id = saved.id;
        fileUi.data = await api(`api/files/${encodeURIComponent(saved.id)}/text`);
        fileUi.editing = false;
        toast(tr("Gespeichert als neue Fassung."));
        drawFile();
        loadFileVersions();
      } catch (err) { save.disabled = false; toast(errorText(err, tr("Speichern hat nicht geklappt."))); }
    });
    const cancel = node("button", "pill ghost small", tr("Abbrechen"));
    cancel.type = "button";
    cancel.addEventListener("click", () => { fileUi.editing = false; drawFile(); });
    foot.append(node("span", "art-foot-text", tr("Beim Speichern entsteht eine neue Fassung dieser Datei.")), cancel, save);
  } else {
    if (fileUi.tab === "preview") body.append(data.kind === "extract" ? viewPreview(data) : filePreview(data));
    else if (fileUi.tab === "text") body.append(filePreview(data));
    else {
      const pre = node("pre", "art-code");
      pre.tabIndex = 0;
      pre.append(node("code", "", data.content));
      body.append(pre);
    }
    const older = fileUi.versions && fileUi.versions.length > 1 && data.latest_id !== data.id;
    if (older) {
      foot = node("div", "art-foot art-foot-row");
      const restore = node("button", "pill primary small", tr("Diese Fassung wiederherstellen"));
      restore.type = "button";
      restore.addEventListener("click", () => restoreFileVersion(data, restore));
      foot.append(node("span", "art-foot-text", tr("Das ist eine ältere Fassung. Wiederherstellen legt sie als neueste Fassung ab.")), restore);
    } else {
      foot = node("p", "art-foot", data.truncated ? tr("Nur der Anfang der Datei wird gezeigt. Zum Bearbeiten bitte herunterladen.")
        : data.kind === "extract" ? tr("Word, Excel, PowerPoint und PDF lassen sich hier nur ansehen. Änderungen übernimmt die KI auf Wunsch.")
        : data.editable ? tr("Neueste Fassung") : tr("Diese Datei lässt sich hier nicht bearbeiten."));
    }
  }
  panel.replaceChildren(head, bar, body, foot);
}

async function shareArtifact(data) {
  await openSheet({
    title: tr("Artefakt teilen"), sub: tr("Geteilt wird der Code in der jetzigen Version, nur zum Lesen"), plain: true,
    panel: (body) => { body.classList.add("share-panel"); drawSharePanel(body, data, { open: false }, "artifact").catch(() => { body.textContent = tr("Das hat nicht geklappt."); }); },
  });
  $("sheet-panel").classList.remove("share-panel");
}

// Bibliothek: alle Artefakte der Person an einem Ort, mit Suche (Titel, Chat, Inhalt), Art und Projekt. Ein Klick öffnet den Chat samt Fenster.
const artifactLibrary = { query: "", kind: "", project: "" };

async function openArtifactLibrary() {
  let picked = null;
  await openSheet({
    title: tr("Artefakte"), sub: tr("Alles, was die KI für dich gebaut hat"), plain: true, wide: true,
    panel: (body) => {
      body.classList.add("shared-panel", "art-lib");
      const view = artifactLibrary;
      const search = node("input", "field art-lib-search");
      search.type = "search";
      search.placeholder = tr("Artefakte suchen");
      search.setAttribute("aria-label", tr("Artefakte suchen"));
      search.value = view.query;
      const project = node("select", "field art-lib-project");
      project.setAttribute("aria-label", tr("Projekt"));
      const tools = node("div", "art-lib-tools");
      tools.append(search, project);
      const tabs = node("div", "skills-tabs art-lib-kinds");
      tabs.setAttribute("role", "tablist");
      const tabButtons = new Map();
      const kinds = [["", tr("Alle")], ["html", tr("Seiten")], ["svg", tr("Grafiken")], ["markdown", tr("Dokumente")], ["mermaid", tr("Diagramme")], ["code", tr("Code")]];
      for (const [id, label] of kinds) {
        const button = node("button", "skills-tab", label);
        button.type = "button";
        button.setAttribute("role", "tab");
        button.addEventListener("click", () => { view.kind = id; draw(); });
        tabButtons.set(id, button);
        tabs.append(button);
      }
      const list = node("div", "shared-list art-lib-list");
      body.append(tools, tabs, list);

      const fillProjects = () => {
        const options = [["", tr("Alle Projekte")], ["none", tr("Ohne Projekt")], ...state.projects.map((p) => [p.id, p.name])];
        project.replaceChildren(...options.map(([value, label]) => { const o = node("option", "", label); o.value = value; return o; }));
        if (!options.some(([value]) => value === view.project)) view.project = "";
        project.value = view.project;
      };

      let seq = 0;
      const draw = async () => {
        for (const [id, button] of tabButtons) button.setAttribute("aria-selected", String(id === view.kind));
        const mine = ++seq;
        const params = new URLSearchParams();
        if (view.query.trim()) params.set("q", view.query.trim());
        if (view.kind) params.set("kind", view.kind);
        if (view.project) params.set("project", view.project);
        let items;
        try { items = await api(`api/artifacts${params.size ? `?${params}` : ""}`); } catch (err) { list.textContent = errorText(err, tr("Das hat nicht geklappt.")); return; }
        if (mine !== seq) return; // eine neuere Anfrage läuft schon
        if (!items.length) {
          const filtered = view.query.trim() || view.kind || view.project;
          const empty = node("div", "shared-empty");
          empty.append(icon("code"), node("p", "", filtered ? tr("Keine passenden Artefakte.") : tr("Noch keine Artefakte. Bitte mich um eine Seite, Grafik, ein Dokument oder ein Skript.")));
          if (filtered) {
            const reset = node("button", "pill ghost small", tr("Filter zurücksetzen"));
            reset.type = "button";
            reset.addEventListener("click", () => { Object.assign(view, { query: "", kind: "", project: "" }); search.value = ""; fillProjects(); draw(); });
            empty.append(reset);
          }
          list.replaceChildren(empty);
          return;
        }
        list.replaceChildren(...items.map((a) => {
          const [label, ic] = artifactKinds()[a.kind] || [tr("Artefakt"), "code"];
          const item = node("div", "shared-item");
          const open = node("button", "shared-open");
          open.type = "button";
          const where = [state.projects.find((p) => p.id === a.project_id)?.name, a.chat_title].filter(Boolean).join(" · ");
          const bits = [a.kind === "code" && a.language ? `${label} · ${a.language}` : label, tr("Version {0}", a.version), where, searchDate(a.updated_at)];
          if (a.in_content) bits.push(tr("Treffer im Inhalt"));
          const text = node("span", "share-text");
          text.append(node("b", "", a.title), node("span", "share-hint", bits.filter(Boolean).join(" · ")));
          open.append(icon(ic), text);
          if (a.shared?.length) { const mark = icon("share"); mark.classList.add("art-lib-shared"); open.append(mark); open.title = tr("Geteilt"); }
          open.addEventListener("click", () => { picked = async () => { await selectChat(a.chat_id); await openArtifact(a.id).catch(() => {}); }; closeSheet(true); });
          item.append(open);
          return item;
        }));
      };
      let timer = 0;
      search.addEventListener("input", () => { view.query = search.value; clearTimeout(timer); timer = setTimeout(draw, 250); });
      project.addEventListener("change", () => { view.project = project.value; draw(); });
      fillProjects();
      draw();
    },
  });
  $("sheet-panel").classList.remove("shared-panel", "art-lib");
  if (picked) await picked();
}

// Die Karte im Chat zeigt die Versionsnummer; nach einer eigenen Änderung wird sie nachgezogen.
function refreshArtifactCards(id) {
  const data = artifactUi.data;
  if (!data || data.id !== id) return;
  document.querySelectorAll(`.art-card[data-artifact="${id}"] small`).forEach((el) => { el.textContent = `${artifactKindText(data)} · ${tr("Version {0}", data.latest)}`; });
}

// Notizen im Projektkontext: Hat die KI eine festgehalten (oder ergänzt), steht unter der Antwort eine Karte, die sie öffnet (wie ein Dokument in Claude).
// Die Ansicht zeigt den Text und lässt ihn bearbeiten; geschrieben wird nur in Dateien ohne gespeichertes Original.
const contextVerbs = () => ({ created: tr("angelegt"), appended: tr("ergänzt"), replaced: tr("aktualisiert") });

function contextTitle(name) {
  const stem = name.split("/").pop().replace(/\.[^.]+$/, "").replace(/[-_]+/g, " ").trim() || name;
  return stem.charAt(0).toUpperCase() + stem.slice(1);
}

function contextCard(c) {
  const card = node("button", "out-card ctx-card");
  card.type = "button";
  card.dataset.knowledge = String(c.id);
  card.setAttribute("aria-label", tr("{0} öffnen", contextTitle(c.name)));
  const tile = node("span", "out-tile");
  tile.append(icon("note"));
  const meta = node("span", "out-meta");
  meta.append(node("b", "", contextTitle(c.name)), node("small", "", `${tr("Notiz im Projektkontext")} · ${contextVerbs()[c.verb] || contextVerbs().created}`));
  card.append(tile, meta);
  card.addEventListener("click", () => openContextNote(c.project, c.id).catch(() => toast(tr("Die Notiz konnte nicht geöffnet werden."))));
  return card;
}

// Auto hat den Anbieter gewechselt (oder fängt bei OpenAI an): kleiner Hinweis als Box über der Antwort.
function modelNoteEl(actions) {
  const box = node("div", "model-note");
  box.setAttribute("role", "note");
  box.update = (items) => {
    const note = items.filter((a) => a.kind === "model").at(-1);
    box.hidden = !note;
    box.replaceChildren(...(note ? [icon("sliders"), node("span", "", note.label)] : []));
  };
  box.update(actions);
  return box;
}

function contextCardsEl(actions) {
  const box = node("div", "out-cards ctx-cards");
  box.update = (items) => {
    const done = new Map();
    for (const a of items) if (a.context && a.status === "ok") done.set(a.context.id, a.context); // dieselbe Notiz mehrfach: der letzte Stand zählt
    box.hidden = done.size === 0;
    box.replaceChildren(...[...done.values()].map(contextCard));
  };
  box.update(actions);
  return box;
}

async function openContextNote(projectId, id) {
  const data = await api(`api/projects/${encodeURIComponent(projectId)}/knowledge/${encodeURIComponent(id)}/text`);
  let text = data.content;
  await openSheet({
    title: contextTitle(data.name),
    sub: [data.name, formatSize(data.size), tr("geändert {0}", exactTime(data.updated_at)), data.ai ? tr("von der KI festgehalten") : ""].filter(Boolean).join(" · "),
    ok: tr("Schließen"),
    wide: true,
    panel: (body) => {
      const show = () => {
        const doc = node("div", "ctx-view");
        doc.append(window.renderMarkdown(text));
        const bar = node("div", "ctx-bar");
        const copy = node("button", "pill ghost small", tr("Kopieren"));
        copy.type = "button";
        copy.addEventListener("click", async () => { try { await navigator.clipboard.writeText(text); toast(tr("Kopiert.")); } catch { toast(tr("Kopieren nicht möglich.")); } });
        bar.append(copy);
        if (data.editable) {
          const edit = node("button", "pill ghost small", tr("Bearbeiten"));
          edit.type = "button";
          edit.addEventListener("click", change);
          bar.append(edit);
        }
        const parts = [doc, bar];
        if (data.truncated) parts.unshift(node("p", "mem-hint", tr("Nur der Anfang wird angezeigt, die Datei ist sehr lang.")));
        body.replaceChildren(...parts);
      };
      const change = () => {
        const area = document.createElement("textarea");
        area.className = "field area pasted-area";
        area.value = text;
        area.maxLength = 60000;
        area.spellcheck = false;
        area.setAttribute("aria-label", tr("Text der Notiz"));
        const save = node("button", "pill primary small", tr("Speichern"));
        save.type = "button";
        const cancel = node("button", "pill ghost small", tr("Abbrechen"));
        cancel.type = "button";
        cancel.addEventListener("click", show);
        save.addEventListener("click", async () => {
          if (!area.value.trim()) { toast(tr("Der Text darf nicht leer sein.")); return; }
          save.disabled = true;
          try {
            await api(`api/projects/${encodeURIComponent(projectId)}/knowledge/${encodeURIComponent(id)}/text`, { method: "PUT", body: JSON.stringify({ content: area.value }) });
            text = area.value;
            toast(tr("Gespeichert."));
            show();
          } catch (err) {
            toast(errorText(err, tr("Speichern hat nicht geklappt.")));
            save.disabled = false;
          }
        });
        const bar = node("div", "ctx-bar");
        bar.append(save, cancel);
        body.replaceChildren(area, bar);
        area.focus();
      };
      show();
    },
  });
}

// Sichtbarer Hinweis unter der Antwort, wenn die KI etwas im Gedächtnis geändert hat (wie „In Erinnerungen gespeichert“ in Claude),
// mit „Rückgängig“ für jede Änderung. Der Server prüft, ob der Eintrag noch so ist, wie die KI ihn hinterlassen hat.
function memoryNoteEl(actions) {
  const box = node("div", "mem-note");
  const undone = new Set();
  box.update = (items) => {
    const done = items.filter((a) => a.kind === "memory" && a.status === "ok");
    box.hidden = done.length === 0;
    if (!done.length) { box.replaceChildren(); return; }
    const open = node("button", "mem-open", tr("Gedächtnis öffnen"));
    open.type = "button";
    open.addEventListener("click", () => openMemory());
    const list = node("span", "mem-text");
    done.forEach((a, i) => {
      if (i) list.append(" · ");
      const key = `${a.undo?.scope}|${a.undo?.project}|${a.undo?.topic}|${a.undo?.now}`;
      list.append(node("span", "mem-what", a.label));
      if (!a.undo) return;
      if (undone.has(key)) { list.append(" ", node("em", "mem-undone", tr("Rückgängig gemacht"))); return; }
      const undo = node("button", "mem-open mem-undo", tr("Rückgängig"));
      undo.type = "button";
      undo.addEventListener("click", async () => {
        undo.disabled = true;
        try {
          await api("api/memory/undo", { method: "POST", body: JSON.stringify({ scope: a.undo.scope, topic: a.undo.topic, prev: a.undo.prev, now: a.undo.now, project_id: a.undo.project || "" }) });
          undone.add(key);
          box.update(items);
        } catch (err) {
          toast(errorText(err, tr("Rückgängig hat nicht geklappt.")));
          undo.disabled = false;
        }
      });
      list.append(" ", undo);
    });
    box.replaceChildren(icon("memory"), list, open);
  };
  box.update(actions);
  return box;
}

// Wann wurde die Nachricht gesendet? „vor 33 Minuten“, „vor 2 Stunden“ (gerundet), danach „Heute Morgen“, „Gestern“,
// „Vorgestern“, „vor 3 Tagen“ und ab einer Woche das Datum.
function sentAgo(iso, now = new Date()) {
  const then = new Date(iso);
  if (Number.isNaN(then.getTime())) return "";
  const mins = Math.max(0, Math.round((now - then) / 60000));
  if (mins < 1) return tr("gerade eben");
  if (mins < 60) return trn(mins, "vor 1 Minute", "vor {0} Minuten");
  if (mins < 360) { const hours = Math.round(mins / 60); return trn(hours, "vor 1 Stunde", "vor {0} Stunden"); }
  const midnight = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const days = Math.round((midnight(now) - midnight(then)) / 86400000);
  if (days <= 0) {
    const h = then.getHours();
    if (h < 5) return tr("Heute Nacht");
    if (h < 11) return tr("Heute Morgen");
    if (h < 14) return tr("Heute Mittag");
    if (h < 18) return tr("Heute Nachmittag");
    return tr("Heute Abend");
  }
  if (days === 1) return tr("Gestern");
  if (days === 2) return tr("Vorgestern");
  if (days < 7) return tr("vor {0} Tagen", days);
  const opts = { day: "numeric", month: "short" };
  if (then.getFullYear() !== now.getFullYear()) opts.year = "numeric";
  return then.toLocaleDateString(kiLocale, opts);
}

const exactTime = (iso) => { const d = new Date(iso); return Number.isNaN(d.getTime()) ? "" : d.toLocaleString(kiLocale, { dateStyle: "medium", timeStyle: "short" }); };

// Eigene Nachricht: Blase, darunter (beim Darüberfahren) Zeitpunkt, Bearbeiten und Kopieren. Die Nummer (data-id)
// kommt vom Server; bis dahin (gerade gesendet) fehlt der Stift.
const hasListLines = (text) => /^\s*([-*+]|\d{1,9}[.)])\s+\S/m.test(text);

function userMessage(text, files = [], meta = {}) {
  const group = node("div", "msg-group user-group");
  if (meta.id) group.dataset.id = String(meta.id);
  group.dataset.at = meta.at || new Date().toISOString();
  if (files.length) {
    const row = node("div", "msg-files");
    for (const f of files) row.append(fileChip(f, false, files));
    group.append(row);
  }
  const bubble = node("div", "msg user");
  const { quote, body } = splitQuote(text);
  if (quote) {
    const cite = node("div", "msg-quote");
    cite.append(icon("quote"), node("span", "msg-quote-text", quote));
    const part = node("div", "msg-text");
    if (hasListLines(body)) { part.classList.add("has-list"); part.append(window.renderMarkdown(body, { plain: true })); } // auch mit Zitat als Liste
    else window.linkifyInto(part, body);
    bubble.append(cite, part);
  } else if (hasListLines(text)) {
    bubble.classList.add("has-list"); // Stichpunkte werden als Liste mit Einrückung dargestellt, sonst bleibt der Text, wie getippt
    bubble.append(window.renderMarkdown(text, { plain: true }));
  } else {
    window.linkifyInto(bubble, text); // Text, wie getippt; Adressen darin sind anklickbar
  }
  bubble.hidden = !text.trim(); // nur Anhang ohne weiteren Text
  const bar = node("div", "msg-meta");
  const time = node("span", "msg-time");
  const refresh = () => { time.textContent = sentAgo(group.dataset.at); time.title = exactTime(group.dataset.at); };
  const keptText = files.filter((f) => f.pasted && f.text); // eingefügte Texte gehen beim Bearbeiten mit
  group.retry = files.length === keptText.length ? { text: body, quote, pasted: keptText } : null; // mit hochgeladenen Dateien geht „Neu erzeugen“ nicht (sie liegen nicht mehr vor)
  const edit = actionButton(tr("Nachricht bearbeiten"), "edit", "msg-act msg-edit-btn", () => startEdit(group, body, files.length > keptText.length, quote, keptText));
  const copy = actionButton(tr("Nachricht kopieren"), "copy", "msg-act", async () => {
    try {
      await navigator.clipboard.writeText(body);
      copy.replaceChildren(icon("check"));
      setTimeout(() => copy.replaceChildren(icon("copy")), 1600);
    } catch { toast(tr("Kopieren nicht möglich.")); }
  });
  copy.hidden = !body.trim();
  bar.append(time, edit, copy);
  group.append(bubble, bar);
  refresh();
  group.addEventListener("pointerenter", refresh);
  group.addEventListener("focusin", refresh);
  // Touchscreen: Antippen blendet die Leiste ein oder aus (es gibt kein Darüberfahren).
  bubble.addEventListener("click", (event) => {
    if (!window.matchMedia("(hover: none)").matches || window.getSelection()?.toString() || event.target.closest("a")) return;
    refresh();
    group.classList.toggle("show-meta");
  });
  return group;
}

// Nachricht bearbeiten: Die Blase wird zum Eingabefeld; „Senden“ ersetzt diese Frage und alles danach durch eine neue Antwort.
function startEdit(group, text, hadFiles, quote = "", pastedIn = []) {
  if (state.streaming) { toast(tr("Warte, bis die Antwort fertig ist.")); return; }
  if (!group.dataset.id) { toast(tr("Diese Nachricht lässt sich gerade nicht bearbeiten.")); return; }
  const bubble = group.querySelector(".msg.user");
  const box = node("div", "msg-edit");
  const pasted = pastedIn.map((f) => ({ name: f.name, text: f.text })); // Arbeitskopie: Änderungen zählen erst beim Senden
  const cards = node("div", "msg-edit-cards");
  const showCards = () => {
    cards.replaceChildren(...pasted.map((f) => attachCard(f, {
      onEdit: () => editPasted(f, showCards),
      onRemove: () => { pasted.splice(pasted.indexOf(f), 1); showCards(); },
    })));
    cards.hidden = pasted.length === 0;
  };
  showCards();
  const area = document.createElement("textarea");
  area.value = text;
  area.maxLength = 20000;
  area.setAttribute("aria-label", tr("Nachricht bearbeiten"));
  const fit = () => { area.style.height = "auto"; area.style.height = `${Math.min(area.scrollHeight, window.innerHeight * 0.5)}px`; };
  area.addEventListener("input", fit);
  const notes = [];
  if (group.nextElementSibling) notes.push(tr("Spätere Nachrichten in diesem Chat werden durch die neue Antwort ersetzt."));
  if (hadFiles) notes.push(tr("Angehängte Dateien werden nicht übernommen. Hänge sie bei Bedarf neu an."));
  if (quote) notes.push(tr("Das Zitat bleibt erhalten."));
  const row = node("div", "msg-edit-row");
  const cancel = node("button", "pill ghost small", tr("Abbrechen"));
  const save = node("button", "pill primary small", tr("Senden"));
  cancel.type = save.type = "button";
  const close = () => { box.remove(); group.classList.remove("editing"); area.removeEventListener("input", fit); };
  cancel.addEventListener("click", close);
  save.addEventListener("click", () => {
    const value = area.value.trim();
    if (!value && !pasted.length) return;
    close();
    sendMessage({ id: Number(group.dataset.id), text: value, el: group, quote, pasted }).catch(() => {});
  });
  area.addEventListener("keydown", (event) => {
    if (event.key === "Escape") { event.preventDefault(); close(); }
    else if (event.key === "Enter" && (event.ctrlKey || event.metaKey) && !event.isComposing) { event.preventDefault(); save.click(); }
  });
  row.append(cancel, save);
  box.append(cards, area);
  if (notes.length) box.append(node("p", "msg-edit-note", notes.join(" ")));
  box.append(row);
  group.classList.add("editing");
  bubble.after(box);
  fit();
  area.focus();
  area.setSelectionRange(area.value.length, area.value.length);
}

// Nach dem Senden kennt die Oberfläche die Nummern der neuen Fragen noch nicht: vom Server holen (nötig zum Bearbeiten).
async function stampMessages(chatId, resync = false) {
  try {
    const messages = await api(`api/chats/${encodeURIComponent(chatId)}/messages`);
    if (state.activeId !== chatId) return;
    const mine = messages.filter((m) => m.role === "user");
    const groups = $("thread").querySelectorAll(".msg-group.user-group");
    if (groups.length !== mine.length) {
      // Ansicht und Server weichen ab (z. B. nach einem Abbruch): lieber den Stand des Servers zeigen als falsche Nummern zu vergeben
      if (resync && !state.streaming) renderMessages(messages);
      return;
    }
    groups.forEach((g, i) => { g.dataset.id = String(mine[i].id); g.dataset.at = mine[i].created_at; });
  } catch { /* der Stift erscheint nach dem nächsten Laden */ }
}

// Unter einer Antwort: Kopieren und „Als Datei“ als dezente Symbole (nur bei der letzten Antwort dauerhaft, sonst beim
// Darüberfahren) und, nur beim Darüberfahren, wann die Antwort fertig wurde.
function answerMeta(text, el, variant = null) {
  const bar = node("div", "msg-meta answer-meta");
  const copy = actionButton(tr("Antwort kopieren"), "copy", "msg-act", async () => {
    try {
      await navigator.clipboard.writeText(text);
      copy.replaceChildren(icon("check"));
      setTimeout(() => copy.replaceChildren(icon("copy")), 1600);
    } catch { toast(tr("Kopieren nicht möglich.")); }
  });
  const save = actionButton(tr("Als Datei speichern"), "download", "msg-act", () => {
    saveFile(tr("antwort.md"), text, "text/markdown").catch(() => toast(tr("Speichern hat nicht geklappt.")));
  });
  // Antwort neu erzeugen (wie „Erneut versuchen“ bei Claude): sendet die Frage davor noch einmal, die alte Antwort wird ersetzt.
  const again = actionButton(tr("Antwort neu erzeugen"), "refresh", "msg-act answer-retry", () => {
    const group = el.previousElementSibling;
    const retry = group?.retry;
    if (state.streaming || !retry || !group.dataset.id) return;
    // Nur die letzte Antwort behält ihre bisherige Fassung (zum Blättern); bei einer früheren ersetzt die neue Antwort den Rest des Chats.
    const last = el.classList.contains("last-answer");
    sendMessage({ id: Number(group.dataset.id), text: retry.text, el: group, quote: retry.quote, pasted: retry.pasted, regenerate: last }).catch(() => {});
  });
  const time = node("span", "msg-time");
  const refresh = () => { time.textContent = sentAgo(el.dataset.at); time.title = exactTime(el.dataset.at); };
  refresh();
  el.addEventListener("pointerenter", refresh);
  el.addEventListener("focusin", refresh);
  bar.append(copy, save, again);
  if (variant && variant.total > 1) bar.append(variantPager(variant));
  bar.append(time);
  return bar;
}

// ``‹ 2/3 ›`` unter der letzten Antwort: zwischen den Fassungen blättern, die „Antwort neu erzeugen“ übrig gelassen hat.
function variantPager(variant) {
  const wrap = node("span", "variant-pager");
  const go = async (index) => {
    const chatId = state.activeId;
    if (!chatId || state.streaming) return;
    try {
      await api(`api/chats/${encodeURIComponent(chatId)}/answer`, { method: "PUT", body: JSON.stringify({ index }) });
      renderMessages(await api(`api/chats/${encodeURIComponent(chatId)}/messages`));
      scrollDown(false);
    } catch { toast(tr("Das hat nicht geklappt.")); }
  };
  const prev = actionButton(tr("Vorherige Fassung"), "chevron-left", "msg-act", () => go(variant.index - 1));
  const next = actionButton(tr("Nächste Fassung"), "chevron", "msg-act", () => go(variant.index + 1));
  prev.disabled = variant.index <= 1;
  next.disabled = variant.index >= variant.total;
  const count = node("span", "variant-count", `${variant.index}/${variant.total}`);
  count.setAttribute("aria-live", "polite");
  wrap.append(prev, count, next);
  return wrap;
}

// Nur die letzte Antwort zeigt ihre Symbole dauerhaft.
function markLastAnswer() {
  const all = $("thread").querySelectorAll(".msg.assistant:not(.pending)");
  all.forEach((el, i) => el.classList.toggle("last-answer", i === all.length - 1));
}

function messageEl(role, text, files = [], actions = [], meta = {}) {
  if (role === "user") return userMessage(text, files, meta);
  const el = node("div", `msg ${role}`);
  if (role === "assistant") {
    if (actions.some((a) => a.kind === "model")) el.append(modelNoteEl(actions));
    const byStep = stepFlow(actions);
    if (!byStep && actions.some((a) => a.kind !== "model" && a.kind !== "question")) el.append(actionsEl(actions));
    if (byStep || actions.some((a) => a.kind === "question")) { const box = node("div", "act-text"); renderAnswerInto(box, text, actions); el.append(box); }
    else el.append(window.renderMarkdown(text));
    if (actions.some((a) => a.file)) el.append(fileCardsEl(actions));
    if (actions.some((a) => a.kind === "artifact" && a.artifact)) el.append(artifactCardsEl(actions));
    if (actions.some((a) => a.context && a.status === "ok")) el.append(contextCardsEl(actions));
    if (actions.some((a) => a.kind === "memory" && a.status === "ok")) el.append(memoryNoteEl(actions));
    const at = meta.at || new Date().toISOString();
    el.dataset.at = at;
    el.append(answerMeta(text, el, meta.variant || null));
    // Touchscreen: Antippen der Antwort blendet die Leiste mit dem Zeitpunkt ein oder aus.
    el.addEventListener("click", (event) => {
      if (!window.matchMedia("(hover: none)").matches || window.getSelection()?.toString() || event.target.closest("a, button, pre, table, summary")) return;
      el.classList.toggle("show-meta");
    });
  } else {
    el.textContent = text;
  }
  return el;
}

function scrollDown(force) {
  const box = $("messages");
  const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 140;
  if (force || nearBottom) box.scrollTop = box.scrollHeight;
}

// Mitlaufen während eine Antwort entsteht (wie in Claude): Der Chat folgt dem Text nur, solange die Antwort noch ins Bild passt.
// Wird sie länger, bleibt ihr Anfang oben stehen, damit man von vorn lesen kann. Wer selbst scrollt, wird nicht zurückgeholt.
// Scrollt man dabei bis ganz ans Ende der Antwort, läuft der Chat ab da mit (``pinned``) und bleibt unten, bis man nach oben scrollt.
// ``set`` = die Position, die wir zuletzt selbst gesetzt haben: Scroll-Ereignisse dazu stammen nicht von der Person.
const follow = { on: true, anchored: false, long: false, pinned: false, set: -1 };

function followReset() {
  follow.on = true;
  follow.anchored = false;
  follow.long = false;
  follow.pinned = false;
  follow.set = -1;
}

function followAnswer(el) {
  if (!follow.on || !el?.isConnected) return;
  const box = $("messages");
  const top = el.getBoundingClientRect().top - box.getBoundingClientRect().top + box.scrollTop - 12;
  const bottom = box.scrollHeight - box.clientHeight;
  const long = top < bottom; // länger als das Bild: sonst passt die Antwort hin und der Chat läuft unten mit
  if (long) follow.long = true;
  follow.anchored = long && !follow.pinned;
  box.scrollTop = follow.pinned ? bottom : Math.min(bottom, Math.max(top, 0));
  follow.set = box.scrollTop;
}

// Seitenmenü per Wischen (wie in der Claude-App): am Handy im Web von links nach rechts öffnen, nach links schließen.
// In Home Assistant bleibt die Geste dem Seitenmenü von Home Assistant überlassen (dort gibt es hier kein Seitenmenü zum Öffnen).
function initSideSwipe() {
  const app = $("app");
  const side = $("sidebar");
  const scrim = $("drawer-scrim");
  const phone = window.matchMedia("(max-width: 800px)");
  const EDGE = 16; // ganz am Rand gehört die Geste dem Browser („zurück“)
  const FAR = 10; // ab so vielen Pixeln gilt es als Wischen
  let gesture = null;

  const scrollsSideways = (el) => {
    for (let node = el; node && node !== document.body && node.id !== "messages"; node = node.parentElement) {
      if (node.scrollWidth <= node.clientWidth + 1) continue;
      const overflow = getComputedStyle(node).overflowX;
      if (overflow === "auto" || overflow === "scroll") return true;
    }
    return false;
  };
  const blocked = (el) =>
    !!document.querySelector(".sheet.show, .set-modal.show, .imgview, .preview.full")
    || !!el.closest("input, textarea, select, [contenteditable='true'], .codebox, .tbl")
    || scrollsSideways(el);

  const setProgress = (progress) => {
    side.style.transform = `translateX(${-(1 - progress) * 105}%)`;
    scrim.style.opacity = String(progress);
    scrim.style.pointerEvents = progress > 0 ? "auto" : "";
  };
  const finish = (open) => {
    side.style.transition = "";
    scrim.style.transition = "";
    void side.offsetWidth; // vom aktuellen Stand aus weiter animieren
    side.style.transform = "";
    scrim.style.opacity = "";
    scrim.style.pointerEvents = "";
    if (open) openMenu(); else closeMenu();
  };

  document.addEventListener("touchstart", (event) => {
    gesture = null;
    if (!isWeb() || !phone.matches || event.touches.length !== 1) return;
    const touch = event.touches[0];
    const open = app.classList.contains("open");
    if (open ? !(side.contains(event.target) || event.target === scrim) : (touch.clientX < EDGE || blocked(event.target))) return;
    gesture = { x: touch.clientX, y: touch.clientY, time: Date.now(), open, width: side.offsetWidth || 300, active: false, progress: open ? 1 : 0 };
  }, { passive: true });

  document.addEventListener("touchmove", (event) => {
    if (!gesture) return;
    const touch = event.touches[0];
    const dx = touch.clientX - gesture.x;
    const dy = touch.clientY - gesture.y;
    if (!gesture.active) {
      // Daumen wischen selten gerade: erst bei deutlich senkrechter Bewegung gilt es als Scrollen.
      if (Math.abs(dy) > 2 * FAR && Math.abs(dy) > Math.abs(dx) * 1.2) { gesture = null; return; }
      if (Math.abs(dx) < FAR) return;
      const wrongWay = gesture.open ? dx > 0 : dx < 0;
      if (wrongWay || Math.abs(dx) < Math.abs(dy) * 0.8) { gesture = null; return; }
      gesture.active = true;
      side.style.transition = "none";
      scrim.style.transition = "none";
    }
    gesture.progress = Math.min(1, Math.max(0, gesture.open ? 1 + dx / gesture.width : dx / gesture.width));
    gesture.dx = dx;
    setProgress(gesture.progress);
  }, { passive: true });

  const end = () => {
    const current = gesture;
    gesture = null;
    if (!current || !current.active) return;
    const speed = (current.dx || 0) / Math.max(1, Date.now() - current.time); // Pixel je Millisekunde, rechts positiv
    const fast = Math.abs(speed) > 0.5;
    finish(fast ? speed > 0 : current.progress > 0.5);
  };
  document.addEventListener("touchend", end, { passive: true });
  document.addEventListener("touchcancel", end, { passive: true });
}

function initFollow() {
  // Zweite Sicherung neben dem CSS (`overflow: clip`): Die Seite selbst gehört nie verschoben. Passiert es doch (Fokus, scrollIntoView), geht sie sofort zurück.
  // Nur mit Maus und Tastatur: Am Handy schiebt iOS die Seite bewusst für die Bildschirmtastatur, das bleibt unangetastet.
  if (window.matchMedia("(pointer: fine)").matches) {
    window.addEventListener("scroll", () => {
      const page = document.scrollingElement;
      if (page && (page.scrollTop || page.scrollLeft)) page.scrollTo(0, 0);
    }, { passive: true });
  }
  const box = $("messages");
  const leave = () => { follow.on = false; follow.pinned = false; follow.set = -1; }; // ab jetzt zählt jede Position als die der Person
  // Nach unten scrollen ist nur dann „weggehen“, solange die Antwort oben festgehalten wird (sonst holt der nächste Textschnipsel
  // die Person wieder nach oben zurück). Ganz unten angekommen, läuft der Chat wieder mit (siehe unten).
  box.addEventListener("wheel", (event) => { if (event.deltaY < 0 || follow.anchored) leave(); }, { passive: true });
  box.addEventListener("touchmove", leave, { passive: true });
  box.addEventListener("pointerdown", (event) => { if (event.target === box) leave(); }); // Rollbalken ziehen
  document.addEventListener("keydown", (event) => {
    const up = ["PageUp", "ArrowUp", "Home"].includes(event.key);
    const down = follow.anchored && ["PageDown", "ArrowDown", "End", " "].includes(event.key);
    if ((up || down) && !event.target.closest?.("input, textarea, button, select, [contenteditable]")) leave();
  });
  // Ganz unten angekommen (selbst gescrollt, nicht von uns gesetzt): ab hier läuft der Chat mit. Bei einer Antwort, die länger als
  // das Bild ist, bleibt er dann unten, statt zum Anfang der Antwort zurückzuspringen.
  box.addEventListener("scroll", () => {
    if (Math.abs(box.scrollTop - follow.set) < 2) return; // das war unsere eigene Position
    if (box.scrollHeight - box.scrollTop - box.clientHeight < 40) {
      follow.on = true;
      if (follow.long) follow.pinned = true;
    }
  }, { passive: true });
  // „Nach unten“ (wie bei Claude): erscheint, sobald man im Chat weit nach oben gescrollt hat.
  const jump = $("to-bottom");
  jump.append(icon("arrowDown"), node("span", "to-bottom-dots"));
  jump.querySelector(".to-bottom-dots").append(node("i"), node("i"), node("i"));
  jump.classList.toggle("working", !!state.streaming);
  jump.addEventListener("click", () => {
    follow.on = true;
    if (follow.long) follow.pinned = true; // „Nach unten“ bei laufender langer Antwort: unten bleiben und mitlaufen
    const far = box.scrollHeight - box.scrollTop - box.clientHeight > 2500; // weite Wege ohne langes Gleiten
    box.scrollTo({ top: box.scrollHeight, behavior: far ? "auto" : "smooth" });
  });
  let queued = false;
  const check = () => {
    queued = false;
    jump.classList.toggle("show", box.scrollHeight - box.scrollTop - box.clientHeight > 320);
  };
  box.addEventListener("scroll", () => { if (!queued) { queued = true; requestAnimationFrame(check); } }, { passive: true });
  new MutationObserver(() => { if (!queued) { queued = true; requestAnimationFrame(check); } }).observe($("thread"), { childList: true });
}

// Trennlinie zwischen dem zusammengefassten älteren Verlauf und den wörtlich mitgeschickten Nachrichten.
function compactNote() {
  const note = node("div", "compact-note");
  note.append(icon("fold"), node("span", "", tr("Ältere Nachrichten sind zusammengefasst. Claude kennt sie ab hier nur als Zusammenfassung.")));
  return note;
}

function renderMessages(messages) {
  const thread = $("thread");
  thread.replaceChildren();
  thread.classList.remove("empty");
  if (messages.length === 0) { showHello(); return; }
  let seenLive = false;
  const anySummarized = messages.some((m) => m.summarized);
  for (const m of messages) {
    if (anySummarized && !seenLive && !m.summarized) { thread.append(compactNote()); }
    if (!m.summarized) seenLive = true;
    thread.append(messageEl(m.role, m.content, m.attachments || [], m.tools || [], { id: m.id, at: m.created_at, variant: m.variant }));
  }
  markLastAnswer();
}

async function selectChat(id) {
  if (state.streaming && state.streaming.chatId === id) return; // läuft hier schon
  if (artifactUi.data && artifactUi.data.chat_id !== id) closeArtifact(); // das Fenster gehört zum Chat des Artefakts
  setView("chat");
  detachRun(); // eine laufende Antwort bleibt auf dem Server und wird dort gespeichert
  releaseRecent();
  state.activeId = id;
  rememberActive();
  state.newProject = null;
  state.heldUnread = null;
  syncDraft();
  renderSide();
  closeMenu();
  const chat = state.chats.find((c) => c.id === id);
  setTitle(chat ? chat.title : idleTitle());
  useChatModel(chat || null);
  $("thread").replaceChildren();
  try {
    const messages = await api(`api/chats/${encodeURIComponent(id)}/messages`);
    renderMessages(messages);
    state.shownAt = chat ? chat.updated_at : null;
    scrollDown(true);
    focusInput();
    await markRead(id); // angezeigt = gelesen
    if (state.activeId === id) attachRun(id).catch(() => {}); // Antwort läuft noch? Dann live weiterverfolgen
  } catch {
    state.activeId = null;
    rememberActive();
    syncDraft();
    await loadAll().catch(() => {});
    showHello();
  }
}

function startNew(projectId = null) {
  closeArtifact();
  setView("chat");
  detachRun();
  releaseRecent();
  state.incognito = false;
  state.activeId = null;
  rememberActive();
  state.heldUnread = null;
  state.newProject = projectId;
  syncDraft();
  renderSide();
  closeMenu();
  setTitle(idleTitle());
  useChatModel(null);
  showHello();
  focusInput();
}

async function renameChat(chat) {
  const title = await openSheet({ title: tr("Chat umbenennen"), label: tr("Name"), value: chat.title, ok: tr("Speichern") });
  if (!title) return;
  try {
    await patchChat(chat, { title: title.slice(0, 120) });
    await loadAll();
    if (state.activeId === chat.id) setTitle(title.slice(0, 120));
  } catch {
    toast(tr("Umbenennen hat nicht geklappt."));
  }
}

async function deleteChat(chat) {
  const yes = await openSheet({
    title: tr("Chat löschen?"),
    sub: tr("„{0}“ wird endgültig gelöscht.", chat.title),
    ok: tr("Löschen"),
    danger: true,
  });
  if (!yes) return;
  if (state.streaming?.chatId === chat.id) detachRun();
  try {
    await api(`api/chats/${encodeURIComponent(chat.id)}`, { method: "DELETE" });
  } catch {
    toast(tr("Löschen hat nicht geklappt."));
    return;
  }
  if (state.activeId === chat.id) startNew();
  dropDraft(chat.id);
  await loadAll();
}

// Kurztitel von der KI holen (der erste Satz der Frage steht bis dahin als Vorlauf-Titel da).
async function refreshTitle(chatId) {
  try {
    const chat = await api(`api/chats/${encodeURIComponent(chatId)}/title`, { method: "POST" });
    const known = state.chats.find((c) => c.id === chatId);
    if (!known || known.title === chat.title) return;
    known.title = chat.title;
    renderSide();
    if (state.activeId === chatId) setTitle(chat.title);
  } catch { /* der Vorlauf-Titel bleibt */ }
}

// ----------------------------------------------------------------- Anhänge
// Dateien bleiben im Arbeitsspeicher des Browsers und gehen mit der Nachricht zum Server. Dort werden sie geprüft und
// weitergereicht; in der Datenbank stehen nur Name, Art und Größe. Mit der Option „Dateien bearbeiten“ legt der Server
// zusätzlich eine Kopie für diesen Chat ab, damit die KI sie lesen und bearbeiten kann (siehe attachments.persist).

const KIND_LABEL = { image: tr("Bild"), pdf: "PDF", text: tr("Text"), word: tr("Word"), excel: tr("Excel"), powerpoint: tr("PowerPoint") };
const MB = 1024 * 1024;
const NATIVE_PDF = 20 * MB; // größere PDFs liest der Server nur als Text (Obergrenze der Claude-API je Anfrage)
const NATIVE_TOTAL = 22 * MB; // Bilder und „angesehene“ PDFs zusammen
const nativeSize = (f) => (f.kind === "image" || (f.kind === "pdf" && f.blob.size <= NATIVE_PDF) ? f.blob.size : 0);
const LIMITS = { files: 5, total: 60 * MB, image: 5 * MB, pdf: 50 * MB, word: 50 * MB, excel: 50 * MB, powerpoint: 50 * MB, text: MB };
const IMAGE_PASSTHROUGH = 1.5 * 1024 * 1024;
const IMAGE_MAX_SIDE = 2000;
const IMAGE_TYPES = ["image/png", "image/jpeg", "image/webp", "image/gif"];
let fileId = 0;

function formatSize(size) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${Math.round(size / 1024)} KB`;
  return `${(size / 1024 / 1024).toLocaleString(kiLocale, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} MB`;
}

function fileKind(file) {
  if (file.type.startsWith("image/")) return "image";
  if (file.type === "application/pdf" || /\.pdf$/i.test(file.name)) return "pdf";
  if (/\.docx$/i.test(file.name)) return "word";
  if (/\.xlsx$/i.test(file.name)) return "excel";
  if (/\.pptx$/i.test(file.name)) return "powerpoint";
  return "text";
}

// Fotos verkleinern: Handy-Bilder sind oft mehrere MB groß; Claude braucht höchstens ~2000 Pixel.
async function prepareImage(file) {
  let bitmap;
  try { bitmap = await createImageBitmap(file); } catch { bitmap = null; }
  const small = IMAGE_TYPES.includes(file.type) && file.size <= IMAGE_PASSTHROUGH;
  if (!bitmap) {
    if (small) return { blob: file, name: file.name, thumb: "" };
    throw new Error(tr("„{0}“ konnte nicht als Bild gelesen werden.", file.name));
  }
  const draw = (maxSide, type, quality) => {
    const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const ctx = canvas.getContext("2d");
    if (type === "image/jpeg") { ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, canvas.width, canvas.height); }
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    return type ? new Promise((resolve) => canvas.toBlob(resolve, type, quality)) : canvas.toDataURL("image/jpeg", 0.7);
  };
  const thumb = draw(240, null);
  let blob = file;
  let name = file.name;
  if (!small) {
    blob = await draw(IMAGE_MAX_SIDE, "image/jpeg", 0.85);
    if (!blob) throw new Error(tr("„{0}“ konnte nicht verkleinert werden.", file.name));
    name = name.replace(/\.[^.]*$/, "") + ".jpg";
  }
  bitmap.close?.();
  return { blob, name, thumb: await thumb };
}

async function addFiles(list) {
  if (state.streaming) { toast(tr("Während einer Antwort können keine Dateien hinzugefügt werden.")); return; }
  const incoming = [...list];
  if (!incoming.length) return;
  let rejected = null;
  for (const raw of incoming) {
    if (state.files.length >= LIMITS.files) { rejected = tr("Höchstens {0} Dateien pro Nachricht.", LIMITS.files); break; }
    const kind = fileKind(raw);
    try {
      let item = { id: ++fileId, kind, name: raw.name || tr("Datei"), blob: raw, thumb: "" };
      if (kind === "image") Object.assign(item, await prepareImage(raw));
      if (item.blob.size > LIMITS[kind]) throw new Error(tr("„{0}“ ist zu groß (höchstens {1}).", item.name, formatSize(LIMITS[kind])));
      if (item.blob.size === 0) throw new Error(tr("„{0}“ ist leer.", item.name));
      const total = state.files.reduce((sum, f) => sum + f.blob.size, 0) + item.blob.size;
      if (total > LIMITS.total) throw new Error(tr("Die Dateien sind zusammen zu groß (höchstens {0}).", formatSize(LIMITS.total)));
      const native = state.files.reduce((sum, f) => sum + nativeSize(f), 0) + nativeSize(item);
      if (native > NATIVE_TOTAL) throw new Error(tr("Bilder und PDFs zusammen sind zu groß (höchstens {0}).", formatSize(NATIVE_TOTAL)));
      item.size = item.blob.size;
      state.files.push(item);
    } catch (err) {
      rejected = err.message;
    }
  }
  renderTray();
  if (rejected) toast(rejected);
}

// Langer eingefügter Text wird ein Textanhang. Er bleibt im Chat gespeichert (die KI sieht ihn auch in Folgefragen) und lässt sich öffnen.
const PASTE_MIN_CHARS = 1500;
const PASTE_MIN_LINES = 20;
const PASTE_MAX_CHARS = 200000; // wie MAX_TEXT_CHARS im Server

function isLongPaste(text) {
  return text.length >= PASTE_MIN_CHARS || text.split("\n").length >= PASTE_MIN_LINES;
}

function pastedFile({ name, text }) {
  const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
  return { id: ++fileId, kind: "text", name, blob, thumb: "", size: blob.size, pasted: true, text };
}

function addPasted(text) {
  if (text.length > PASTE_MAX_CHARS) {
    toast(tr("Der eingefügte Text ist zu lang (höchstens {0} Zeichen).", PASTE_MAX_CHARS.toLocaleString(kiLocale)));
    return;
  }
  const taken = state.files.filter((f) => f.pasted).length;
  const name = taken ? tr("Eingefügter Text ({0}).txt", taken + 1) : tr("Eingefügter Text.txt");
  state.files.push(pastedFile({ name, text }));
  renderTray();
  $("input").focus({ preventScroll: true });
}

function releaseRecent() {
  for (const f of state.recent) f.blob = null;
  state.recent = [];
}

// Entwürfe: Text, Anhänge und Zitat gehören zu dem Chat (oder „neuen Chat“, mit oder ohne Projekt), in dem sie entstanden sind.
// Sie bleiben auf diesem Gerät: Der Text übersteht auch ein Neuladen (localStorage), Anhänge bleiben, solange die Seite offen ist.
// ``state.draftKey`` sagt, wessen Entwurf gerade im Eingabefeld steht (``null`` = noch keiner).
const drafts = new Map();
const DRAFT_LIMIT = 40;
let draftTimer = 0;
const draftStore = () => `ki-drafts:${state.me?.id || ""}`;

function draftKeyNow() {
  if (state.view === "project") return `new:${state.projectId}`;
  if (state.view !== "chat") return state.draftKey; // andere Ansichten haben kein Eingabefeld
  if (state.activeId) return state.activeId === state.incognitoId ? "incognito" : state.activeId;
  if (state.incognito) return "incognito";
  return state.newProject ? `new:${state.newProject}` : "new";
}

function stashDraft() {
  const key = state.draftKey;
  if (!key) return;
  const text = $("input").value;
  if (text.trim() || state.files.length || state.quote) drafts.set(key, { text, files: state.files, quote: state.quote, at: Date.now() });
  else drafts.delete(key);
  writeDrafts();
}

function writeDrafts() {
  if (!state.me) return;
  const kept = [...drafts].filter(([key, d]) => key !== "incognito" && (d.text.trim() || d.quote)) // Inkognito hinterlässt nichts
    .sort((a, b) => b[1].at - a[1].at).slice(0, DRAFT_LIMIT)
    .map(([key, d]) => [key, { text: d.text, quote: d.quote, at: d.at }]);
  try {
    if (kept.length) localStorage.setItem(draftStore(), JSON.stringify(Object.fromEntries(kept)));
    else localStorage.removeItem(draftStore());
  } catch { /* voller oder gesperrter Speicher: Entwürfe bleiben bis zum Neuladen */ }
}

function readDrafts() {
  try {
    for (const [key, d] of Object.entries(JSON.parse(localStorage.getItem(draftStore()) || "{}"))) {
      if (d && typeof d.text === "string") drafts.set(key, { text: d.text, files: [], quote: String(d.quote || ""), at: Number(d.at) || 0 });
    }
  } catch { /* unlesbar: ohne alte Entwürfe weiter */ }
}

// Nach jedem Wechsel des Chats: den alten Entwurf weglegen und den des neuen ins Eingabefeld holen.
function syncDraft() {
  const key = draftKeyNow();
  if (key === state.draftKey) return;
  stashDraft();
  state.draftKey = key;
  const draft = drafts.get(key) || { text: "", files: [], quote: "" };
  $("input").value = draft.text;
  state.files = draft.files;
  setQuote(draft.quote);
  renderTray();
  autosize();
}

function dropDraft(key) {
  if (drafts.delete(key)) writeDrafts();
}

function saveDraftSoon() {
  clearTimeout(draftTimer);
  draftTimer = setTimeout(stashDraft, 300);
}

// Dieselben Dateien für die nächste Frage noch einmal anhängen: kommt aus dem Browser-Speicher, nicht vom Server.
function reattachButton(files) {
  const button = node("button", "reattach");
  button.type = "button";
  button.append(icon("attach"), node("span", "", files.length === 1 ? tr("Wieder anhängen") : tr("Alle wieder anhängen")));
  button.addEventListener("click", () => {
    if (state.streaming) return;
    let added = 0;
    for (const f of files) {
      if (!f.blob || state.files.some((x) => x.blob === f.blob)) continue;
      const total = state.files.reduce((sum, x) => sum + x.blob.size, 0) + f.blob.size;
      if (state.files.length >= LIMITS.files || total > LIMITS.total) { toast(tr("Mehr passt nicht in eine Nachricht.")); break; }
      state.files.push({ ...f, id: ++fileId });
      added += 1;
    }
    renderTray();
    if (added) { toast(tr("Dateien angehängt.")); $("input").focus({ preventScroll: true }); }
  });
  return button;
}

function removeFile(file) {
  state.files = state.files.filter((f) => f.id !== file.id);
  renderTray();
}

function renderTray() {
  const tray = $("attach-tray");
  tray.replaceChildren(...state.files.map((f) => fileChip(f, true, state.files)));
  tray.hidden = state.files.length === 0;
  $("input").placeholder = composerPlaceholder();
}

function toBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1] || "");
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(blob);
  });
}

function initAttachments() {
  const picker = $("file-input");
  $("attach").addEventListener("click", () => {
    if (state.streaming) { toast(tr("Während einer Antwort können keine Dateien hinzugefügt werden.")); return; }
    picker.click();
  });
  picker.addEventListener("change", () => {
    const chosen = [...picker.files];
    picker.value = "";
    addFiles(chosen);
  });
  // Dateien aus der Zwischenablage (z. B. Screenshot) einfügen; langer Text wird (wie in Claude) zum Anhang statt zum Rohtext im Eingabefeld
  $("input").addEventListener("paste", (event) => {
    const files = [...(event.clipboardData?.files || [])];
    if (files.length) {
      event.preventDefault();
      addFiles(files);
      return;
    }
    const text = (event.clipboardData?.getData("text/plain") || "").replace(/\r\n?/g, "\n");
    if (!isLongPaste(text) || state.streaming || state.files.length >= LIMITS.files || $("input").readOnly) return; // sonst normal einfügen
    event.preventDefault();
    addPasted(text);
  });
  // Dateien auf die Seite ziehen
  let depth = 0;
  const hint = $("drop-hint");
  const hasFiles = (event) => [...(event.dataTransfer?.types || [])].includes("Files");
  window.addEventListener("dragenter", (event) => { if (hasFiles(event)) { depth += 1; hint.hidden = false; } });
  window.addEventListener("dragleave", (event) => { if (hasFiles(event) && --depth <= 0) { depth = 0; hint.hidden = true; } });
  window.addEventListener("dragover", (event) => { if (hasFiles(event)) event.preventDefault(); });
  window.addEventListener("drop", (event) => {
    if (!hasFiles(event)) return;
    event.preventDefault();
    depth = 0;
    hint.hidden = true;
    addFiles(event.dataTransfer.files);
  });
}

// ----------------------------------------------------------------- Senden

function setStreaming(active) {
  const button = $("send");
  button.replaceChildren(icon(active ? "stop" : "arrowUp", active));
  button.classList.toggle("stop", active);
  button.setAttribute("aria-label", active ? tr("Antwort stoppen") : tr("Senden"));
  $("to-bottom")?.classList.toggle("working", active); // „Nach unten“ zeigt beim Arbeiten drei Punkte (wie bei Claude)
  // Das Eingabefeld bleibt frei: Man kann schon die nächste Nachricht vorbereiten, gesendet wird nach der Antwort.
}

function autosize() {
  const input = $("input");
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, window.innerHeight * 0.4)}px`;
}

// Der Server meldet sich spätestens alle 15 Sekunden. Kommt viel länger nichts (Handy war gesperrt, Netz gewechselt), ist die
// Verbindung tot, auch wenn der Browser es nicht merkt: dann abbrechen und neu anhängen, sonst bleiben Rückfragen unsichtbar.
const STREAM_SILENCE_MS = 50000;

async function readEvents(response, onEvent) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    let timer;
    const silence = new Promise((_, reject) => { timer = setTimeout(() => reject(new TypeError("stream silent")), STREAM_SILENCE_MS); });
    let result;
    try {
      result = await Promise.race([reader.read(), silence]);
    } catch (err) {
      reader.cancel().catch(() => {});
      throw err;
    } finally { clearTimeout(timer); }
    const { value, done } = result;
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      if (block.startsWith("data: ")) onEvent(JSON.parse(block.slice(6)));
    }
  }
}

// Die Antwort gehört dem Server: Er erzeugt und speichert sie auch dann, wenn dieser Tab den Chat wechselt oder neu lädt.
// Der Browser hängt sich nur an (Senden oder später wieder Anhängen) und zeigt den Verlauf an.
function openRun(chatId) {
  const run = { chatId, controller: new AbortController(), accepted: false, detached: false, stopping: false };
  state.streaming = run;
  setStreaming(true);
  return run;
}

function closeRun(run) {
  if (state.streaming === run) { state.streaming = null; setStreaming(false); }
}

// Ansicht verlässt den laufenden Chat: Verbindung kappen (Server arbeitet weiter), Eingabe sofort wieder frei.
function detachRun() {
  const run = state.streaming;
  if (!run) return;
  run.detached = true;
  clearAsks(run);
  run.busy?.stop();
  state.streaming = null;
  setStreaming(false);
  if (run.accepted) run.controller.abort(); // sonst: sobald der Server die Nachricht angenommen hat (siehe sendMessage)
}

// Stopp-Knopf: Der Server bricht die Antwort ab und behält den bisherigen Text.
function stopAnswer() {
  const run = state.streaming;
  if (!run || run.stopping) return;
  run.stopping = true;
  run.busy?.set({ stopping: true, waiting: false, streaming: false }); // sofort zeigen, dass es angekommen ist (der Server braucht einen Moment)
  api(`api/chats/${encodeURIComponent(run.chatId)}/stop`, { method: "POST" }).catch(() => {});
  // Notbremse, falls der Server nicht antwortet: Verbindung kappen und danach den Stand vom Server holen (siehe consume und settleRun)
  setTimeout(() => { if (!run.detached && state.streaming === run) { run.emergency = true; run.controller.abort(); } }, 8000);
}

async function consume(response, run, bubble) {
  const out = { answer: "", failure: null, title: null, compacted: false, ended: false, actions: [] };
  // Aufbau der Blase: Aktionsliste, Text, offene Rückfragen (entsteht erst mit dem ersten Inhalt, damit der leere Zustand erhalten bleibt)
  const parts = {};
  const byId = new Map();
  const cards = new Map(); // offene Rückfragen: stehen über dem Eingabefeld (Dock), nicht im Verlauf
  run.cards = cards;
  const build = () => {
    if (parts.text) return;
    parts.model = modelNoteEl([]);
    parts.log = actionsEl([]);
    parts.log.hidden = true;
    parts.text = node("div", "act-text");
    parts.files = fileCardsEl([]);
    parts.arts = artifactCardsEl([]);
    parts.ctx = contextCardsEl([]);
    parts.mem = memoryNoteEl([]);
    bubble.replaceChildren(parts.model, parts.log, parts.text, parts.files, parts.arts, parts.ctx, parts.mem, ...(run.busy ? [run.busy.el] : []));
    parts.log.addEventListener("toggle", () => syncBusy());
    parts.text.addEventListener("toggle", () => syncBusy(), true); // „toggle“ steigt nicht auf: im Ablauf hört der Rahmen mit
    run.busy?.onToggle(() => { const all = logs(); const open = !all.some((l) => l.open); all.forEach((l) => { l.open = open; }); });
  };
  // Alle Schrittzeilen der Antwort: im Ablauf eine je Teilschritt, sonst die eine über dem Text
  const logs = () => [...(parts.text ? parts.text.querySelectorAll(":scope > .act-log") : []), ...(parts.log && !parts.log.hidden ? [parts.log] : [])];
  // Was die Warteanzeige gerade zeigt: laufende Aktion, Rückfrage, Hinweistext oder (sobald Text kommt) nur das kleine Zeichen
  let statusText = "";
  const syncBusy = () => {
    if (!run.busy || run.detached) return;
    const running = out.actions.filter((a) => a.status === "running");
    const waiting = out.actions.some((a) => a.status === "waiting") || cards.size > 0;
    const question = [...cards.values()].some((c) => c.answerDirect); // offene Auswahlfrage: „Wartet auf deine Antwort“
    const current = running.at(-1);
    run.busy.set({ tool: current?.label || "", kind: current?.kind || "", recap: running.length ? "" : recapOf(out.actions), status: statusText, waiting, question, stopping: !!run.stopping, streaming: !!out.answer && !running.length && !waiting && !run.stopping, hasSteps: logs().length > 0, stepsOpen: logs().some((l) => l.open) });
  };
  let frame = 0;
  const paint = () => {
    frame = 0;
    if (run.detached) return;
    build();
    renderAnswerInto(parts.text, out.answer, out.actions); // gleicht ab: Codeblöcke und ihre Knöpfe bleiben bestehen (Kopieren geht schon beim Schreiben)
    syncBusy();
    followAnswer(bubble);
  };
  try {
    await readEvents(response, (ev) => {
      if (ev.type === "delta") {
        out.answer += ev.text;
        statusText = "";
        try { run.onText?.(out.answer); } catch { /* das Vorlesen darf die Anzeige nicht stören */ }
        if (!frame) frame = requestAnimationFrame(paint);
      } else if (ev.type === "status") {
        statusText = ev.text.replace(/\s*…\s*$/, "");
      } else if (ev.type === "tool") {
        byId.set(ev.id, { label: ev.label, kind: ev.kind, status: ev.status, note: ev.note || "", file: ev.file || null, link: ev.link || "", undo: ev.undo || null, artifact: ev.artifact || null, context: ev.context || null, question: ev.question || null, at: ev.at ?? null, detail: ev.detail || "" });
        out.actions = [...byId.values()];
        if (!frame) frame = requestAnimationFrame(paint); // Schritt oder beantwortete Rückfrage gleich an ihre Stelle im Text setzen
        if (!run.detached) {
          build(); parts.model.update(out.actions);
          if (stepFlow(out.actions)) parts.log.hidden = true; else parts.log.update(out.actions); // im Ablauf stehen die Schritte zwischen dem Text
          parts.files.update(out.actions); parts.arts.update(out.actions); parts.ctx.update(out.actions); parts.mem.update(out.actions); followAnswer(bubble);
          // Ein neues oder geändertes Artefakt öffnet sich am Laptop und Tablet gleich neben dem Chat (am Handy erst per Karte)
          if (ev.artifact && ev.status === "ok" && window.matchMedia("(min-width: 1000px)").matches && (artifactUi.id === ev.artifact.id || !artifactUi.seen.has(ev.artifact.id + ":" + ev.id))) {
            artifactUi.seen.add(ev.artifact.id + ":" + ev.id);
            openArtifact(ev.artifact.id).catch(() => {});
          }
        }
      } else if (ev.type === "approval") {
        if (!run.detached) { build(); const card = approvalCard(run.chatId, ev); cards.set(ev.id, card); $("dock-asks").append(card); syncDock(); noteAsk(run); }
      } else if (ev.type === "approval_done") {
        cards.get(ev.id)?.remove();
        cards.delete(ev.id);
        syncDock();
        if (!run.detached) noteAsk(run);
      } else if (ev.type === "question") {
        if (!run.detached) { build(); const card = questionCard(run.chatId, ev); cards.set(ev.id, card); $("dock-asks").append(card); syncDock(); setAsking(card); noteAsk(run); }
      } else if (ev.type === "question_done") {
        const card = cards.get(ev.id);
        card?.remove();
        cards.delete(ev.id);
        if (card && state.asking === card) setAsking([...cards.values()].findLast((c) => c.answerDirect) || null);
        syncDock();
        if (!run.detached) noteAsk(run);
      } else if (ev.type === "compacted") {
        out.compacted = true;
      } else if (ev.type === "error") {
        out.failure = { message: withReset(ev.message, ev.resets_at), text: ev.text || "" };
        out.ended = true;
        refreshLimits().catch(() => {});
      } else if (ev.type === "done") {
        out.title = ev.title;
        out.ended = true;
        refreshLimits().catch(() => {});
      } else if (ev.type === "stopped") {
        // Abgebrochen: mit Teilantwort bleibt sie stehen; ohne ist die Frage auf dem Server zurückgenommen, sie geht ins Eingabefeld zurück
        out.stopped = true;
        out.title = ev.title || null;
        out.ended = true;
        if (!ev.kept) out.failure = { message: "", text: ev.text || "", stopped: true };
        refreshLimits().catch(() => {});
      }
      syncBusy();
    });
  } catch (err) {
    if (err.name !== "AbortError") out.lost = true;
  } finally {
    if (frame) cancelAnimationFrame(frame);
    clearAsks(run);
  }
  // Strom ohne Abschluss, ohne dass wir ihn selbst beendet haben: Verbindung verloren, der Server macht weiter.
  if (!out.ended && !run.controller.signal.aborted) out.lost = true;
  if (run.controller.signal.aborted) out.lost = !!run.emergency && !out.ended; // Notbremse: neu anhängen bzw. den Stand des Servers laden
  return out;
}

// ------------------------------------------------- Warteanzeige
// Solange die KI arbeitet: kleines bewegtes Zeichen plus ein Wort (oder die laufende Aktion, z. B. „Entitäten suchen: Licht“).
// Beim Schreiben bleibt nur das kleine Zeichen unter dem Text. Nach 20 s kommt die Wartezeit dazu, nach 60 s ein Hinweis.

const THINK_WORDS = [tr("Denkt nach"), tr("Überlegt"), tr("Tüftelt"), tr("Sortiert Gedanken"), tr("Wägt ab"), tr("Grübelt"), tr("Knobelt"), tr("Formuliert"), tr("Bröselt auf"), tr("Sinniert")];

// Welches Zeichen zur Tätigkeit passt: Feder beim Schreiben von Dateien und Bildern, Lupe beim Suchen und Lesen, Blitz bei Aktionen, sonst Punkte.
const BUSY_ART = {
  file: "pen", "file-edit": "pen", image: "pen",
  web: "look", read: "look", knowledge: "look", skill: "look", "skill-ext": "look", "memory-read": "look", "gh-read": "look", "file-read": "look", "mcp-read": "look",
  execute: "act", write: "act", "gh-write": "act", "mcp-write": "act", memory: "act", "knowledge-write": "pen", "skill-write": "pen",
};
const HA_KINDS = ["read", "execute", "write"];

// Kurzfassung des zuletzt Erledigten („2 Dateien erstellt“), damit man zwischen zwei Schritten sieht, was geschehen ist.
function recapOf(actions) {
  const done = actions.filter((a) => a.status === "ok");
  const last = done.at(-1);
  if (!last) return "";
  const count = (kind) => done.filter((a) => a.kind === kind).length;
  const n = count(last.kind);
  switch (last.kind) {
    case "file": return trn(n, "Datei erstellt", "{0} Dateien erstellt");
    case "file-edit": return trn(n, "Datei bearbeitet", "{0} Dateien bearbeitet");
    case "image": return trn(n, "Bild erzeugt", "{0} Bilder erzeugt");
    case "file-read": return trn(n, "Datei angesehen", "{0} Dateien angesehen");
    case "skill": case "skill-ext": {
      const used = done.filter((a) => a.kind === "skill" || a.kind === "skill-ext").length;
      return trn(used, "Skill genutzt", "{0} Skills genutzt");
    }
    case "memory": return tr("Gedächtnis aktualisiert");
    case "knowledge-write": return tr("Im Projektkontext gespeichert");
    case "skill-write": return tr("Skill gespeichert");
    case "schedule": return trn(n, "Aufgabe geplant", "{0} Aufgaben geplant");
    case "web": {
      const web = done.filter((a) => a.kind === "web");
      const searches = web.filter((a) => a.label.startsWith(tr("Websuche"))).length;
      const bits = [];
      const pages = web.length - searches;
      if (searches) bits.push(trn(searches, "1 Suche", "{0} Suchen"));
      if (pages) bits.push(trn(pages, "1 Seite gelesen", "{0} Seiten gelesen"));
      return tr("Recherche im Web ({0})", bits.join(", "));
    }
    case "mcp-read": case "mcp-write": {
      const mcp = done.filter((a) => a.kind.startsWith("mcp-")).length;
      return trn(mcp, "1 Aktion über Konnektoren", "{0} Aktionen über Konnektoren");
    }
    case "gh-read": case "gh-write": {
      const gh = done.filter((a) => a.kind.startsWith("gh-")).length;
      return trn(gh, "1 Aktion bei GitHub", "{0} Aktionen bei GitHub");
    }
    default: {
      if (!HA_KINDS.includes(last.kind)) return "";
      const ha = done.filter((a) => HA_KINDS.includes(a.kind)).length;
      return trn(ha, "1 Aktion in Home Assistant", "{0} Aktionen in Home Assistant");
    }
  }
}

// Bewegtes Zeichen (SVG, Farbe aus dem Thema): Punkte, schreibende Feder, Lupe, Blitz. CSS wählt über data-art.
function busyArt() {
  const svg = (tag, attrs = {}, ...kids) => {
    const el = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    el.append(...kids);
    return el;
  };
  const art = svg("svg", { viewBox: "0 0 36 22", class: "busy-art", "aria-hidden": "true" });
  // Feder: Spitze im Ursprung der Gruppe, der Körper wächst nach oben rechts; CSS führt sie über die Wellenlinie.
  const feather = svg("g", { class: "feather-move" },
    svg("g", { transform: "translate(-5 -19)" },
      svg("path", { class: "feather-body", d: "M19 5.2c-6.3.2-10.7 3.6-12.3 9.3l-.9 3.3 3.3-.9c5.7-1.6 9.1-6 9.9-11.7z" }),
      svg("path", { class: "feather-rib", d: "M5 19.2L15.5 8.7M10.4 14.2h4.6M12.4 11.8h3.9" })));
  art.append(
    svg("g", { class: "art-dots" }, ...[[14, 5], [22, 5], [22, 17], [14, 17]].map(([x, y]) => svg("circle", { cx: x, cy: y, r: 2.3 }))), // vier Punkte im Quadrat, wie bei Claude
    svg("g", { class: "art-pen" }, svg("path", { class: "pen-line", d: "M4 18q3.5-4 7 0t7 0t7 0", pathLength: 24 }), feather),
    svg("g", { class: "art-look", transform: "translate(4 1)" }, svg("circle", { cx: 12, cy: 9, r: 5 }), svg("path", { d: "M16 13l5 5" })),
    svg("g", { class: "art-act", transform: "translate(4 1)" }, svg("path", { d: "M15 2L7 11.5h5.5L11 18l8-9.5h-5.5z" })),
  );
  return art;
}
const BUSY_SHOW_TIME = 20;
const BUSY_SHOW_HINT = 60;

function makeBusy() {
  const el = node("div", "busy");
  el.setAttribute("role", "status");
  const spark = busyArt();
  const word = node("span", "busy-word");
  const extra = node("span", "busy-extra");
  const hint = node("p", "busy-hint", tr("Das dauert etwas länger. Du kannst den Chat verlassen, die Antwort wird trotzdem fertig."));
  for (const part of [spark, word, extra, hint]) part.setAttribute("aria-hidden", "true");
  hint.hidden = true;
  // Pfeil rechts neben der Zeit (wie bei Claude): zeigt oder versteckt die Schritte; nur da, wenn es schon Schritte gibt
  const toggle = node("button", "busy-toggle");
  toggle.type = "button";
  toggle.hidden = true;
  toggle.setAttribute("aria-label", tr("Schritte anzeigen"));
  toggle.setAttribute("aria-expanded", "false");
  el.append(node("span", "sr-only", tr("Die Antwort wird erstellt")), spark, word, extra, toggle, hint);

  const started = Date.now();
  const words = [...THINK_WORDS].sort(() => Math.random() - 0.5);
  const now = { tool: "", kind: "", recap: "", status: "", waiting: false, streaming: false, stopping: false, hasSteps: false, stepsOpen: false };
  let index = 0;
  let recapShown = "";
  let shown = "";
  let timer = 0;

  const paint = () => {
    const seconds = Math.floor((Date.now() - started) / 1000);
    el.classList.toggle("compact", now.streaming);
    el.classList.toggle("paused", now.waiting);
    if (now.recap !== recapShown) { recapShown = now.recap; index = 0; } // Neues Ergebnis: zuerst kurz zeigen, dann wieder Denkwörter
    const cycle = now.recap ? [now.recap, ...words] : words;
    spark.dataset.art = now.stopping || now.streaming || now.waiting || !now.tool ? "dots" : BUSY_ART[now.kind] || "dots";
    const label = now.stopping ? `${tr("Wird abgebrochen")} …` : now.waiting ? (now.question ? tr("Wartet auf deine Antwort") : tr("Wartet auf deine Freigabe")) : (now.tool || now.status || cycle[index % cycle.length]) + (now.recap && !now.tool && !now.status && index % cycle.length === 0 ? "" : " …");
    if (label !== shown) {
      shown = label;
      word.textContent = label;
      word.classList.remove("swap");
      void word.offsetWidth; // Animation neu starten
      word.classList.add("swap");
    }
    extra.textContent = !now.streaming && !now.waiting && seconds >= BUSY_SHOW_TIME ? elapsedText(seconds) : "";
    toggle.hidden = !now.hasSteps || now.streaming;
    toggle.setAttribute("aria-expanded", String(now.stepsOpen));
    toggle.classList.toggle("open", now.stepsOpen);
    hint.hidden = now.streaming || now.waiting || now.stopping || seconds < BUSY_SHOW_HINT;
  };
  const stop = () => { clearInterval(timer); timer = 0; };
  let ticks = 0;
  timer = setInterval(() => {
    if (!el.isConnected) { stop(); return; }
    if (++ticks % 4 === 0) index += 1; // alle 4 Sekunden ein neues Wort
    paint();
  }, 1000);
  paint();
  return {
    el,
    stop,
    onToggle(handler) { toggle.addEventListener("click", handler); },
    set(next) { Object.assign(now, next); paint(); },
  };
}

// Dauer wie bei Claude: „45 Sek.“, „4 Min. 40 Sek.“
function elapsedText(seconds) {
  return seconds < 60 ? tr("{0} Sek.", seconds) : tr("{0} Min. {1} Sek.", Math.floor(seconds / 60), seconds % 60);
}

function addBusy(run, bubble) {
  run.busy = makeBusy();
  bubble.append(run.busy.el);
}

// Kurzwahl: ⌘ (Mac) bzw. Strg (Windows, Linux) plus Umschalt plus Buchstabe. Mit Umschalt, weil Strg/⌘ allein
// (F, N, P …) dem Browser gehört. Die Taste steht nur im Hover am Knopf; am Handy gibt es sie nicht.
const IS_MAC = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
const shortcutText = (letter) => (IS_MAC ? `⇧⌘${letter}` : tr("Strg+Umschalt+{0}", letter));

function initShortcuts() {
  for (const key of document.querySelectorAll(".nav-key[data-key]")) key.textContent = shortcutText(key.dataset.key);
  const actions = {
    KeyO: () => startNew(),
    KeyF: () => openSearch(),
    KeyP: () => createProject(),
    KeyG: () => (state.me?.schedules ? openSchedules() : null),
  };
  document.addEventListener("keydown", (event) => {
    const mod = IS_MAC ? event.metaKey && !event.ctrlKey : event.ctrlKey && !event.metaKey;
    const run = actions[event.code];
    if (!run || !mod || !event.shiftKey || event.altKey || event.isComposing) return;
    event.preventDefault();
    if (sheetDone) return;
    Promise.resolve(run()).catch(() => {});
  });
}

// Dock über dem Eingabefeld: Nutzungslimit und offene Rückfragen der KI (wie in Claude selbst).
function syncDock() {
  const dock = $("dock");
  if (!dock) return;
  dock.hidden = $("limit-notices").hidden && $("dock-asks").childElementCount === 0 && ($("ask-elsewhere")?.hidden ?? true);
}

function clearAsks(run) {
  for (const card of run.cards?.values() || []) card.remove();
  if (state.asking && [...(run.cards?.values() || [])].includes(state.asking)) setAsking(null);
  run.cards?.clear();
  syncDock();
}

// Rückfrage der KI vor einer Änderung in Home Assistant.
function approvalCard(chatId, ev) {
  const card = node("div", "ask-card");
  card.setAttribute("role", "group");
  card.setAttribute("aria-label", tr("Rückfrage"));
  const question = { github: tr("Soll diese Änderung bei GitHub ausgeführt werden?"), memory: tr("Soll die KI das im Gedächtnis ändern?"), connector: tr("Soll diese Änderung über den Konnektor ausgeführt werden?"), image: tr("Soll dieses Bild erzeugt werden?"), research: tr("Soll die Recherche gestartet werden?"), tokens: tr("Soll die Antwort trotz erreichtem Monatslimit erzeugt werden?"), skill: tr("Soll dieses Skill gespeichert werden?"), schedule: tr("Soll diese geplante Aufgabe angelegt werden?"), server: tr("Soll diese Änderung auf dem Server ausgeführt werden?") }[ev.topic] || tr("Soll diese Änderung in Home Assistant ausgeführt werden?");
  card.append(node("div", "ask-title", question), node("div", "ask-what", ev.label));
  if (ev.topic === "server" && ev.risk) {
    // Risikostufe, vom Agenten auf dem Server berechnet (nicht von der KI)
    const heavy = ev.risk >= 2;
    card.append(node("div", `ask-risk${heavy ? " heavy" : ""}`, heavy ? tr("Stufe 2: weitreichend, bitte genau prüfen") : tr("Stufe 1: umkehrbar")));
  }
  if (ev.details) {
    const more = document.createElement("details");
    more.className = "ask-details";
    more.open = ["research", "skill", "schedule", "server"].includes(ev.topic); // Deep Research: Zeit und Kosten; Skill und Aufgabe: die Vorschau; Server: der genaue Befehl soll man vor dem Zulassen sehen
    more.append(node("summary", "", tr("Einzelheiten")), node("pre", "", ev.details));
    card.append(more);
  }
  const row = node("div", "ask-actions");
  const answer = async (decision) => {
    for (const b of row.querySelectorAll("button")) b.disabled = true;
    try {
      await api(`api/chats/${encodeURIComponent(chatId)}/approve`, { method: "POST", body: JSON.stringify({ id: ev.id, decision }) });
    } catch {
      toast(tr("Die Rückfrage ist nicht mehr offen."));
    }
  };
  const mk = (label, cls, decision) => {
    const b = node("button", `pill ${cls}`, label);
    b.type = "button";
    b.addEventListener("click", () => answer(decision));
    return b;
  };
  row.append(mk(tr("Zulassen"), "primary", "allow"), mk(tr("Ablehnen"), "ghost", "deny"));
  if (ev.chat_ok) {
    // Server: gilt nur für genau diesen Server, deshalb mit Namen und kurz
    const label = ev.topic === "server" && ev.server ? tr("Für {0} im Chat immer", ev.server.length > 24 ? `${ev.server.slice(0, 23)}…` : ev.server)
      : ev.topic === "github" ? tr("Für dieses Repo im Chat immer") : tr("In diesem Chat immer zulassen");
    const b = mk(label, "ghost", "allow_chat");
    if (ev.topic === "github") b.title = tr("Weitere Commits auf Nebenzweigen, Pull Requests und Kommentare in diesem Repository in diesem Chat ohne Rückfrage zulassen. Mergen, Hauptzweig, Workflows und Löschen fragen immer.");
    if (ev.topic === "server" && ev.server) b.title = tr("Alle weiteren Änderungen auf {0} in diesem Chat ohne Rückfrage zulassen. Andere Server fragen weiter nach.", ev.server);
    row.append(b);
  }
  card.append(row);
  return card;
}

// ------------------------------------------------- Rückfragen mit Auswahl (ask_user)
// Box über dem Eingabefeld wie bei Claude: bis zu vier Fragen nacheinander, Einfach- oder Mehrfachauswahl, optional mit
// Vorschau, immer mit „Etwas anderes“. Die Höhe richtet sich nach dem Inhalt und gleitet beim Wechsel der Frage mit.
// Alle Texte kommen von der KI und werden nur als Text gesetzt.
function questionCard(chatId, ev) {
  const questions = Array.isArray(ev.questions) ? ev.questions : [];
  const picks = questions.map(() => new Set());
  const others = questions.map(() => "");
  const done = questions.map(() => false); // beantwortet oder übersprungen
  let at = 0;
  let sending = false;
  let shownPreview = -1;

  const card = node("div", "ask-card q-card");
  card.qid = ev.id;
  card.tabIndex = -1;
  card.setAttribute("role", "group");
  card.setAttribute("aria-label", tr("Rückfrage"));

  const head = node("div", "q-head");
  const title = node("div", "q-title");
  title.id = `q-title-${ev.id}`;
  const nav = node("div", "q-nav");
  const prev = node("button", "icon-btn q-step");
  prev.type = "button";
  prev.append(icon("chevron-left"));
  prev.setAttribute("aria-label", tr("Vorherige Frage"));
  const count = node("span", "q-count");
  const next = node("button", "icon-btn q-step");
  next.type = "button";
  next.append(icon("chevron"));
  next.setAttribute("aria-label", tr("Nächste Frage"));
  nav.append(prev, count, next);
  nav.hidden = questions.length < 2;
  const close = node("button", "icon-btn q-close");
  close.type = "button";
  close.append(icon("close"));
  close.setAttribute("aria-label", tr("Rückfrage überspringen"));
  close.title = tr("Rückfrage überspringen");
  head.append(title, nav, close);

  const body = node("div", "q-body");
  const list = node("div", "q-options");
  list.setAttribute("aria-labelledby", title.id);
  const pane = node("div", "q-preview");
  const pre = node("pre", "q-preview-text");
  pane.append(pre);
  body.append(list, pane);

  const foot = node("div", "q-foot");
  const picked = node("span", "q-picked");
  const skip = node("button", "pill ghost q-skip", tr("Überspringen"));
  skip.type = "button";
  const go = node("button", "icon-btn q-go");
  go.type = "button";
  go.append(icon("arrowUp"));
  foot.append(picked, skip, go);
  card.append(head, body, foot);

  const multi = () => !!questions[at]?.multi;
  const last = () => at === questions.length - 1;
  const answered = (i) => picks[i].size > 0 || others[i].trim() !== "";

  const post = async (payload) => {
    if (sending) return;
    sending = true;
    card.classList.add("busy");
    for (const b of card.querySelectorAll("button, input")) b.disabled = true;
    try {
      await api(`api/chats/${encodeURIComponent(chatId)}/answer`, { method: "POST", body: JSON.stringify({ id: ev.id, ...payload }) });
    } catch {
      toast(tr("Die Rückfrage ist nicht mehr offen."));
    }
  };
  const submit = () => post({ answers: questions.map((_, i) => (answered(i) ? { selected: [...picks[i]], other: others[i].trim() } : null)) });
  card.answerDirect = (text) => post({ direct: text });

  // Weiter zur nächsten offenen Frage; sind alle durch, wird abgeschickt (bei der letzten Frage immer).
  const advance = () => {
    done[at] = true;
    const open = questions.findIndex((_, i) => i > at && !done[i]);
    if (open >= 0) show(open);
    else if (last() || done.every(Boolean)) submit();
    else show(questions.findIndex((_, i) => !done[i]));
  };

  const setPreview = (index) => {
    const options = questions[at]?.options || [];
    const withPreview = options.map((o, i) => (o.preview ? i : -1)).filter((i) => i >= 0);
    pane.hidden = withPreview.length === 0;
    body.classList.toggle("with-preview", !pane.hidden);
    if (pane.hidden) return;
    const chosen = [...picks[at]].find((i) => options[i]?.preview);
    const target = options[index]?.preview ? index : chosen ?? withPreview[0];
    if (target === shownPreview) return;
    shownPreview = target;
    pre.textContent = options[target].preview;
    pane.setAttribute("aria-label", tr("Vorschau: {0}", options[target].label));
  };

  const optionEl = (option, index) => {
    const isMulti = multi();
    const row = node("button", "q-opt");
    row.type = "button";
    row.setAttribute("role", isMulti ? "checkbox" : "radio");
    const mark = isMulti ? node("span", "q-check") : node("span", "q-num", String(index + 1));
    if (isMulti) mark.append(icon("check"));
    const text = node("span", "q-opt-text");
    text.append(node("span", "q-label", option.label));
    if (option.description) text.append(node("span", "q-desc", option.description));
    row.append(mark, text);
    const sync = () => {
      const on = picks[at].has(index);
      row.classList.toggle("on", on);
      row.setAttribute("aria-checked", on ? "true" : "false");
    };
    sync();
    row.sync = sync;
    row.addEventListener("pointerenter", () => setPreview(index));
    row.addEventListener("focus", () => setPreview(index));
    row.addEventListener("click", () => choose(index));
    return row;
  };

  const choose = (index) => {
    if (sending || !questions[at]?.options[index]) return;
    if (multi()) {
      if (picks[at].has(index)) picks[at].delete(index);
      else picks[at].add(index);
      for (const row of list.querySelectorAll(".q-opt")) row.sync();
      syncFoot();
      setPreview(index);
      return;
    }
    picks[at] = new Set([index]);
    others[at] = "";
    for (const row of list.querySelectorAll(".q-opt")) row.sync();
    advance();
  };

  const otherEl = () => {
    const row = node("label", "q-other");
    const mark = multi() ? node("span", "q-check") : node("span", "q-num q-pen");
    mark.append(icon(multi() ? "check" : "edit"));
    const field = node("input", "q-other-input");
    field.type = "text";
    field.maxLength = 2000;
    field.placeholder = tr("Etwas anderes");
    field.setAttribute("aria-label", tr("Eigene Antwort"));
    field.value = others[at];
    const sync = () => row.classList.toggle("on", others[at].trim() !== "");
    field.addEventListener("input", () => { others[at] = field.value; sync(); syncFoot(); });
    field.addEventListener("keydown", (event) => {
      if (event.isComposing) return;
      if (event.key === "Enter") {
        event.preventDefault();
        if (others[at].trim() || picks[at].size) advance();
      }
      event.stopPropagation(); // Ziffern und Pfeile gehören hier dem Text
    });
    row.append(mark, field);
    sync();
    if (!multi()) {
      // Einfachauswahl: Überspringen steht direkt neben dem Feld (wie bei Claude), eine eigene Fußzeile gibt es nicht
      const skipHere = node("button", "pill ghost q-skip", tr("Überspringen"));
      skipHere.type = "button";
      skipHere.addEventListener("click", (event) => { event.preventDefault(); skipOne(); });
      row.append(skipHere);
    }
    return row;
  };

  const syncFoot = () => {
    foot.hidden = !multi();
    const n = picks[at].size + (others[at].trim() ? 1 : 0);
    picked.textContent = trn(n, "1 ausgewählt", "{0} ausgewählt");
    const label = last() ? tr("Absenden") : tr("Weiter");
    go.setAttribute("aria-label", label);
    go.title = label;
    go.disabled = sending || n === 0;
    go.replaceChildren(icon(last() ? "arrowUp" : "chevron"));
  };

  const skipOne = () => {
    picks[at].clear();
    others[at] = "";
    advance();
  };

  // Höhe weich anpassen: alte Höhe merken, Inhalt tauschen, auf die neue Höhe gleiten (ohne Bewegung, wenn gewünscht)
  const resize = (swap) => {
    const before = card.isConnected ? card.offsetHeight : 0;
    swap();
    if (!before || window.matchMedia("(prefers-reduced-motion: reduce)").matches || !card.animate) return;
    const after = card.offsetHeight;
    if (Math.abs(after - before) < 2) return;
    card.animate([{ height: `${before}px` }, { height: `${after}px` }], { duration: 180, easing: "cubic-bezier(.2, 0, 0, 1)" });
  };

  const show = (index) => {
    at = Math.max(0, Math.min(questions.length - 1, index));
    shownPreview = -1;
    resize(() => {
      const q = questions[at];
      title.textContent = q.question;
      count.textContent = tr("{0} von {1}", at + 1, questions.length);
      prev.disabled = at === 0;
      next.disabled = at === questions.length - 1;
      list.setAttribute("role", q.multi ? "group" : "radiogroup");
      list.replaceChildren(...q.options.map(optionEl), otherEl());
      setPreview(-1);
      syncFoot();
    });
  };

  prev.addEventListener("click", () => show(at - 1));
  next.addEventListener("click", () => show(at + 1));
  close.addEventListener("click", () => post({ skipped: true }));
  skip.addEventListener("click", skipOne);
  go.addEventListener("click", () => { if (picks[at].size || others[at].trim()) advance(); });
  card.addEventListener("keydown", (event) => {
    if (event.ctrlKey || event.metaKey || event.altKey || sending) return;
    const digit = Number(event.key);
    if (Number.isInteger(digit) && digit >= 1 && digit <= (questions[at]?.options.length || 0)) {
      event.preventDefault();
      choose(digit - 1);
      list.querySelectorAll(".q-opt")[digit - 1]?.focus({ preventScroll: true });
    } else if (event.key === "ArrowLeft" && at > 0) { event.preventDefault(); show(at - 1); }
    else if (event.key === "ArrowRight" && at < questions.length - 1) { event.preventDefault(); show(at + 1); }
    else if (event.key === "Escape") { event.preventDefault(); post({ skipped: true }); }
  });

  show(0);
  return card;
}

// Solange eine Auswahlfrage offen ist, geht Getipptes im Eingabefeld als direkte Antwort an die KI.
function setAsking(card) {
  state.asking = card || null;
  const input = $("input");
  input.placeholder = card ? tr("Oder direkt antworten …") : composerPlaceholder();
  if (card && !window.matchMedia("(pointer: coarse)").matches && !input.value.trim()) card.focus({ preventScroll: true });
}

function answerDirect() {
  const input = $("input");
  const text = input.value.trim();
  if (!state.asking || !text) return false;
  state.asking.answerDirect(text);
  input.value = "";
  autosize();
  return true;
}

// Beantwortete Rückfragen im Text der Antwort, an der Stelle, an der die KI gefragt hat (wie bei Claude):
// umrandeter Block, je Frage die Frage in Grau und darunter die Antwort. ``at`` ist die Stelle im Antworttext
// (UTF-16 wie in JavaScript); fehlt sie, steht der Block am Anfang.
function answeredCard(action) {
  const box = node("div", "q-answered");
  box.setAttribute("role", "group");
  box.setAttribute("aria-label", action.label || tr("Rückfrage"));
  for (const row of action.question) {
    const item = node("div", `q-answered-item${row.skipped ? " skipped" : ""}`);
    item.append(node("div", "q-answered-q", row.question || ""), node("div", "q-answered-a", row.answer || ""));
    box.append(item);
  }
  return box;
}

// Läuft die Antwort in Teilschritten (jeder Schritt kennt seine Stelle im Text, `at`)? Dann stehen Text und Schrittzeilen abwechselnd.
// Ältere Antworten ohne diese Angabe behalten die eine Zeile über dem Text.
const stepFlow = (actions) => actions.some((a) => isStep(a) && Number.isInteger(a.at));

// Stationen der Antwort in der Reihenfolge, wie sie entstanden: Schritte (in einer Zeile zusammengefasst, solange dazwischen kein Text kam) und beantwortete Rückfragen.
function flowOf(actions, text) {
  const cut = (n) => Math.max(0, Math.min(n, text.length));
  const byStep = stepFlow(actions);
  const entries = [];
  for (const a of actions) {
    if (a.kind === "question") {
      if (Array.isArray(a.question) && a.question.length) entries.push({ type: "question", a, at: Number.isInteger(a.at) ? cut(a.at) : 0 });
    } else if (byStep && isStep(a)) {
      const at = Number.isInteger(a.at) ? cut(a.at) : 0;
      const last = entries.at(-1);
      // Nur Leerraum zwischen zwei Schritten ist kein Zwischenstand
      if (last && last.type === "steps" && !text.slice(last.at, at).trim()) last.items.push(a);
      else entries.push({ type: "steps", at, items: [a] });
    }
  }
  return entries.sort((x, y) => x.at - y.at);
}

// Antworttext mit eingeschobenen Rückfragen und Schrittzeilen darstellen: Text, Block, Text … (während des Schreibens und danach gleich)
function renderAnswerInto(box, text, actions) {
  const entries = flowOf(actions, text);
  if (!entries.length) {
    if (box.dataset.split) { box.replaceChildren(); delete box.dataset.split; box._flow = null; }
    window.renderMarkdownInto(box, text);
    return;
  }
  const sig = (e) => (e.type === "question" ? `q:${e.at}:${e.a.question.length}` : `s:${e.at}`);
  const key = entries.map(sig).join(",");
  if (box.dataset.split !== key) {
    // Schrittzeilen, die schon da waren, bleiben bestehen (aufgeklappt bleibt aufgeklappt)
    const before = box._flow || { sigs: [], els: [], segs: [] };
    const els = entries.map((e, i) => (before.sigs[i] === sig(e) ? before.els[i] : e.type === "question" ? answeredCard(e.a) : actionsEl([])));
    const segs = entries.map((_, i) => before.segs[i] || node("div", "q-seg"));
    segs.push(before.segs[entries.length] || node("div", "q-seg"));
    box.replaceChildren(segs[0], ...entries.flatMap((_, i) => [els[i], segs[i + 1]]));
    box._flow = { sigs: entries.map(sig), els, segs };
    box.dataset.split = key;
  }
  const { els, segs } = box._flow;
  entries.forEach((e, i) => {
    if (e.type !== "steps") return;
    const state = e.items.map((a) => `${a.label}|${a.status}|${a.note}|${a.detail || ""}`).join("\n"); // nur neu zeichnen, wenn sich etwas geändert hat
    if (els[i].dataset.state !== state) { els[i].dataset.state = state; els[i].update(e.items); }
  });
  const cuts = [0, ...entries.map((e) => e.at), text.length];
  segs.forEach((seg, i) => {
    const piece = text.slice(cuts[i], cuts[i + 1]);
    seg.hidden = !piece.trim();
    window.renderMarkdownInto(seg, piece);
  });
}

const SEND_ERRORS = {
  409: tr("In diesem Chat läuft bereits eine Antwort."),
  413: tr("Die Dateien sind zusammen zu groß für eine Nachricht."),
  429: tr("Gerade zu viele Anfragen. Bitte kurz warten."),
  404: tr("Dieser Chat existiert nicht mehr."),
};

async function sendFailure(response) {
  if (response.status === 401) { window.location.assign("login"); return new Error("HTTP 401"); }
  let detail = "";
  if (response.status === 422 || response.status === 404) {
    try { const body = await response.json(); if (typeof body.detail === "string") detail = body.detail; } catch { /* kein Text */ }
  }
  return new Error(detail || SEND_ERRORS[response.status] || tr("Fehler {0}", response.status));
}

// Nach dem Strom: Ansicht abschließen (oder, wenn man den Chat inzwischen verlassen hat, nur die Liste auffrischen).
async function settleRun(run, bubble, out, view = {}) {
  const chatId = run.chatId;
  run.busy?.stop();
  closeRun(run);
  bubble.classList.remove("pending");
  if (run.detached) {
    if (out.failure && !out.answer) toast(out.failure.message);
    await loadAll().catch(() => {});
    return;
  }
  const thread = $("thread");
  if (out.lost) {
    // Verbindung weg, Antwort läuft auf dem Server weiter: neu anhängen (der Text wird von vorn nachgeliefert).
    bubble.remove();
    const attempts = (view.attempts || 0) + 1;
    if (attempts <= 6) setTimeout(() => { if (state.activeId === chatId) attachRun(chatId, attempts).catch(() => {}); }, 1500);
    return;
  }
  const finished = out.answer ? messageEl("assistant", out.answer, [], out.actions) : null;
  if (finished) bubble.replaceWith(finished);
  else bubble.remove();
  markLastAnswer();
  if (view.regenerate && out.answer && state.activeId === chatId) {
    // Neu erzeugt: der Server kennt jetzt mehrere Fassungen, die Ansicht zeigt dann ``‹ 2/3 ›``
    try { renderMessages(await api(`api/chats/${encodeURIComponent(chatId)}/messages`)); } catch { /* die Antwort steht auch so da */ }
  }
  if (out.failure) {
    if (!out.answer) {
      // Nichts gespeichert: Frage samt Dateien zurück ins Eingabefeld.
      const input = $("input");
      if (view.userEl) {
        view.userEl.remove();
        input.value = view.text;
        if (state.files.length === 0 && view.sentFiles) { state.files = view.sentFiles; renderTray(); }
        if (view.quote && !state.quote) setQuote(view.quote);
      } else {
        try { renderMessages(await api(`api/chats/${encodeURIComponent(chatId)}/messages`)); } catch { /* bleibt */ }
        if (!input.value && out.failure.text) input.value = out.failure.text;
      }
      autosize();
    }
    if (out.failure.message) thread.append(node("div", "msg error", out.failure.message));
    else if (out.failure.stopped) toast(tr("Antwort abgebrochen. Deine Nachricht steht wieder im Eingabefeld."));
  }
  // Nur die zuletzt gesendeten Dateien bleiben im Browser-Speicher (zum erneuten Anhängen), nie auf dem Server.
  if (view.sentFiles) {
    releaseRecent();
    const reusable = view.sentFiles.filter((f) => !f.pasted); // eingefügter Text bleibt im Chat, er muss nicht neu angehängt werden
    if (state.files !== view.sentFiles && out.answer && reusable.length) {
      state.recent = reusable;
      view.userEl?.querySelector(".msg-files")?.append(reattachButton(reusable));
    } else if (state.files !== view.sentFiles) {
      for (const f of view.sentFiles) f.blob = null;
    }
  }
  // Am Ende nicht nach unten zwingen: eine lange Antwort bleibt mit ihrem Anfang im Bild, wenn man sie von vorn liest.
  if (finished && !(out.failure && !follow.anchored)) followAnswer(finished);
  else if (!finished || follow.on) scrollDown(true);
  // Wird die Antwort gerade angesehen, gilt sie als gelesen; liegt das Fenster im Hintergrund, bleibt der Chat ungelesen.
  if (out.answer && !document.hidden && chatId !== state.incognitoId) await patchChat({ id: chatId }, { unread: false }).catch(() => {});
  await loadAll().catch(() => {});
  if (state.activeId === chatId) state.shownAt = state.chats.find((c) => c.id === chatId)?.updated_at ?? null;
  if (state.activeId === chatId) await stampMessages(chatId, !out.failure?.message);
  if (out.compacted && state.activeId === chatId) {
    // Trennlinie „ab hier zusammengefasst“ einblenden
    try { renderMessages(await api(`api/chats/${encodeURIComponent(chatId)}/messages`)); } catch { /* bleibt wie es ist */ }
  }
  if (out.title && state.activeId === chatId) setTitle(out.title);
  focusInput();
  if (out.answer && view.first && chatId !== state.incognitoId) refreshTitle(chatId);
}

// Wieder an eine laufende Antwort anhängen (Seite neu geladen oder in den Chat zurückgekehrt).
async function attachRun(chatId, attempts = 0) {
  if (state.streaming || state.activeId !== chatId) return;
  const run = openRun(chatId);
  let response;
  try {
    response = await fetch(`api/chats/${encodeURIComponent(chatId)}/run`, {
      credentials: "same-origin",
      signal: run.controller.signal,
      headers: { "X-Requested-With": "ki-chat" },
    });
  } catch {
    closeRun(run); // pollRunning versucht es wieder
    return;
  }
  if (response.status === 401) { window.location.assign("login"); return; }
  if (response.status !== 200) {
    closeRun(run);
    if (attempts > 0) await reloadActive(chatId); // vorhin noch laufend, jetzt fertig: gespeicherten Stand zeigen
    return;
  }
  run.accepted = true;
  const thread = $("thread");
  const first = !thread.querySelector(".msg.assistant");
  const bubble = node("div", "msg assistant pending");
  addBusy(run, bubble);
  thread.append(bubble);
  followReset();
  scrollDown(true);
  const out = await consume(response, run, bubble);
  await settleRun(run, bubble, out, { attempts, first });
}

async function reloadActive(chatId) {
  try {
    const messages = await api(`api/chats/${encodeURIComponent(chatId)}/messages`);
    if (state.activeId !== chatId || state.streaming) return;
    renderMessages(messages);
    await loadAll();
    state.shownAt = state.chats.find((c) => c.id === chatId)?.updated_at ?? null;
    scrollDown(true);
    if (!document.hidden && state.heldUnread !== chatId) await markRead(chatId);
  } catch { /* beim nächsten Auffrischen */ }
}

// ``edit`` = { id, text, el }: eine frühere Frage bearbeiten (el = ihre Ansicht); sie und alles danach wird ersetzt.
// ------------------------------------------------------- Auf einen Ausschnitt antworten (Zitat)

// Gleiches Muster wie quotes.py: Zitatblock („> “ je Zeile), Leerzeile, eigener Text.
const QUOTE_MAX = 2000;

function cleanQuote(text) {
  const lines = String(text || "").replace(/\r\n?/g, "\n").trim().split("\n").map((line) => line.replace(/\s+$/, ""));
  const out = [];
  for (const line of lines) {
    if (!line && out.length && !out[out.length - 1]) continue;
    out.push(line);
  }
  const joined = out.join("\n").trim();
  return joined.length > QUOTE_MAX ? `${joined.slice(0, QUOTE_MAX).trimEnd()}…` : joined;
}

function withQuote(quote, text) {
  const clean = cleanQuote(quote);
  if (!clean) return text;
  return `${clean.split("\n").map((line) => (line ? `> ${line}` : ">")).join("\n")}\n\n${text}`;
}

function splitQuote(content) {
  const lines = String(content).split("\n");
  let count = 0;
  while (count < lines.length && (lines[count].startsWith("> ") || lines[count] === ">")) count += 1;
  if (count === 0 || count >= lines.length || lines[count] !== "") return { quote: "", body: content };
  return { quote: lines.slice(0, count).map((l) => (l.startsWith("> ") ? l.slice(2) : "")).join("\n"), body: lines.slice(count + 1).join("\n").replace(/^\n+/, "") };
}

// Leiste über dem Eingabefeld: ↳, der Ausschnitt (zwei Zeilen) und „x“. Mit „x“ ist die Nachricht wieder eine gewöhnliche.
function setQuote(text) {
  state.quote = cleanQuote(text);
  const bar = $("quote-bar");
  bar.replaceChildren();
  bar.hidden = !state.quote;
  if (!state.quote) return;
  const label = node("span", "quote-text", state.quote);
  label.title = state.quote;
  bar.append(icon("quote"), label, actionButton(tr("Zitat entfernen"), "close", "quote-x", () => { setQuote(""); $("input").focus({ preventScroll: true }); }));
}

// Markierter Text in einer fertigen Antwort: kleiner Knopf „Antworten“ in der Nähe der Markierung.
function initQuotePicker() {
  const pop = node("button", "quote-pop");
  pop.type = "button";
  pop.hidden = true;
  pop.append(icon("reply"), node("span", "", tr("Antworten")));
  document.body.append(pop);
  let picked = "";
  let pointerDown = false;
  let timer = 0;

  const hide = () => { pop.hidden = true; picked = ""; };
  const hostOf = (n) => (n && (n.nodeType === 1 ? n : n.parentElement))?.closest(".msg.assistant:not(.pending), #artifact-panel .art-code, #artifact-panel .art-doc") || null;

  function update() {
    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || sel.rangeCount === 0) { hide(); return; }
    const range = sel.getRangeAt(0);
    const host = hostOf(range.startContainer);
    if (!host || host !== hostOf(range.endContainer) || !host.closest("#thread, #artifact-panel")) { hide(); return; }
    const text = cleanQuote(sel.toString());
    const rect = range.getBoundingClientRect();
    if (!text || (!rect.width && !rect.height)) { hide(); return; }
    picked = text;
    pop.hidden = false;
    const width = pop.offsetWidth;
    const touch = window.matchMedia("(hover: none)").matches;
    // Mit Maus über der Markierung, auf dem Touchscreen darunter (oben erscheint das Menü des Systems).
    let top = touch ? rect.bottom + 14 : rect.top - pop.offsetHeight - 8;
    if (top < 8) top = rect.bottom + 8;
    top = Math.min(top, window.innerHeight - pop.offsetHeight - 8);
    const left = Math.max(8, Math.min(rect.left + rect.width / 2 - width / 2, window.innerWidth - width - 8));
    pop.style.top = `${Math.round(top)}px`;
    pop.style.left = `${Math.round(left)}px`;
  }
  const later = (delay = 120) => { clearTimeout(timer); timer = setTimeout(update, delay); };

  document.addEventListener("selectionchange", () => { if (!pointerDown) later(); });
  document.addEventListener("pointerdown", (event) => { if (!pop.contains(event.target)) { pointerDown = true; hide(); } }, true);
  document.addEventListener("pointerup", () => { pointerDown = false; later(30); }, true);
  document.addEventListener("keyup", (event) => { if (event.key.startsWith("Arrow") || event.key === "Shift") later(30); });
  window.addEventListener("resize", hide);
  $("messages").addEventListener("scroll", () => { if (!pop.hidden) hide(); }, { passive: true });
  $("artifact-panel").addEventListener("scroll", () => { if (!pop.hidden) hide(); }, { passive: true, capture: true });
  // Mausdruck auf den Knopf darf die Markierung nicht aufheben.
  pop.addEventListener("pointerdown", (event) => event.preventDefault());
  pop.addEventListener("mousedown", (event) => event.preventDefault());
  pop.addEventListener("click", () => {
    const text = picked;
    hide();
    window.getSelection()?.removeAllRanges();
    if (!text) return;
    setQuote(text);
    $("input").focus({ preventScroll: true });
  });
}

async function sendMessage(edit = null, spoken = null) {
  if (state.streaming) { if (!edit && !spoken && !answerDirect()) stopAnswer(); return; }
  const input = $("input");
  const text = edit ? edit.text : spoken ? spoken.text : input.value.trim();
  // Ein Anhang allein genügt (wie bei Claude): die KI geht dann auf den Anhang ein.
  const hasFiles = edit ? (edit.pasted || []).length > 0 : !spoken && state.files.length > 0;
  if (!text && !hasFiles) return;

  if (!state.activeId) {
    try {
      const body = state.incognito ? { incognito: true } : state.newProject ? { project_id: state.newProject } : {};
      const chat = await api("api/chats", { method: "POST", body: JSON.stringify(body) });
      if (chat.project_id) { ui.projectsOpen = true; ui.openProjects.add(chat.project_id); saveUi(); }
      state.newProject = null;
      if (chat.kind === "incognito") state.incognitoId = chat.id;
      state.activeId = chat.id;
      rememberActive();
      if (state.draftKey) dropDraft(state.draftKey);
      state.draftKey = draftKeyNow();
      await loadAll();
      $("thread").replaceChildren();
    } catch {
      toast(tr("Der Chat konnte nicht angelegt werden."));
      return;
    }
  }
  const chatId = state.activeId;
  const thread = $("thread");
  const first = !edit && !thread.querySelector(".msg");
  thread.querySelector(".hello")?.remove();
  thread.classList.remove("empty");

  if (edit) {
    // Die alte Frage und alles danach verschwindet aus der Ansicht; der Server ersetzt es beim Annehmen.
    for (let n = edit.el; n;) { const next = n.nextElementSibling; n.remove(); n = next; }
  }
  const sentFiles = edit ? (edit.pasted || []).map(pastedFile) : spoken ? [] : state.files;
  const quote = edit ? (edit.quote || "") : spoken ? "" : state.quote;
  if (!edit && !spoken) { state.files = []; renderTray(); setQuote(""); }
  const userEl = messageEl("user", withQuote(quote, text), sentFiles);
  const bubble = node("div", "msg assistant pending");
  thread.append(userEl, bubble);
  followReset();
  scrollDown(true);

  if (!edit && !spoken) { input.value = ""; autosize(); stashDraft(); }
  const run = openRun(chatId);
  if (spoken?.onText) run.onText = spoken.onText; // Sprachgespräch: der Text geht schon beim Eintreffen zum Vorlesen
  addBusy(run, bubble);
  // Beim Bearbeiten holt ein Fehler ohne Antwort den alten Stand vom Server zurück (kein ``userEl`` in der Ansicht).
  const view = edit ? { text, sentFiles, first, regenerate: !!edit.regenerate } : { userEl, text, sentFiles, first, quote };

  let out;
  try {
    const files = await Promise.all(sentFiles.map(async (f) => ({ name: f.name, data: await toBase64(f.blob), ...(f.pasted ? { pasted: true } : {}) })));
    const response = await fetch(`api/chats/${encodeURIComponent(chatId)}/send`, {
      method: "POST",
      credentials: "same-origin",
      signal: run.controller.signal,
      headers: { "X-Requested-With": "ki-chat", "Content-Type": "application/json" },
      body: JSON.stringify({
        content: text, effort: state.effort, files,
        ...(quote ? { quote } : {}),
        ...(edit ? { edit_message_id: edit.id } : {}),
        ...(edit?.regenerate ? { regenerate: true } : {}),
        ...(spoken ? { voice: true } : {}),
        ...((state.me?.models?.length || 0) > 1 && validModel(state.model) ? { model: state.model } : {}),
        ...(state.me?.web && !state.web ? { web: false } : {}),
        ...(researchOn() ? { research: true } : {}),
        ...(state.style ? { style: state.style } : state.styleChanged ? { style: "" } : {}),
      }),
    });
    if (!response.ok) throw await sendFailure(response);
    run.accepted = true; // ab hier gehört die Antwort dem Server
    if (researchOn()) { state.research = false; $("toast").hidden = true; markTools(); refreshResearch().catch(() => {}); } // gilt nur für diese eine Nachricht
    loadAll().catch(() => {}); // Kreisel und Titel in der Liste sofort anzeigen
    if (run.detached) run.controller.abort(); // Chat wurde schon während des Hochladens verlassen
    out = await consume(response, run, bubble);
  } catch (err) {
    out = { answer: "", failure: null, title: null, compacted: false, ended: false };
    if (err.name !== "AbortError") out.failure = { message: err.message || tr("Die Verbindung wurde unterbrochen."), text: "" };
  }
  await settleRun(run, bubble, out, view);
  return out;
}

// -------------------------------------------------------------------- Start

// Aufwand und Modell stehen in einem Knopf unter dem Eingabefeld; das Menü dazu ist toolsMenu().
const EFFORTS = [["low", tr("Niedrig")], ["medium", tr("Mittel")], ["high", tr("Hoch")]];
const effortLabel = (value) => EFFORTS.find(([key]) => key === value)?.[1] || "";

// Hinweise des Add-ons (ablaufende Zugangsdaten, Datenbank). Weggeklickt gilt pro Browser-Sitzung.
function renderNotices(list, box = $("notices")) {
  let dismissed = [];
  try { dismissed = JSON.parse(sessionStorage.getItem("ki-notices") || "[]"); } catch { /* optional */ }
  box.replaceChildren();
  for (const notice of list || []) {
    if (dismissed.includes(notice.id)) continue;
    const row = node("div", `notice ${notice.level === "error" ? "error" : "warn"}`);
    row.setAttribute("role", "alert");
    if (box.id === "limit-notices") row.append(icon("info"));
    row.append(node("span", "notice-text", notice.text));
    if (notice.action) {
      const go = node("button", "notice-btn", notice.action.label);
      go.type = "button";
      go.addEventListener("click", notice.action.run);
      row.append(go);
    }
    row.append(actionButton(tr("Hinweis ausblenden"), "close", "", () => {
      dismissed.push(notice.id);
      try { sessionStorage.setItem("ki-notices", JSON.stringify(dismissed)); } catch { /* optional */ }
      renderNotices(list, box);
    }));
    box.append(row);
  }
  box.hidden = box.children.length === 0;
  syncDock();
}

// ------------------------------------------------- Nutzungslimit, Modell und Websuche

const LIMIT_NAMES = { five_hour: tr("Das Sitzungslimit (5 Stunden)"), seven_day: tr("Das Wochenlimit"), seven_day_opus: tr("Das Wochenlimit für Opus"), seven_day_sonnet: tr("Das Wochenlimit für Sonnet"), overage: tr("Die Zusatznutzung") };

// „um 17:30 Uhr“, „morgen um 08:00 Uhr“ oder „am Do., 29.10. um 08:00 Uhr“ (Ortszeit des Browsers)
function whenText(ts) {
  const d = new Date(ts * 1000);
  const now = new Date();
  const time = d.toLocaleTimeString(kiLocale, { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === now.toDateString()) return tr("um {0} Uhr", time);
  if (d.toDateString() === new Date(now.getTime() + 86400000).toDateString()) return tr("morgen um {0} Uhr", time);
  return tr("am {0} um {1} Uhr", d.toLocaleDateString(kiLocale, { weekday: "short", day: "numeric", month: "numeric" }), time);
}

function withReset(message, resetsAt) {
  return resetsAt ? `${message} ${tr("Es wird {0} zurückgesetzt.", whenText(resetsAt))}` : message;
}

function limitNotices(list) {
  return (list || []).map((l) => {
    const name = LIMIT_NAMES[l.type] || tr("Das Nutzungslimit");
    const pct = typeof l.utilization === "number" ? Math.round(l.utilization * 100) : null;
    const when = l.resets_at ? whenText(l.resets_at) : "";
    const reset = when ? ` ${tr("Es wird {0} zurückgesetzt.", when)}` : "";
    const text = l.status === "rejected"
      ? `${tr("{0} ist erreicht.", name)}${when ? reset : ` ${tr("Bitte später erneut versuchen.")}`}`
      : (pct !== null ? tr("{0} ist zu {1} % verbraucht.", name, pct) : tr("{0} ist fast erreicht.", name)) + reset;
    return { id: `limit-${l.type}-${l.status}-${l.resets_at || 0}`, level: l.status === "rejected" ? "error" : "warn", text };
  });
}

async function refreshLimits() {
  if (!state.me) return;
  // Das Limit gehört dem Claude-Abo: in einem ChatGPT-Chat ist es nicht von Belang
  if (usesOpenAI()) { renderNotices([], $("limit-notices")); return; }
  renderNotices(limitNotices(await api("api/limits")), $("limit-notices"));
}

// Modellwahl: "" = nichts gewählt (es gilt das Standardmodell der Person), "auto" = das in der App eingestellte Modell, sonst die Kennung.
const AUTO = "auto";
const validModel = (id) => id === AUTO || (!!id && !!state.me?.models?.some((m) => m.id === id));
const selectedModel = () => (validModel(state.model) ? state.model : (validModel(state.me?.user_model) && state.me.user_model) || AUTO);
const concreteModel = (selection) => (selection === AUTO ? state.me?.default_model || "" : selection);
const modelEntry = (id) => state.me?.models?.find((m) => m.id === id);
const modelProvider = (id) => modelEntry(id)?.provider || "claude";
const modelLabel = (id) => (id === AUTO ? tr("Auto") : modelEntry(id)?.label || id);
// Auto wählt je Nachricht zwischen diesen Modellen (leicht, normal, anspruchsvoll); nur eins = fest das eingestellte Modell
const autoChoices = () => state.me?.auto_models || [];
const autoDetail = () => (autoChoices().length > 1 ? tr("je nach Anfrage") : modelLabel(concreteModel(AUTO)));
const usesOpenAI = () => modelProvider(concreteModel(selectedModel())) === "openai";

function markTools() {
  const me = state.me;
  const hasModels = (me?.models?.length || 0) > 1;
  const btn = $("tools");
  const model = hasModels ? modelLabel(selectedModel()) : "";
  $("tools-name").textContent = model;
  $("tools-effort").textContent = researchOn() ? tr("Deep Research") : effortLabel(state.effort);
  btn.classList.toggle("research", researchOn());
  btn.classList.toggle("web-off", !!me?.web && !state.web);
  btn.classList.toggle("on-openai", hasModels && usesOpenAI());
  btn.title = hasModels && usesOpenAI() ? tr("Dieser Chat läuft mit ChatGPT: Nachrichten und Anhänge gehen an OpenAI.") : "";
  btn.setAttribute("aria-label", `${tr("Modell, Aufwand und Websuche")}: ${[model, effortLabel(state.effort)].filter(Boolean).join(", ")}`);
}

// Modell des geöffneten Chats (gemerkt auf dem Server); ein neuer Chat startet ohne eigene Wahl, es gilt dann das Standardmodell der Person.
function useChatModel(chat) {
  state.model = chat && validModel(chat.model) ? chat.model : "";
  state.style = chat?.style_id || "";
  state.styleChanged = false;
  markTools();
  refreshLimits().catch(() => {});
}

const MODEL_HINTS = { sonnet: tr("Am effizientesten für einfachere Aufgaben"), opus: tr("Für komplexe Arbeit und alltägliche Aufgaben"), haiku: tr("Am schnellsten für schnelle Antworten") };
const modelHint = (id) => {
  if (id === AUTO) return autoChoices().length > 1 ? tr("Wählt je Nachricht das passende Modell ({0})", autoChoices().join(", ")) : tr("Das in der App eingestellte Modell ({0})", modelLabel(concreteModel(AUTO)));
  if (modelProvider(id) === "openai") return "";
  return MODEL_HINTS[Object.keys(MODEL_HINTS).find((family) => id.includes(family))] || "";
};

// Reihenfolge im Menü: Auto, die Claude-Modelle, danach ChatGPT.
function modelGroups() {
  const models = state.me?.models || [];
  return [models.filter((m) => m.provider !== "openai"), models.filter((m) => m.provider === "openai")];
}

// Handy: Fenster „Modell auswählen“ wie in Claude (Modelle mit Kurzbeschreibung, „Aufwand“ als zweite Seite, Websuche).
async function phoneToolsMenu() {
  const me = state.me;
  const models = me.models || [];
  const current = selectedModel();
  const button = $("tools");
  button.setAttribute("aria-expanded", "true");
  let choice;
  try {
    choice = await openSheet({
      title: tr("Modell auswählen"),
      plain: true,
      panel: (body) => {
        const row = (cls, ...children) => {
          const b = node("button", cls);
          b.type = "button";
          b.append(...children);
          return b;
        };
        const pick = (value) => () => closeSheet(value);
        const main = () => {
          $("sheet-title").textContent = models.length > 1 ? tr("Modell auswählen") : tr("Modell, Aufwand und Websuche");
          body.replaceChildren();
          if (models.length > 1) {
            const [claude, openai] = modelGroups();
            const makeCard = (list, heading) => {
              const card = node("div", "mm-card");
              for (const m of list) {
                const text = node("span", "mm-text");
                text.append(node("span", "mm-name", modelLabel(m.id)));
                if (modelHint(m.id)) text.append(node("span", "mm-hint", modelHint(m.id)));
                const r = row("mm-row", text, ...(m.id === current ? [icon("check")] : []));
                r.addEventListener("click", pick(`model:${m.id}`));
                card.append(r);
              }
              if (heading) body.append(node("div", "mm-head", heading));
              body.append(card);
            };
            makeCard([{ id: AUTO }, ...claude]);
            if (openai.length) {
              makeCard(openai, tr("ChatGPT (OpenAI)"));
              body.append(node("div", "mm-note", tr("ChatGPT von OpenAI: Der Chat geht an OpenAI")));
            }
          }
          const effort = row("mm-link", node("span", "mm-name", tr("Aufwand")), node("span", "mm-detail", effortLabel(state.effort)), icon("chevron"));
          effort.addEventListener("click", effortPage);
          body.append(effort);
          const styleRow = row("mm-link", node("span", "mm-name", tr("Stil")), node("span", "mm-detail", styleLabel(state.style)), icon("chevron"));
          styleRow.addEventListener("click", stylePage);
          body.append(styleRow);
          if (me.web) {
            const sw = node("span", "pop-switch" + (state.web ? " on" : ""));
            sw.setAttribute("aria-hidden", "true");
            const web = row("mm-link", node("span", "mm-name", tr("Websuche")), sw);
            web.setAttribute("role", "menuitemcheckbox");
            web.setAttribute("aria-checked", String(state.web));
            web.addEventListener("click", pick("web"));
            body.append(web);
          }
          if (researchAvailable()) {
            const rs = node("span", "pop-switch" + (state.research ? " on" : ""));
            rs.setAttribute("aria-hidden", "true");
            const research = row("mm-link", node("span", "mm-name", tr("Deep Research")), rs);
            research.setAttribute("role", "menuitemcheckbox");
            research.setAttribute("aria-checked", String(state.research));
            research.addEventListener("click", pick("research"));
            body.append(research);
          }
        };
        const stylePage = async () => {
          await loadStyles();
          $("sheet-title").textContent = tr("Stil");
          body.replaceChildren();
          const back = row("mm-back", icon("chevron"), node("span", "", tr("Zurück")));
          back.addEventListener("click", main);
          const card = node("div", "mm-card");
          for (const entry of styleMenuEntries()) {
            if (entry.divider) continue;
            const r = row("mm-row", node("span", "mm-text mm-name", entry.label), ...(entry.active ? [icon("check")] : []));
            r.addEventListener("click", pick(entry.value));
            card.append(r);
          }
          body.append(back, card);
        };
        const effortPage = () => {
          $("sheet-title").textContent = tr("Aufwand");
          body.replaceChildren();
          const back = row("mm-back", icon("chevron"), node("span", "", tr("Zurück")));
          back.addEventListener("click", main);
          const card = node("div", "mm-card");
          for (const [value, label] of EFFORTS) {
            const r = row("mm-row", node("span", "mm-text", label), ...(value === state.effort ? [icon("check")] : []));
            r.firstChild.className = "mm-text mm-name";
            r.addEventListener("click", pick(`effort:${value}`));
            card.append(r);
          }
          body.append(back, card);
        };
        main();
      },
    });
  } finally {
    button.setAttribute("aria-expanded", "false");
  }
  return choice;
}

// Menü am Knopf unter dem Eingabefeld wie in Claude: gewähltes Modell, „Aufwand“ und „Weitere Modelle“ als Untermenüs, Websuche.
// Auf dem Handy dieselben Punkte als flache Liste.
async function toolsMenu() {
  const me = state.me;
  const models = me.models || [];
  const current = selectedModel();
  const several = models.length > 1;
  let choice;
  if (!wideScreen()) {
    choice = await phoneToolsMenu();
  } else {
    const entries = [];
    const modelEntryFor = (id) => ({ value: `model:${id}`, label: modelLabel(id), detail: id === AUTO ? autoDetail() : modelProvider(id) === "openai" ? "OpenAI" : "" });
    if (several) entries.push({ ...modelEntryFor(current), active: true });
    entries.push({ label: tr("Aufwand"), detail: effortLabel(state.effort), submenu: EFFORTS.map(([value, label]) => ({ value: `effort:${value}`, label, active: value === state.effort })) });
    if (several) {
      const [claude, openai] = modelGroups();
      const others = [{ id: AUTO }, ...claude].filter((m) => m.id !== current).map((m) => modelEntryFor(m.id));
      const gpt = openai.filter((m) => m.id !== current).map((m) => modelEntryFor(m.id));
      entries.push({ label: tr("Weitere Modelle"), submenu: [...others, ...(gpt.length ? [{ divider: true }, ...gpt] : [])] });
    }
    await loadStyles();
    entries.push({ label: tr("Stil"), detail: styleLabel(state.style), submenu: styleMenuEntries() });
    if (me.web) {
      entries.push({ divider: true });
      entries.push({ value: "web", icon: "globe", label: tr("Websuche"), active: state.web, toggle: state.web });
    }
    if (researchAvailable()) {
      if (!me.web) entries.push({ divider: true });
      entries.push({ value: "research", icon: "search", label: tr("Deep Research"), active: state.research, toggle: state.research });
    }
    const button = $("tools");
    button.setAttribute("aria-expanded", "true");
    try {
      choice = await openPopover(button, entries, {});
    } finally {
      button.setAttribute("aria-expanded", "false");
    }
  }
  if (typeof choice === "string" && choice.startsWith("model:")) {
    const before = concreteModel(selectedModel());
    state.model = choice.slice(6);
    const after = concreteModel(selectedModel());
    if (before !== after && $("messages").querySelector(".msg-group")) {
      // Wechsel mitten im Chat: der Verlauf (nur der Text) geht mit, deshalb sagen, wohin er jetzt geht
      const name = modelLabel(after);
      toast(modelProvider(after) === modelProvider(before)
        ? tr("Ab der nächsten Nachricht antwortet {0}. Der bisherige Verlauf bleibt erhalten.", name)
        : modelProvider(after) === "openai"
          ? tr("Ab der nächsten Nachricht antwortet {0}. Der bisherige Verlauf dieses Chats geht dann auch an OpenAI.", name)
          : tr("Ab der nächsten Nachricht antwortet {0}. Der bisherige Verlauf dieses Chats geht dann an Claude.", name));
    } else if (usesOpenAI()) toast(tr("Dieser Chat läuft mit ChatGPT: Nachrichten und Anhänge gehen an OpenAI, nicht an Claude."));
    refreshLimits().catch(() => {});
  } else if (typeof choice === "string" && choice.startsWith("effort:")) {
    state.effort = choice.slice(7);
    try { localStorage.setItem("ki-effort", state.effort); } catch { /* optional */ }
  } else if (typeof choice === "string" && choice.startsWith("style:")) {
    chooseStyle(choice.slice(6));
  } else if (choice === "web") {
    state.web = !state.web;
    try { localStorage.setItem("ki-web", state.web ? "on" : "off"); } catch { /* optional */ }
    toast(state.web ? tr("Websuche ist an.") : tr("Websuche ist aus."));
    if (!state.web) state.research = false;
  } else if (choice === "research") {
    await toggleResearch();
  }
  markTools();
}

// Deep Research: mehrstufige Recherche mit Quellenbericht. Gilt nur für die nächste Nachricht und braucht die Websuche.
const researchAvailable = () => !!state.me?.research && !!state.me?.web && state.web;
const researchOn = () => state.research && researchAvailable();

async function refreshResearch() {
  try { state.me.research = await api("api/research"); } catch { /* Stand bleibt */ }
}

async function toggleResearch() {
  if (state.research) { state.research = false; toast(tr("Deep Research ist aus.")); return; }
  await refreshResearch();
  const info = state.me?.research;
  if (!info) return;
  if (info.left <= 0) { toast(tr("Das Tageslimit für Deep Research ist erreicht. Morgen geht es wieder.")); return; }
  state.research = true;
  toast(tr("Deep Research ist an, nur für die nächste Nachricht. Heute noch {0} von {1} Läufen.", info.left, info.limit));
}

// Seitenleiste einklappen: nur im Web am Computer. In Home Assistant gibt es schon die Seitenleiste von HA.
function initSideToggle() {
  if (!isWeb()) return;
  const apply = (collapsed) => {
    $("app").classList.toggle("collapsed", collapsed);
    $("side-toggle").setAttribute("aria-expanded", String(!collapsed));
  };
  let stored = null;
  try { stored = localStorage.getItem("ki-side"); } catch { /* optional */ }
  apply(stored === "closed");
  $("side-toggle").addEventListener("click", () => {
    const collapsed = !$("app").classList.contains("collapsed");
    apply(collapsed);
    try { localStorage.setItem("ki-side", collapsed ? "closed" : "open"); } catch { /* optional */ }
  });
}


// ------------------------------------------------------------------ Geplant
// Aufgaben, die die KI zu festen Zeiten ohne Rückfragen erledigt. Das Ergebnis steht danach als neuer Chat in der Liste.

const FREQS = [["daily", tr("Täglich")], ["weekdays", tr("Montag bis Freitag")], ["weekly", tr("Wöchentlich")], ["monthly", tr("Monatlich")], ["once", tr("Einmalig")]];
const WEEKDAY_SHORT = [tr("Mo"), tr("Di"), tr("Mi"), tr("Do"), tr("Fr"), tr("Sa"), tr("So")];
const WEEKDAY_LONG = [tr("Montag"), tr("Dienstag"), tr("Mittwoch"), tr("Donnerstag"), tr("Freitag"), tr("Samstag"), tr("Sonntag")];
const NOTIFY_TEXT = { chat: tr("Nur im Chat"), ha: tr("Meldung in Home Assistant"), phone: tr("Aufs Handy") };

// In der Projektansicht steht das Eingabefeld oben auf der Seite, sonst am unteren Rand des Chats.
let composerHome = null;
function dockComposer(into) {
  const composer = $("composer");
  composerHome ||= composer.parentElement;
  if (into) into.prepend(composer);
  else if (composer.parentElement !== composerHome) composerHome.append(composer);
}

// Senden: In der Projektansicht beginnt das einen neuen Chat im Projekt (Text, Anhänge und Modellwahl bleiben erhalten).
async function submitComposer() {
  if (state.view !== "project") return sendMessage();
  const id = state.projectId;
  const input = $("input");
  const { files, model, style, styleChanged } = state;
  const text = input.value;
  if (!id || (!text.trim() && !files.length)) return;
  startNew(id);
  Object.assign(state, { files, model, style, styleChanged });
  markTools();
  renderTray();
  input.value = text;
  autosize();
  stashDraft();
  return sendMessage();
}

function setView(view) {
  state.view = view;
  document.documentElement.dataset.view = view;
  $("messages").hidden = view !== "chat";
  $("composer").hidden = view !== "chat" && view !== "project";
  if (view !== "project") dockComposer(null);
  $("schedules").hidden = view !== "schedules";
  $("skills").hidden = view !== "skills";
  $("servers").hidden = view !== "servers";
  $("house").hidden = view !== "house";
  if (view !== "servers" && typeof srvStop === "function") srvStop();
  $("allchats").hidden = view !== "allchats";
  $("project").hidden = view !== "project";
  $("settings").hidden = view !== "settings";
  rememberView(view);
  syncIncognito();
  syncPresence();
  if (view !== "settings") { settingsStop(); settingsStop = () => {}; }
  $("nav-schedules").classList.toggle("active", view === "schedules");
  $("nav-skills").classList.toggle("active", view === "skills");
  $("nav-servers").classList.toggle("active", view === "servers");
  $("nav-house").classList.toggle("active", view === "house");
}

function stampText(ts) {
  const d = new Date(ts * 1000);
  const day = d.toDateString() === new Date().toDateString() ? tr("heute") : d.toLocaleDateString(kiLocale, { weekday: "short", day: "numeric", month: "numeric" });
  return tr("{0}, {1} Uhr", day, d.toLocaleTimeString(kiLocale, { hour: "2-digit", minute: "2-digit" }));
}

async function loadSchedules() {
  if (!state.me?.schedules) return;
  try { state.schedules = await api("api/schedules"); } catch (err) { if (state.view === "schedules") toast(errorText(err, tr("Die Aufgaben sind gerade nicht erreichbar."))); return; }
  if (state.view === "schedules") renderSchedules();
}

async function openSchedules() {
  setView("schedules");
  detachRun();
  releaseRecent();
  state.activeId = null;
  rememberActive();
  state.newProject = null;
  state.heldUnread = null;
  renderSide();
  closeMenu();
  setTitle(tr("Geplant"));
  renderSchedules();
  await loadSchedules();
  $("schedules").scrollTop = 0;
}

function scheduleStatus(task) {
  const lines = [];
  if (task.running) lines.push([tr("Läuft gerade …"), "run"]);
  else if (!task.enabled) lines.push([task.freq === "once" && task.runs > 0 ? tr("Abgeschlossen") : tr("Pausiert"), "off"]);
  else if (task.next_run) lines.push([tr("Nächster Lauf: {0}", stampText(task.next_run)), ""]);
  if (task.last_run) {
    const text = { ok: tr("Zuletzt gelaufen"), skipped: tr("Zuletzt übersprungen"), error: tr("Zuletzt fehlgeschlagen"), cancelled: tr("Zuletzt abgebrochen") }[task.last_status] || tr("Zuletzt");
    lines.push([`${text}: ${stampText(task.last_run)}`, task.last_status === "error" ? "bad" : ""]);
    if (task.last_note && task.last_status !== "ok") lines.push([task.last_note, task.last_status === "error" ? "bad" : ""]);
    else if (task.last_note) lines.push([task.last_note, "bad"]);
  }
  return lines;
}

function scheduleCard(task) {
  const card = node("article", "sched-card" + (task.enabled ? "" : " paused"));
  const head = node("div", "sched-head");
  const text = node("div", "sched-text");
  text.append(node("h3", "", task.name), node("p", "sched-when", task.summary));
  const toggle = node("button", "sched-switch");
  toggle.type = "button";
  toggle.setAttribute("role", "switch");
  toggle.setAttribute("aria-checked", String(task.enabled));
  toggle.setAttribute("aria-label", task.enabled ? tr("{0} pausieren", task.name) : tr("{0} fortsetzen", task.name));
  toggle.title = task.enabled ? tr("Pausieren") : tr("Fortsetzen");
  toggle.append(node("span", "knob"));
  toggle.addEventListener("click", () => toggleSchedule(task));
  head.append(text, toggle);
  card.append(head);
  card.append(node("p", "sched-prompt", task.prompt));
  const info = node("div", "sched-info");
  for (const [line, tone] of scheduleStatus(task)) info.append(node("p", "sched-line" + (tone ? ` ${tone}` : ""), line));
  card.append(info);
  const foot = node("div", "sched-foot");
  if (task.last_chat_id) {
    const open = node("button", "pill ghost", tr("Ergebnis ansehen"));
    open.type = "button";
    open.addEventListener("click", () => selectChat(task.last_chat_id));
    foot.append(open);
  }
  const run = node("button", "pill ghost");
  run.type = "button";
  run.append(icon("play"), node("span", "", tr("Jetzt ausführen")));
  run.disabled = task.running;
  run.addEventListener("click", () => runSchedule(task, run));
  foot.append(run);
  foot.append(actionButton(tr("Weitere Aktionen"), "more", "sched-more", (button) => scheduleMenu(task, button)));
  card.append(foot);
  return card;
}

function renderSchedules() {
  const wrap = $("sched-wrap");
  wrap.replaceChildren();
  const head = node("div", "sched-top");
  const heading = node("div", "");
  heading.append(node("h2", "", tr("Geplant")), node("p", "sched-intro", tr("Die KI erledigt Aufgaben zu festen Zeiten, auch wenn du nicht da bist. Das Ergebnis steht danach als neuer Chat in der Liste.")));
  const add = node("button", "pill primary");
  add.type = "button";
  add.append(icon("plus"), node("span", "", tr("Neue Aufgabe")));
  add.addEventListener("click", () => editSchedule(null));
  head.append(heading, add);
  wrap.append(head);
  if (!state.schedules.length) {
    const empty = node("div", "sched-empty");
    empty.append(
      node("p", "", tr("Noch keine geplanten Aufgaben.")),
      node("p", "mem-hint", tr("Zum Beispiel: jeden Morgen um 7 Uhr eine Zusammenfassung, was im Haus offen oder auffällig ist, oder jeden Freitag eine Übersicht der neuen Issues in einem Repository.")),
    );
    wrap.append(empty);
  } else {
    const list = node("div", "sched-list");
    for (const task of state.schedules) list.append(scheduleCard(task));
    wrap.append(list);
  }
  wrap.append(node("p", "sched-note", tr("Geplante Aufgaben dürfen lesen: Home Assistant (Zustände, Verlauf), GitHub, das Gedächtnis und das Web. Ändern oder schalten können sie nichts, und sie stellen keine Rückfragen. Sie verbrauchen wie jede Nachricht Kontingent deines Abos.")));
}

async function toggleSchedule(task) {
  try {
    await api(`api/schedules/${encodeURIComponent(task.id)}`, { method: "PATCH", body: JSON.stringify({ enabled: !task.enabled }) });
  } catch (err) { toast(errorText(err, tr("Das hat nicht geklappt."))); }
  await loadSchedules();
}

async function runSchedule(task, button) {
  button.disabled = true;
  try {
    const result = await api(`api/schedules/${encodeURIComponent(task.id)}/run`, { method: "POST" });
    await loadAll();
    await selectChat(result.chat_id);
  } catch (err) {
    toast(errorText(err, tr("Die Aufgabe konnte nicht gestartet werden.")));
    button.disabled = false;
    await loadSchedules();
  }
}

async function scheduleMenu(task, anchor) {
  const items = [
    { value: "edit", icon: "edit", label: tr("Bearbeiten"), key: "B" },
    { value: "toggle", icon: task.enabled ? "pause" : "play", label: task.enabled ? tr("Pausieren") : tr("Fortsetzen") },
    { divider: true },
    { value: "delete", icon: "trash", label: tr("Löschen"), danger: true, key: "D" },
  ];
  const choice = anchor && wideScreen()
    ? await openPopover(anchor, items)
    : await openSheet({ title: task.name, items: items.filter((e) => !e.divider) });
  if (choice === "edit") await editSchedule(task);
  else if (choice === "toggle") await toggleSchedule(task);
  else if (choice === "delete") {
    const ok = await openSheet({ title: tr("Aufgabe löschen?"), sub: tr("„{0}“ läuft danach nicht mehr. Die bisherigen Ergebnis-Chats bleiben erhalten.", task.name), ok: tr("Löschen"), danger: true });
    if (!ok) return;
    try { await api(`api/schedules/${encodeURIComponent(task.id)}`, { method: "DELETE" }); } catch (err) { toast(errorText(err, tr("Löschen hat nicht geklappt."))); }
    await loadSchedules();
  }
}

function field(label, input, hint = "", tag = "label") {
  const wrap = node(tag, "f-field");
  wrap.append(node("span", "f-label", label), input);
  if (hint) wrap.append(node("span", "f-hint", hint));
  return wrap;
}

function schedulePanel(task, hook) {
  return (body) => {
    const me = state.me;
    const form = node("form", "sched-form");
    form.autocomplete = "off";
    form.noValidate = true;
    const name = node("input", "field");
    name.maxLength = 60;
    name.value = task?.name || "";
    name.placeholder = tr("z. B. Morgenbericht");
    const prompt = node("textarea", "field area");
    prompt.rows = 5;
    prompt.maxLength = 4000;
    prompt.value = task?.prompt || "";
    prompt.placeholder = tr("z. B. Fasse zusammen, was gestern im Haus passiert ist, und nenne Auffälligkeiten (offene Fenster, Geräte, die lange an sind).");
    const freq = node("select", "field");
    for (const [value, label] of FREQS) freq.append(new Option(label, value));
    freq.value = task?.freq || "daily";
    const time = node("input", "field");
    time.type = "time";
    time.value = task?.at || "07:30";
    time.required = true;
    const days = new Set(task?.freq === "weekly" ? task.days.split(",").filter(Boolean).map(Number) : [0]);
    const chips = node("div", "f-chips");
    chips.setAttribute("role", "group");
    chips.setAttribute("aria-label", tr("Wochentage"));
    WEEKDAY_SHORT.forEach((short, index) => {
      const chip = node("button", "f-chip", short);
      chip.type = "button";
      chip.title = WEEKDAY_LONG[index];
      chip.setAttribute("aria-label", WEEKDAY_LONG[index]);
      chip.setAttribute("aria-pressed", String(days.has(index)));
      chip.addEventListener("click", () => {
        if (days.has(index)) days.delete(index); else days.add(index);
        chip.setAttribute("aria-pressed", String(days.has(index)));
      });
      chips.append(chip);
    });
    const monthDay = node("input", "field");
    monthDay.type = "number";
    monthDay.min = "1";
    monthDay.max = "31";
    monthDay.value = task?.freq === "monthly" ? task.days : "1";
    const date = node("input", "field");
    date.type = "date";
    const tomorrow = new Date(Date.now() + 86400000);
    date.min = new Date().toLocaleDateString("sv-SE");
    date.value = task?.freq === "once" ? task.days : tomorrow.toLocaleDateString("sv-SE");
    const weekRow = field(tr("Wochentage"), chips, "", "div");
    const monthRow = field(tr("Tag im Monat"), monthDay, tr("Der 31. gilt in kürzeren Monaten am letzten Tag."));
    const dateRow = field(tr("Datum"), date);
    const syncFreq = () => {
      weekRow.hidden = freq.value !== "weekly";
      monthRow.hidden = freq.value !== "monthly";
      dateRow.hidden = freq.value !== "once";
    };
    freq.addEventListener("change", syncFreq);
    syncFreq();

    const parts = [field(tr("Name"), name), field(tr("Was soll die KI tun?"), prompt, tr("Schreib es so, dass es ohne Rückfrage geht: Die KI kann während des Laufs nichts nachfragen.")),
      node("div", "f-row")];
    parts[2].append(field(tr("Wie oft"), freq), field(tr("Uhrzeit"), time));
    parts.push(weekRow, monthRow, dateRow);

    const model = node("select", "field");
    const models = me.models || [];
    if (models.length > 1) {
      models.forEach((m, i) => model.append(new Option(i === 0 ? tr("{0} (Standard)", m.label) : m.label, i === 0 ? "" : m.id)));
      model.value = validModel(task?.model) ? task.model : "";
      parts.push(field(tr("Modell"), model));
    }
    const web = node("input");
    web.type = "checkbox";
    web.checked = task ? task.web : true;
    if (me.web) {
      const row = node("label", "f-check");
      row.append(web, node("span", "", tr("Darf im Web recherchieren")));
      parts.push(row);
    }
    const notify = node("select", "field");
    notify.append(new Option(tr("Nur im Chat (mit Punkt für „ungelesen“)"), "chat"));
    if (me.notify_ha) notify.append(new Option(tr("Zusätzlich Meldung in Home Assistant"), "ha"));
    if (me.notify_phone) notify.append(new Option(tr("Zusätzlich aufs Handy"), "phone"));
    notify.value = [...notify.options].some((o) => o.value === task?.notify) ? task.notify : (me.notify_phone ? "phone" : "chat");
    parts.push(field(tr("Benachrichtigung"), notify));

    const error = node("p", "f-error");
    error.setAttribute("role", "alert");
    error.hidden = true;
    form.append(...parts, error);
    const fail = (text) => { error.textContent = text; error.hidden = false; return false; };
    hook.submit = async () => {
      error.hidden = true;
      if (!name.value.trim() || !prompt.value.trim()) return fail(tr("Bitte Name und Auftrag ausfüllen."));
      if (!time.value) return fail(tr("Bitte eine Uhrzeit angeben."));
      const payload = {
        name: name.value, prompt: prompt.value, freq: freq.value, at: time.value,
        days: freq.value === "weekly" ? [...days].sort().join(",") : freq.value === "monthly" ? monthDay.value : freq.value === "once" ? date.value : "",
        model: models.length > 1 ? model.value : "", web: me.web ? web.checked : true, notify: notify.value,
      };
      try {
        const path = task ? `api/schedules/${encodeURIComponent(task.id)}` : "api/schedules";
        await api(path, { method: task ? "PATCH" : "POST", body: JSON.stringify(payload) });
      } catch (err) {
        return fail(errorText(err, tr("Speichern hat nicht geklappt.")));
      }
      toast(task ? tr("Gespeichert.") : tr("Aufgabe angelegt."));
      loadSchedules().catch(() => {});
      return true;
    };
    form.addEventListener("submit", (event) => { event.preventDefault(); $("sheet-ok").click(); });
    body.replaceChildren(form);
  };
}

async function editSchedule(task) {
  const hook = { submit: async () => false };
  await openSheet({
    title: task ? tr("Aufgabe bearbeiten") : tr("Neue geplante Aufgabe"), ok: task ? tr("Speichern") : tr("Anlegen"),
    panel: schedulePanel(task, hook), onOk: () => hook.submit(),
  });
}

// ------------------------------------------------- Suche, Export, Meine Daten

// Datei vom Server holen (mit Schutz-Header) und speichern; der Dateiname kommt vom Server, sonst ``fallback``.
async function downloadFrom(path, fallback) {
  const response = await fetch(path, { credentials: "same-origin", headers: { "X-Requested-With": "ki-chat" } });
  if (response.status === 401) { window.location.assign("login"); throw new Error("HTTP 401"); }
  if (!response.ok) {
    const error = new Error(`HTTP ${response.status}`);
    try { error.detail = (await response.json()).detail; } catch { /* keine Meldung */ }
    throw error;
  }
  let name = fallback;
  const match = /filename\*=UTF-8''([^;]+)/i.exec(response.headers.get("content-disposition") || "");
  if (match) { try { name = decodeURIComponent(match[1]); } catch { /* Ersatzname */ } }
  const blob = await response.blob();
  return saveFile(name, blob, blob.type || "application/octet-stream");
}

async function exportChat(chat) {
  try {
    if (await downloadFrom(`api/chats/${encodeURIComponent(chat.id)}/export`, "Chat.md")) toast(tr("Chat als Markdown gespeichert."));
  } catch (err) {
    toast(errorText(err, tr("Der Export hat nicht geklappt.")));
  }
}

// ------------------------------------------------- Chats teilen

const canShare = () => !!state.me?.sharing && state.me.sharing !== "off";

// Teilen-Fenster (nach dem Vorbild von Claude): „Wer hat Zugriff“ mit zwei Wegen zu teilen (Link nur für Personen dieser Instanz, Link für jede Person),
// darunter Link, Gültigkeit und Abrufe, die Besitzerzeile und unten „Link kopieren“ mit Zahnrad und „Teilen beenden“. Geteilt wird immer ein Stand
// von jetzt; spätere Nachrichten erscheinen erst nach „Stand aktualisieren“. Anhänge und Gedächtnis-Hinweise werden nie mitgeteilt.
async function shareChat(chat) {
  await openSheet({
    title: tr("Chat teilen"), sub: tr("Nur die bisherigen Nachrichten werden geteilt"), plain: true,
    panel: (body) => { body.classList.add("share-panel"); drawSharePanel(body, chat).catch(() => { body.textContent = tr("Das hat nicht geklappt."); }); },
  });
  $("sheet-panel").classList.remove("share-panel");
  await loadAll().catch(() => {});  // Symbol in der Chatliste
}

// Das Teilen-Fenster gilt für Chats und für Artefakte; nur Wege und Texte unterscheiden sich.
function shareTexts(kind) {
  if (kind === "artifact") {
    return {
      instance: tr("Wer den Link öffnet, findet das Artefakt unter „Geteilt“. Er oder sie kann den Code lesen und kopieren."),
      public: tr("Lesen ohne Anmeldung, nur der Code. Der Link ist lang und lässt sich nicht erraten. Leite ihn nur an Menschen weiter, denen du das Artefakt zeigen willst."),
      private: tr("Niemand sonst sieht dieses Artefakt. Wähle oben, wie du es teilen willst."),
      note: tr("Wer Zugriff hat, sieht den Code so, wie er jetzt ist, und nie eine ausgeführte Seite. Teile keine persönlichen Informationen oder Inhalte Dritter ohne Erlaubnis."),
      done: tr("Artefakt geteilt."),
    };
  }
  return {
    instance: tr("Wer den Link öffnet, findet den Chat unter „Geteilt“. Er oder sie kann ihn lesen und als eigene Kopie weiterführen."),
    public: tr("Lesen ohne Anmeldung. Der Link ist lang und lässt sich nicht erraten. Leite ihn nur an Menschen weiter, denen du den Chat zeigen willst."),
    private: tr("Niemand sonst sieht diesen Chat. Wähle oben, wie du ihn teilen willst."),
    note: tr("Wer Zugriff hat, sieht den Chat so, wie er jetzt ist. Teile keine persönlichen Informationen oder Inhalte Dritter ohne Erlaubnis."),
    done: tr("Chat geteilt."),
  };
}

function shareLevels(data, kind = "chat") {
  const texts = shareTexts(kind);
  const linkReady = data.sharing === "public" && data.public_available;
  return [
    { value: "instance", icon: "users", label: tr("Personen dieser Instanz mit Link"), hint: texts.instance },
    {
      value: "public", icon: "link", label: tr("Jede Person mit dem Link"), disabled: !linkReady,
      hint: linkReady
        ? texts.public
        : data.sharing !== "public"
          ? tr("Nicht freigeschaltet: Der Admin muss in den Einstellungen bei „Chats teilen“ den Wert „public“ wählen.")
          : tr("Dafür ist der Domain-Zugang nötig, und der ist nicht eingerichtet."),
    },
  ];
}

const shareLinkOf = (row) => row.url || `${location.origin}${location.pathname}?share=${row.token}`;

async function drawSharePanel(body, chat, view = { open: false }, kind = "chat") {
  const base = kind === "artifact" ? `api/artifacts/${encodeURIComponent(chat.id)}/share` : `api/chats/${encodeURIComponent(chat.id)}/share`;
  const texts = shareTexts(kind);
  const load = async () => render(await api(base));
  const post = (payload, path = "") => api(`${base}${path}`, { method: "POST", body: JSON.stringify(payload) });
  const del = (mode) => api(`${base}/${mode}`, { method: "DELETE" });
  const run = async (action, success) => {
    try { await action(); if (success) toast(success); } catch (err) { toast(errorText(err, tr("Das hat nicht geklappt."))); }
    await load();
  };
  const expiryLabel = (iso) => {
    if (!iso) return tr("Unbegrenzt");
    const days = Math.max(1, Math.round((new Date(iso).getTime() - Date.now()) / 86400000));
    return days <= 7 ? tr("7 Tage") : tr("30 Tage");
  };
  async function pickExpiry(anchor, data) {
    const row = data.public || data.instance;
    const mark = (n) => (n === 0 ? !row.expires_at : !!row.expires_at && expiryLabel(row.expires_at) === (n === 7 ? tr("7 Tage") : tr("30 Tage")));
    const choice = await openPopover(anchor, [
      { heading: tr("Link gültig") },
      { value: "exp:7", label: tr("7 Tage ab jetzt"), active: mark(7) },
      { value: "exp:30", label: tr("30 Tage ab jetzt"), active: mark(30) },
      { value: "exp:0", label: tr("Unbegrenzt"), active: mark(0) },
    ]);
    if (typeof choice === "string" && choice.startsWith("exp:")) await run(() => post({ mode: row.mode, expires_days: Number(choice.slice(4)) }), tr("Gültigkeit geändert."));
  }

  function render(data) {
    const shared = data.public || data.instance || null;
    const level = data.public ? "public" : data.instance ? "instance" : "private";
    const levels = shareLevels(data, kind);
    const current = levels.find((l) => l.value === level);
    const choose = async (next) => {
      view.open = false;
      if (next === level) { render(data); return; }
      await run(async () => {
        if (next === "instance") { await post({ mode: "instance" }); if (data.public) await del("public"); }
        else { await post({ mode: "public", expires_days: 30 }); if (data.instance) await del("instance"); }
      }, texts.done);
    };

    const scroll = node("div", "share-scroll");
    const nodes = [node("p", "share-h", tr("Wer hat Zugriff"))];
    const access = node("button", "share-access");
    access.type = "button";
    access.setAttribute("aria-expanded", String(view.open));
    access.append(icon(current ? current.icon : "lock"), node("b", "", current ? current.label : tr("Nur ich")), icon("chevron"));
    access.addEventListener("click", () => { view.open = !view.open; render(data); });
    nodes.push(access);

    if (view.open) {
      const list = node("div", "share-options");
      list.setAttribute("role", "radiogroup");
      list.setAttribute("aria-label", tr("Wer hat Zugriff"));
      for (const l of levels) {
        const row = node("button", "share-opt" + (l.value === level ? " on" : ""));
        row.type = "button";
        row.setAttribute("role", "radio");
        row.setAttribute("aria-checked", String(l.value === level));
        row.disabled = !!l.disabled;
        const t = node("span", "share-text");
        t.append(node("b", "", l.label), node("span", "share-hint", l.hint));
        row.append(icon(l.icon), t);
        if (l.value === level) row.append(icon("check"));
        row.addEventListener("click", () => choose(l.value));
        list.append(row);
      }
      nodes.push(list);
    } else if (!shared) {
      nodes.push(node("p", "share-hint", texts.private));
    } else {
      nodes.push(node("p", "share-hint", current.hint));
      // Link: Ein Klick auf das Feld oder das Symbol kopiert ihn und meldet es im Feld.
      const link = node("section", "share-sec");
      link.append(node("p", "share-h", tr("Link")));
      const box = node("div", "share-urlbox");
      const field = node("input", "share-url");
      field.type = "text";
      field.readOnly = true;
      field.value = shareLinkOf(shared);
      field.setAttribute("aria-label", tr("Link"));
      const copy = node("button", "share-copy");
      copy.type = "button";
      copy.setAttribute("aria-label", tr("Link kopieren"));
      copy.title = tr("Link kopieren");
      copy.append(icon("copy"), icon("check"));
      const done = node("span", "share-copied", tr("Link wurde kopiert."));
      done.setAttribute("role", "status");
      let hideTimer = 0;
      const copyLink = async () => {
        field.select();
        try { await navigator.clipboard.writeText(field.value); } catch { try { document.execCommand("copy"); } catch { toast(tr("Zum Kopieren Strg+C drücken.")); return; } }
        field.setSelectionRange(0, 0);
        field.blur();
        box.classList.add("copied");
        clearTimeout(hideTimer);
        hideTimer = setTimeout(() => box.classList.remove("copied"), 1800);
      };
      field.addEventListener("click", copyLink);
      copy.addEventListener("click", copyLink);
      box.append(field, copy, done);
      const expiry = node("button", "share-expiry");
      expiry.type = "button";
      expiry.setAttribute("aria-haspopup", "menu");
      expiry.append(icon("clock"), node("span", "", tr("Link gültig: {0}", expiryLabel(shared.expires_at))), icon("chevron"));
      expiry.addEventListener("click", () => pickExpiry(expiry, data));
      const until = shared.expires_at ? tr("Gültig bis {0}", exactTime(shared.expires_at)) : tr("Läuft nicht ab");
      const stand = node("div", "share-stand");
      const refresh = node("button", "share-refresh");
      refresh.type = "button";
      refresh.append(icon("refresh"), node("span", "", tr("Aktualisieren")));
      refresh.title = tr("Stand aktualisieren");
      refresh.addEventListener("click", () => run(() => post({ mode: shared.mode }, "/refresh"), tr("Stand aktualisiert.")));
      stand.append(node("span", "", `${tr("Stand {0}", exactTime(shared.taken_at))} · ${until}`), refresh);
      link.append(box, expiry, stand);
      nodes.push(link);
      // Wer hat den Link geöffnet?
      const seen = node("section", "share-sec share-seen");
      if (level === "public") {
        seen.append(node("p", "share-h", tr("Abrufe")), node("p", "share-hint", shared.opens ? tr("Der Link wurde {0} Mal abgerufen.", shared.opens) : tr("Der Link wurde noch nicht abgerufen.")));
      } else {
        seen.append(node("p", "share-h", tr("Geöffnet von")));
        if (!shared.viewers.length) seen.append(node("p", "share-hint", tr("Noch niemand hat den Link geöffnet.")));
        for (const v of shared.viewers) {
          const row = node("div", "share-viewer");
          row.append(node("span", "share-avatar small", (v.name || "?").slice(0, 1).toUpperCase()), node("span", "share-name", v.name),
            node("span", "share-role", v.opens > 1 ? tr("{0}, {1}×", exactTime(v.last_at), v.opens) : exactTime(v.last_at)));
          seen.append(row);
        }
      }
      nodes.push(seen);
    }

    const owner = node("div", "share-owner");
    const name = state.me?.label || "";
    owner.append(node("span", "share-avatar", (name || "?").slice(0, 1).toUpperCase()), node("span", "share-name", `${name} ${tr("(du)")}`.trim()), node("span", "share-role", tr("Besitzer")));
    nodes.push(owner);
    nodes.push(node("p", "share-note", texts.note));
    scroll.append(...nodes);

    const foot = node("div", "share-foot");
    if (shared) {
      // Teilen beenden: Beim ersten Klick fragt der Knopf nach, beim zweiten (innerhalb von 4 Sekunden) beendet er.
      const end = node("button", "share-end");
      end.type = "button";
      const label = node("span", "", tr("Teilen beenden"));
      end.append(icon("trash"), label);
      let armed = 0;
      end.addEventListener("click", () => {
        if (!armed) {
          end.classList.add("armed");
          label.textContent = tr("Wirklich beenden?");
          armed = setTimeout(() => { armed = 0; end.classList.remove("armed"); label.textContent = tr("Teilen beenden"); }, 4000);
          return;
        }
        clearTimeout(armed);
        run(async () => { if (data.public) await del("public"); if (data.instance) await del("instance"); }, tr("Nicht mehr geteilt."));
      });
      foot.append(end);
    } else {
      const main = node("button", "pill primary share-main");
      main.type = "button";
      main.append(node("span", "", tr("Fertig")));
      main.addEventListener("click", () => closeSheet(true));
      foot.append(main);
    }
    body.replaceChildren(scroll, foot);
  }
  await load();
}

// „Geteilt“: alles, was geteilt ist. Mit dir (Personen, deren Link du geöffnet hast; mit Entfernen) und von dir (mit Projekt und Weg).
// Gedacht auch für künftig teilbare Dinge. Steht nichts darin, zeigt die Seite nur den Hinweis.
async function openSharedChats() {
  let picked = null;
  await openSheet({
    title: tr("Geteilt"), plain: true,
    panel: (body) => {
      body.classList.add("shared-panel");
      const draw = async () => {
        let incoming = [];
        let incomingArt = [];
        let mineArt = [];
        try {
          [incoming, incomingArt, mineArt] = await Promise.all([api("api/shared"), api("api/shared-artifacts"), api("api/artifacts?shared=true")]);
        } catch (err) { body.textContent = errorText(err, tr("Das hat nicht geklappt.")); return; }
        const mine = state.chats.filter((c) => c.shared?.length);
        const nodes = [];
        const group = (heading, rows, iconName = "chat", removePath = "api/shared") => {
          nodes.push(node("p", "share-h", heading));
          const list = node("div", "shared-list");
          for (const r of rows) {
            const item = node("div", "shared-item");
            const open = node("button", "shared-open");
            open.type = "button";
            const t = node("span", "share-text");
            t.append(node("b", "", r.title), node("span", "share-hint", r.sub));
            open.append(icon(iconName), t);
            open.addEventListener("click", () => { picked = r.open; closeSheet(true); });
            item.append(open);
            if (r.remove) {
              const rm = node("button", "shared-remove");
              rm.type = "button";
              rm.setAttribute("aria-label", tr("Entfernen"));
              rm.title = tr("Entfernen");
              rm.append(icon("trash"));
              rm.addEventListener("click", async () => {
                try { await api(`${removePath}/${encodeURIComponent(r.id)}`, { method: "DELETE" }); } catch (err) { toast(errorText(err, tr("Das hat nicht geklappt."))); }
                draw();
              });
              item.append(rm);
            }
            list.append(item);
          }
          nodes.push(list);
        };
        const how = (modes) => (modes.includes("public") ? tr("Jede Person mit dem Link") : tr("Personen dieser Instanz mit Link"));
        const projectOf = (id) => (id ? state.projects.find((p) => p.id === id)?.name || "" : "");
        if (incoming.length) {
          group(tr("Chats mit mir geteilt"), incoming.map((c) => ({
            id: c.id, title: c.title, sub: tr("Von {0} · Stand {1}", c.owner, exactTime(c.taken_at)), open: () => openSharedChat(c.id), remove: true,
          })));
        }
        if (incomingArt.length) {
          group(tr("Artefakte mit mir geteilt"), incomingArt.map((a) => ({
            id: a.id, title: a.title, sub: tr("Von {0} · Stand {1}", a.owner, exactTime(a.taken_at)), open: () => openSharedArtifact(a.id), remove: true,
          })), "code", "api/shared-artifacts");
        }
        if (mine.length) {
          group(tr("Chats von mir geteilt"), mine.map((c) => {
            const project = projectOf(c.project_id);
            return { id: c.id, title: c.title, sub: project ? `${project} · ${how(c.shared)}` : how(c.shared), open: () => selectChat(c.id) };
          }));
        }
        if (mineArt.length) {
          group(tr("Artefakte von mir geteilt"), mineArt.map((a) => {
            const project = projectOf(a.project_id);
            const where = project ? `${project} · ${a.chat_title}` : a.chat_title;
            return { id: a.id, title: a.title, sub: `${where} · ${how(a.shared)}`, open: async () => { await selectChat(a.chat_id); await openArtifact(a.id).catch(() => {}); } };
          }), "code");
        }
        if (!incoming.length && !incomingArt.length) {
          const empty = node("div", "shared-empty");
          empty.append(icon("share"), node("p", "", tr("Es wurde nichts mit dir geteilt.")));
          nodes.unshift(empty);
        }
        body.replaceChildren(...nodes);
      };
      draw();
    },
  });
  $("sheet-panel").classList.remove("shared-panel");
  if (picked) await picked();
}

// Einen Link (oder nur den Code) öffnen: Der Chat erscheint danach unter „Geteilt“.
async function takeSharedLink(text) {
  try {
    const found = await api("api/shared/open", { method: "POST", body: JSON.stringify({ token: text.trim().slice(0, 600) }) });
    if (found.mine) toast(found.kind === "artifact" ? tr("Das ist dein eigenes Artefakt.") : tr("Das ist dein eigener Chat."));
    else toast(tr("„{0}“ steht jetzt unter „Geteilt“.", found.title));
    return found;
  } catch (err) {
    toast(errorText(err, tr("Das hat nicht geklappt.")));
    return null;
  }
}

// Adresse mit ?share=…: Link geöffnet, den eine Person geteilt hat. Der Chat landet unter „Geteilt“ und öffnet sich zum Lesen.
async function openSharedFromAddress() {
  const params = new URLSearchParams(location.search);
  const code = params.get("share");
  if (!code) return;
  params.delete("share");
  const rest = params.toString();
  history.replaceState(null, "", location.pathname + (rest ? `?${rest}` : "") + location.hash);
  if (!canShare()) return;
  const found = await takeSharedLink(code);
  if (found && !found.mine) await (found.kind === "artifact" ? openSharedArtifact(found.id) : openSharedChat(found.id));
}

// Geteiltes Artefakt einer anderen Person: nur der Code, zum Lesen und Kopieren (nie als Seite ausgeführt).
async function openSharedArtifact(id) {
  let art;
  try { art = await api(`api/shared-artifacts/${encodeURIComponent(id)}`); } catch (err) { toast(errorText(err, tr("Das hat nicht geklappt."))); return; }
  await openSheet({
    title: art.title, sub: tr("Geteilt von {0}, Stand {1}. Du kannst nur lesen.", art.owner, exactTime(art.taken_at)), ok: tr("Code kopieren"),
    panel: (body) => {
      const pre = node("pre", "art-code share-code");
      pre.tabIndex = 0;
      pre.append(node("code", "", art.content));
      body.append(pre, node("p", "mem-hint", tr("Das ist nur der Text. Er wird hier nie ausgeführt oder als Seite gezeigt.")));
    },
    onOk: async () => {
      try { await navigator.clipboard.writeText(art.content); toast(tr("Code kopiert.")); } catch { toast(tr("Kopieren nicht möglich.")); }
      return false;
    },
  });
}

async function openSharedChat(id) {
  let chat;
  try { chat = await api(`api/shared/${encodeURIComponent(id)}`); } catch (err) { toast(errorText(err, tr("Das hat nicht geklappt."))); return; }
  let copied = null;
  await openSheet({
    title: chat.title, sub: tr("Geteilt von {0}, Stand {1}. Du kannst nur lesen.", chat.owner, exactTime(chat.taken_at)),
    ok: tr("Als Kopie weiterführen"),
    panel: (body) => {
      const thread = node("div", "share-thread");
      for (const m of chat.messages) {
        const el = node("div", `msg ${m.role === "user" ? "user" : "assistant"}`);
        if (m.role === "user") window.linkifyInto(el, m.content); else el.append(window.renderMarkdown(m.content));
        thread.append(el);
      }
      body.append(thread, node("p", "mem-hint", tr("Die Kopie ist ein eigener Chat von dir. Aktionen darin fragen immer erst nach, weil der Inhalt von jemand anderem stammt.")));
    },
    onOk: async () => {
      try {
        copied = await api(`api/shared/${encodeURIComponent(id)}/copy`, { method: "POST" });
        return true;
      } catch (err) {
        toast(errorText(err, tr("Das hat nicht geklappt.")));
        return false;
      }
    },
  });
  if (copied) { await loadAll(); await selectChat(copied.id); }
}

// Ausschnitt mit hervorgehobenen Fundstellen (nur Textknoten, kein HTML)
function highlighted(text, spans) {
  const out = node("span", "srch-snip");
  let at = 0;
  for (const [from, to] of spans) {
    if (from > at) out.append(document.createTextNode(text.slice(at, from)));
    out.append(node("mark", "", text.slice(from, to)));
    at = to;
  }
  if (at < text.length) out.append(document.createTextNode(text.slice(at)));
  return out;
}

// ------------------------------------------------- Suche: Letzte Elemente, Reiter, Tastatur

function searchTabs() {
  const tabs = [["all", tr("Alle")], ["chats", tr("Chats")], ["projects", tr("Projekte")]];
  if (state.me?.schedules) tabs.push(["schedules", tr("Geplant")]);
  return tabs;
}

// Dinge, die man statt eines Treffers aufrufen will (in der Suche und als Vorschlag ohne Suchwort)
function searchActions() {
  const list = [
    { icon: "plus", label: tr("Neuer Chat"), run: () => startNew() },
    { icon: "folder", label: tr("Neues Projekt"), run: () => createProject() },
    { icon: "skill", label: tr("Plugins"), run: () => openSkills() },
    { icon: "code", label: tr("Artefakte"), run: () => openArtifactLibrary() },
  ];
  if (state.me?.house) list.push({ icon: "check", label: tr("Haus"), run: () => openHouse() });
  if (state.me?.schedules) list.push({ icon: "clock", label: tr("Geplant"), run: () => openSchedules() });
  if (state.me?.servers) list.push({ icon: "server", label: tr("Server"), run: () => openServers() });
  if (state.me?.memory) list.push({ icon: "memory", label: tr("Gedächtnis"), run: () => openMemory() });
  if (canShare()) list.push({ icon: "share", label: tr("Geteilte Chats"), run: () => openSharedChats() });
  list.push({ icon: "download", label: tr("Meine Daten"), run: () => openMyData() });
  return list.map((a) => ({ ...a, id: `a-${a.label}`, title: a.label, meta: "", marks: [] }));
}

// „Heute“, „Gestern“, sonst Tag und Monat (das Jahr nur, wenn es nicht das laufende ist)
function searchDate(iso) {
  if (!iso) return "";
  const days = daysAgo(iso);
  if (days <= 1) return groupOf(iso);
  try {
    const then = new Date(iso);
    const opts = then.getFullYear() === new Date().getFullYear() ? { day: "numeric", month: "short" } : { day: "numeric", month: "short", year: "numeric" };
    return then.toLocaleDateString(kiLocale, opts);
  } catch { return ""; }
}

function chatEntry(chat, hit = null) {
  const marks = [];
  if (chat.needs_approval) marks.push(askMark());
  else if (chat.running) marks.push(runningMark());
  else if (chat.unread) marks.push(unreadDot());
  return {
    id: `c-${chat.id}`, icon: chat.schedule_id ? "clock" : "chat", title: chat.title,
    meta: chat.archived ? `${tr("Archiviert")} · ${searchDate(chat.updated_at)}` : searchDate(chat.updated_at), marks, snippet: hit?.snippet || "", hl: hit?.hl || [],
    run: () => selectChat(chat.id),
  };
}

function projectEntry(project) {
  return {
    id: `p-${project.id}`, icon: "folder", title: project.name, meta: project.pinned ? tr("Angepinnt") : "", marks: [],
    run: () => {
      // zeigt das Projekt in der Seitenleiste (am Handy öffnet sich die Leiste)
      ui.projectsOpen = true;
      ui.openProjects.add(project.id);
      saveUi();
      renderSide();
      openMenu();
      setTimeout(() => [...document.querySelectorAll("#side-scroll .project-row .name")].find((n) => n.textContent === project.name)?.scrollIntoView({ block: "center" }), 60);
    },
  };
}

function scheduleEntry(task) {
  return { id: `s-${task.id}`, icon: "clock", title: task.name, meta: "", marks: task.running ? [runningMark()] : [], run: () => openSchedules() };
}

function searchPanel(body) {
  const input = node("input", "field srch-input");
  input.type = "search";
  input.maxLength = 100;
  input.placeholder = tr("Chats, Projekte und mehr durchsuchen");
  input.setAttribute("aria-label", tr("Chats, Projekte und mehr durchsuchen"));
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-expanded", "true");
  input.setAttribute("aria-controls", "srch-list");
  input.autocomplete = "off";
  input.enterKeyHint = "search";
  const tabBar = node("div", "srch-tabs");
  tabBar.setAttribute("role", "tablist");
  tabBar.setAttribute("aria-label", tr("Suchen in"));
  const status = node("p", "mem-hint srch-status");
  status.setAttribute("role", "status");
  const list = node("div", "srch-list");
  list.id = "srch-list";
  list.setAttribute("role", "listbox");
  const keys = node("div", "srch-keys");
  keys.setAttribute("aria-hidden", "true");
  for (const [key, label] of [["Esc", tr("Schließen")], ["↑ ↓", tr("Auswählen")], ["← →", tr("Typ wechseln")], ["↵", tr("Öffnen")]]) {
    const item = node("span", "", label);
    item.prepend(node("kbd", "", key));
    keys.append(item);
  }
  body.append(input, tabBar, status, list, keys);

  let tab = "all";
  let entries = [];
  let cursor = -1;
  let ticket = 0;
  let timer = 0;
  let pending = false;
  const tabButtons = new Map();

  const select = (index) => {
    if (cursor >= 0) { const old = entries[cursor]?.row; old?.classList.remove("sel"); old?.setAttribute("aria-selected", "false"); }
    cursor = entries.length ? Math.max(0, Math.min(index, entries.length - 1)) : -1;
    const row = entries[cursor]?.row;
    if (!row) { input.removeAttribute("aria-activedescendant"); return; }
    row.classList.add("sel");
    row.setAttribute("aria-selected", "true");
    input.setAttribute("aria-activedescendant", row.id);
    row.scrollIntoView({ block: "nearest" });
  };

  const choose = (entry) => {
    closeSheet(null);
    Promise.resolve(entry.run()).catch(() => {});
  };

  const render = (groups, emptyText) => {
    list.replaceChildren();
    entries = [];
    cursor = -1;
    for (const group of groups) {
      if (!group.entries.length) continue;
      const head = node("div", "srch-group", group.label);
      head.setAttribute("role", "presentation");
      list.append(head);
      for (const entry of group.entries) {
        const index = entries.length;
        const row = node("button", "srch-item");
        row.type = "button";
        row.tabIndex = -1;
        row.id = `srch-opt-${index}`;
        row.setAttribute("role", "option");
        row.setAttribute("aria-selected", "false");
        const lead = icon(entry.icon);
        lead.classList.add("srch-lead");
        const main = node("span", "srch-main");
        main.append(node("b", "srch-title", entry.title));
        if (entry.snippet) main.append(highlighted(entry.snippet, entry.hl));
        const end = node("span", "srch-end");
        if (entry.meta) end.append(node("small", "srch-date", entry.meta));
        for (const mark of entry.marks) end.append(mark);
        row.append(lead, main, end);
        row.addEventListener("click", () => choose(entry));
        row.addEventListener("mousemove", () => { if (cursor !== index) select(index); });
        list.append(row);
        entries.push({ entry, row });
      }
    }
    status.textContent = entries.length ? "" : emptyText;
    select(0);
  };

  const recents = () => {
    const chats = state.chats.filter((c) => !c.archived);
    if (tab === "chats") {
      const out = [];
      let current = null;
      for (const chat of chats.slice(0, 60)) {
        const label = groupOf(chat.updated_at);
        if (label !== current) { current = label; out.push({ label, entries: [] }); }
        out[out.length - 1].entries.push(chatEntry(chat));
      }
      return { groups: out, empty: tr("Noch keine Chats.") };
    }
    if (tab === "projects") {
      const ordered = [...state.projects].sort((a, b) => Number(b.pinned) - Number(a.pinned) || a.name.localeCompare(b.name, kiLocale));
      return { groups: [{ label: tr("Projekte"), entries: ordered.map(projectEntry) }], empty: tr("Noch keine Projekte.") };
    }
    if (tab === "schedules") {
      return { groups: [{ label: tr("Geplant"), entries: state.schedules.map(scheduleEntry) }], empty: tr("Noch keine geplanten Aufgaben.") };
    }
    const active = chats.filter((c) => c.running || c.needs_approval);
    const rest = chats.filter((c) => !(c.running || c.needs_approval)).slice(0, 6);
    return {
      groups: [
        { label: tr("Aktiv"), entries: active.map((c) => chatEntry(c)) },
        { label: tr("Letzte Elemente"), entries: rest.map((c) => chatEntry(c)) },
        { label: tr("Aktionen"), entries: searchActions().slice(0, 3) },
      ],
      empty: tr("Noch keine Chats."),
    };
  };

  const found = (query, hits) => {
    const all = tab === "all";
    const groups = [];
    if (all || tab === "chats") {
      groups.push({ label: tr("Chats"), entries: hits.map((h) => chatEntry(state.chats.find((c) => c.id === h.chat_id) || { id: h.chat_id, title: h.title, updated_at: h.updated_at, schedule_id: h.schedule_id }, h)) });
    }
    if (all || tab === "projects") groups.push({ label: tr("Projekte"), entries: state.projects.filter((p) => wordsMatch(query, p.name)).map(projectEntry) });
    if ((all || tab === "schedules") && state.me?.schedules) {
      groups.push({ label: tr("Geplant"), entries: state.schedules.filter((t) => wordsMatch(query, `${t.name} ${t.prompt || ""}`)).map(scheduleEntry) });
    }
    if (all) groups.push({ label: tr("Aktionen"), entries: searchActions().filter((a) => wordsMatch(query, a.label)) });
    return groups;
  };

  // Zeigt die Vorschläge oder die Treffer; eine ältere, später eintreffende Antwort wird verworfen.
  const refresh = async () => {
    const query = input.value.trim().replace(/\s+/g, " ");
    const mine = ++ticket;
    if (!query) {
      const { groups, empty } = recents();
      render(groups, empty);
    } else if (query.length < 2) {
      render([], tr("Mindestens zwei Zeichen eingeben."));
    } else {
      let hits = [];
      if (tab === "all" || tab === "chats") {
        try {
          hits = await api(`api/search?q=${encodeURIComponent(query)}`);
        } catch {
          if (mine === ticket) render([], tr("Die Suche ist gerade nicht erreichbar."));
          return;
        }
        if (mine !== ticket) return;
      }
      render(found(query, hits), tr("Nichts gefunden für „{0}“.", query));
    }
    if (mine === ticket) pending = false;
  };

  const setTab = (key, focus = false) => {
    tab = key;
    for (const [k, button] of tabButtons) {
      button.setAttribute("aria-selected", String(k === key));
      button.tabIndex = k === key ? 0 : -1;
      if (focus && k === key) button.focus();
    }
    pending = true;
    clearTimeout(timer);
    refresh().catch(() => {});
  };
  const shift = (step, focus) => {
    const order = searchTabs().map(([k]) => k);
    setTab(order[(order.indexOf(tab) + step + order.length) % order.length], focus);
  };

  for (const [key, label] of searchTabs()) {
    const button = node("button", "srch-tab", label);
    button.type = "button";
    button.setAttribute("role", "tab");
    button.addEventListener("click", () => { setTab(key); input.focus(); });
    button.addEventListener("keydown", (event) => {
      if (event.key === "ArrowRight") { event.preventDefault(); shift(1, true); }
      else if (event.key === "ArrowLeft") { event.preventDefault(); shift(-1, true); }
      else if (event.key === "ArrowDown") { event.preventDefault(); input.focus(); }
    });
    tabButtons.set(key, button);
    tabBar.append(button);
  }

  input.addEventListener("input", () => { pending = true; clearTimeout(timer); timer = setTimeout(() => { refresh().catch(() => {}); }, 200); });
  input.addEventListener("keydown", async (event) => {
    if (event.isComposing) return;
    if (event.key === "Enter") {
      event.preventDefault();
      if (pending) { clearTimeout(timer); await refresh(); }
      if (cursor >= 0) choose(entries[cursor].entry);
    } else if (event.key === "ArrowDown") {
      event.preventDefault();
      select(cursor + 1);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      select(cursor - 1);
    } else if ((event.key === "ArrowRight" || event.key === "ArrowLeft") && !input.value) {
      event.preventDefault();
      shift(event.key === "ArrowRight" ? 1 : -1, false);
    }
  });

  setTab("all");
  if (state.me?.schedules && !state.schedules.length) loadSchedules().then(() => { if (tab === "all" || tab === "schedules") refresh().catch(() => {}); }).catch(() => {});
}

async function openSearch() {
  if (!state.me) return;
  closePopover(null);
  await openSheet({ title: tr("Suchen"), ok: tr("Schließen"), panel: searchPanel, wide: true });
}

const DELETE_WORD = tr("LÖSCHEN");

async function exportEverything(button) {
  button.disabled = true;
  try {
    if (await downloadFrom("api/export", "Export.zip")) toast(tr("Export gespeichert."));
  } catch (err) {
    toast(err.status === 429 ? errorText(err, tr("Bitte später noch einmal versuchen.")) : errorText(err, tr("Der Export hat nicht geklappt.")));
  } finally {
    button.disabled = false;
  }
}

// Zweite Sicherung vor dem Löschen: das Wort muss eingetippt werden.
function deleteAllPanel(count, refs) {
  return (body) => {
    const input = node("input", "field");
    input.autocomplete = "off";
    input.setAttribute("aria-label", tr("Zur Bestätigung {0} eingeben", DELETE_WORD));
    input.placeholder = DELETE_WORD;
    const error = node("p", "f-error");
    error.setAttribute("role", "alert");
    error.hidden = true;
    body.append(node("p", "mem-hint", tr("Alle {0} Chats werden gelöscht, auch die erzeugten Dateien. Das lässt sich nicht rückgängig machen. Zur Bestätigung tippe {1}.", count, DELETE_WORD)), input, error);
    input.addEventListener("input", () => { error.hidden = true; });
    refs.input = input;
    refs.error = error;
  };
}

async function deleteAllChats() {
  const count = state.chats.length;
  if (!count) { toast(tr("Es gibt keine Chats zu löschen.")); return; }
  const go = await openSheet({
    title: tr("Alle Chats löschen?"),
    sub: tr("Es werden {0} Chats mit allen Nachrichten gelöscht. Projekte, Gedächtnis und geplante Aufgaben bleiben erhalten. Exportiere die Chats vorher, wenn du sie behalten möchtest.", count),
    ok: tr("Weiter"),
    danger: true,
  });
  if (!go) return;
  const refs = {};
  await openSheet({
    title: tr("Zur Bestätigung eintippen"),
    ok: tr("Alle Chats löschen"),
    danger: true,
    panel: deleteAllPanel(count, refs),
    onOk: async () => {
      const { input, error } = refs;
      if (input.value.trim().toLocaleUpperCase(kiLocale) !== DELETE_WORD) {
        error.textContent = tr("Bitte {0} eintippen.", DELETE_WORD);
        error.hidden = false;
        input.focus();
        return false;
      }
      try {
        const result = await api("api/data/delete-chats", { method: "POST", body: JSON.stringify({ confirm: input.value.trim() }) });
        toast(tr("{0} Chats gelöscht.", result.deleted));
      } catch (err) {
        error.textContent = errorText(err, tr("Das Löschen hat nicht geklappt."));
        error.hidden = false;
        return false;
      }
      return true;
    },
  }).then(async (done) => {
    if (!done) return;
    state.activeId = null;
    await loadAll();
    startNew();
  });
}

function dataPanel(body) {
  const exportBox = node("div", "data-block");
  exportBox.append(node("b", "", tr("Alle Chats exportieren")));
  exportBox.append(node("p", "mem-hint", tr("ZIP-Datei mit allen Chats als Markdown, deinen Projekten samt Anweisungen, deinem persönlichen Gedächtnis und deinen geplanten Aufgaben. Hochgeladene Projektdateien und erzeugte Dateien sind nicht enthalten.")));
  const download = node("button", "pill primary");
  download.type = "button";
  download.append(icon("download"), node("span", "", tr("ZIP herunterladen")));
  download.addEventListener("click", () => { exportEverything(download).catch(() => {}); });
  exportBox.append(download);
  const deleteBox = node("div", "data-block");
  deleteBox.append(node("b", "", tr("Alle Chats löschen")));
  deleteBox.append(node("p", "mem-hint", tr("Entfernt alle deine Chats unwiderruflich. Projekte, Gedächtnis und geplante Aufgaben bleiben.")));
  const remove = node("button", "pill ghost data-danger");
  remove.type = "button";
  remove.append(icon("trash"), node("span", "", tr("Alle Chats löschen …")));
  remove.addEventListener("click", () => { deleteAllChats().catch(() => {}); });
  deleteBox.append(remove);
  body.append(exportBox, deleteBox);
}

async function openMyData() {
  await openSheet({ title: tr("Meine Daten"), sub: tr("Nimm deine Daten mit oder räume auf. Es betrifft nur dein Profil."), ok: tr("Fertig"), panel: dataPanel });
}

// ------------------------------------------------- Einrichtungsprüfung

const SETUP_STATUS = {
  ok: ["check", tr("Erledigt")],
  todo: ["close", tr("Fehlt")],
  warn: ["bolt", tr("Prüfen")],
  off: ["", tr("Nicht eingerichtet")],
  unknown: ["", tr("Nicht prüfbar")],
};
const SETUP_GROUPS = [["required", tr("Nötig")], ["recommended", tr("Empfohlen")], ["optional", tr("Optional")]];

// Text mit `Code` zwischen Gravis-Zeichen als DOM-Knoten (nie als HTML)
function richText(parent, text) {
  String(text).split("`").forEach((part, index) => {
    if (part) parent.append(index % 2 ? node("code", "", part) : document.createTextNode(part));
  });
  return parent;
}

function setupItem(item) {
  const box = document.createElement("details");
  box.className = `setup-item ${item.status}`;
  const head = document.createElement("summary");
  const [iconName, statusText] = SETUP_STATUS[item.status] || SETUP_STATUS.unknown;
  const mark = node("span", "setup-mark");
  if (iconName) mark.append(icon(iconName));
  head.append(mark, node("span", "setup-title", item.title), node("span", "setup-state", statusText));
  box.append(head);
  const body = node("div", "setup-body");
  if (item.detail) body.append(richText(node("p", "setup-detail"), item.detail));
  if (item.steps?.length) {
    const steps = node("ol", "setup-steps");
    for (const step of item.steps) steps.append(richText(node("li"), step));
    body.append(steps);
  }
  box.append(body);
  return box;
}

function setupPanel(body) {
  const status = node("p", "mem-hint setup-status", tr("Prüfe die Einrichtung …"));
  const list = node("div", "setup-list");
  const again = node("button", "pill", tr("Erneut prüfen"));
  again.type = "button";
  body.append(status, list, again);
  const run = async () => {
    again.disabled = true;
    status.textContent = tr("Prüfe die Einrichtung …");
    list.replaceChildren();
    try {
      const data = await api("api/setup");
      for (const [level, heading] of SETUP_GROUPS) {
        const items = data.items.filter((item) => item.level === level);
        if (!items.length) continue;
        const group = node("section", "setup-group");
        group.append(node("h3", "", heading));
        for (const item of items) group.append(setupItem(item));
        list.append(group);
      }
      list.querySelector(".setup-item.todo, .setup-item.warn")?.setAttribute("open", "");  // nur der erste offene Punkt ist aufgeklappt
      status.textContent = data.open
        ? trn(data.open, "1 Punkt braucht Aufmerksamkeit.", "{0} Punkte brauchen Aufmerksamkeit.")
        : tr("Alles Nötige ist eingerichtet.");
    } catch {
      status.textContent = tr("Die Prüfung ist gerade nicht möglich. Versuche es gleich noch einmal.");
    } finally {
      again.disabled = false;
    }
  };
  again.addEventListener("click", () => { run(); });
  run();
}

async function openSetup() {
  await openSheet({
    title: tr("Einrichtungsprüfung"),
    sub: tr("Was eingerichtet ist und was noch fehlt, mit den genauen Schritten. Geändert wird in der Add-on-Konfiguration."),
    ok: tr("Fertig"),
    panel: setupPanel,
  });
}

// ------------------------------------------------- Einführung und Neuerungen

const isTouch = () => window.matchMedia("(pointer: coarse)").matches;
let welcomeShown = false; // pro Seitenaufruf höchstens einmal von selbst

function introRow(iconName, title, text) {
  const row = node("div", "intro-row");
  const mark = node("span", "intro-mark");
  mark.append(icon(iconName));
  row.append(mark, node("div", "intro-text"));
  row.lastChild.append(node("b", "", title), node("span", "", text));
  return row;
}

function introGroup(heading, rows) {
  const group = node("section", "intro-group");
  group.append(node("h4", "", heading), ...rows);
  return group;
}

function introCapabilities() {
  const me = state.me || {};
  const rows = [
    introRow("chat", tr("Fragen und Texte"), tr("Ich beantworte Fragen, erkläre Dinge, schreibe und überarbeite Texte und helfe beim Planen.")),
    introRow("file", tr("Dokumente erstellen"), tr("Auf Wunsch baue ich Word-Dokumente, Excel-Tabellen, PowerPoint-Präsentationen und PDFs, schön gestaltet und zum Herunterladen.")),
    introRow("attach", tr("Dateien und Fotos lesen"), tr("Hänge Dokumente, Tabellen oder Fotos an, dann fasse ich sie zusammen oder werte sie aus.")),
  ];
  if (me.web) rows.push(introRow("globe", tr("Im Internet nachsehen"), tr("Für aktuelle Informationen suche ich im Web.")));
  if (me.ha_access === "write") rows.push(introRow("bolt", tr("Dein Smarthome"), tr("Ich sehe nach, wie es zu Hause aussieht, und steuere auf Wunsch Geräte. Bei Änderungen frage ich vorher nach.")));
  else if (me.ha_access === "read") rows.push(introRow("bolt", tr("Dein Smarthome"), tr("Ich sehe nach, wie es zu Hause aussieht, zum Beispiel Temperaturen, Lichter und Verbrauch.")));
  if (me.memory) rows.push(introRow("memory", tr("Dinge merken"), tr("Ich kann mir merken, was für dich wichtig ist. Was gespeichert ist, siehst du im Menü unter „Gedächtnis“.")));
  if (me.schedules) rows.push(introRow("clock", tr("Aufgaben planen"), tr("Ich erledige Aufgaben regelmäßig von selbst, zum Beispiel jeden Morgen eine Zusammenfassung.")));
  return rows;
}

function introHowTo() {
  if (isTouch()) {
    return [
      introRow("pen", tr("Schreiben"), tr("Tippe unten ins Eingabefeld und sende mit dem Pfeil.")),
      introRow("upload", tr("Fotos und Dateien"), tr("Mit der Büroklammer hängst du Fotos und Dateien an.")),
      introRow("reply", tr("Auf einen Satz antworten"), tr("Markiere in meiner Antwort einen Text und tippe auf „Antworten“, wenn du dich genau darauf beziehst.")),
      introRow("chat", tr("Deine Chats"), tr("Das Chat-Symbol öffnet deine bisherigen Chats, das Plus beginnt ein neues Thema.")),
    ];
  }
  return [
    introRow("pen", tr("Schreiben"), tr("Schreibe unten ins Eingabefeld. Mit Enter sendest du, mit Umschalt und Enter beginnst du eine neue Zeile.")),
    introRow("upload", tr("Fotos und Dateien"), tr("Ziehe Dateien einfach ins Fenster oder nutze die Büroklammer.")),
    introRow("reply", tr("Auf einen Satz antworten"), tr("Markiere in meiner Antwort einen Text und wähle „Antworten“, wenn du dich genau darauf beziehst.")),
    introRow("chat", tr("Deine Chats"), tr("Links findest du alle bisherigen Chats. Für ein neues Thema beginnst du am besten einen neuen Chat.")),
  ];
}

function introPanel(body) {
  const list = node("div", "intro-list");
  list.append(
    introGroup(tr("Das kann ich"), introCapabilities()),
    introGroup(tr("So arbeitest du mit mir"), introHowTo()),
    introGroup(tr("Gut zu wissen"), [
      introRow("info", tr("Ich kann mich irren"), tr("Prüfe wichtige Angaben, bevor du dich darauf verlässt.")),
      introRow("eye", tr("Deine Chats sind persönlich"), tr("Andere Personen sehen sie nicht.")),
    ]),
  );
  body.append(list);
}

async function confirmWelcome(what) {
  try {
    await api("api/welcome/seen", { method: "POST", body: JSON.stringify({ what }) });
    if (state.me) state.me.welcome = { intro: false, news: [] };
  } catch { /* nächstes Mal erneut */ }
}

// ``first``: automatisch beim Anmelden; nur dann wird „Okay“ gemerkt. Aus dem Menü ist es nur ein Nachschlagen.
async function openIntro(first = false) {
  const name = state.me?.app_name || "HA Copilot";
  const done = await openSheet({
    title: tr("Hallo, ich bin {0}", name),
    sub: tr("Dein KI-Assistent für Fragen, Texte, Dateien und mehr. Kurz erklärt, wie du mit mir arbeitest."),
    ok: tr("Okay"),
    panel: introPanel,
  });
  if (first && done === true) await confirmWelcome("intro");
}

// ``groups``: [{version?, items}]; ohne Version (Fenster nach einem Update) steht die Liste ohne Überschrift.
function newsPanel(groups) {
  return (body) => {
    const list = node("div", "intro-list");
    for (const group of groups) {
      const rows = group.items.map((item) => introRow("bolt", item.title, item.text));
      if (group.version) list.append(introGroup(tr("Version {0}", group.version), rows));
      else { const plain = node("section", "intro-group"); plain.append(...rows); list.append(plain); }
    }
    body.append(list);
  };
}

async function openNews(items, first = false) {
  const done = await openSheet({
    title: tr("Das ist neu"),
    sub: tr("Das hat sich seit deinem letzten Besuch für dich geändert."),
    ok: tr("Okay"),
    panel: newsPanel([{ items }]),
  });
  if (first && done === true) await confirmWelcome("news");
}

async function openNewsHistory() {
  let history = [];
  try { history = await api("api/news"); } catch { /* leer */ }
  await openSheet({
    title: tr("Das ist neu"),
    sub: tr("Die Neuerungen der letzten Versionen."),
    ok: tr("Fertig"),
    panel: newsPanel(history),
  });
}

async function showWelcome() {
  const welcome = state.me?.welcome;
  if (!welcome || welcomeShown || sheetDone) return;
  welcomeShown = true;
  if (welcome.intro) await openIntro(true);
  else if (welcome.news?.length) await openNews(welcome.news, true);
}

// ------------------------------------------------- GitHub-Konto der Person

const GITHUB_URL = /^https:\/\/github\.com\/[A-Za-z0-9\/_?=&.-]*$/;

function githubLevelText(level) {
  return level === "write" ? tr("Die KI darf mit deinem Konto lesen und (nach deiner Bestätigung) ändern.") : tr("Die KI darf mit deinem Konto lesen.");
}

// Der Dialog fragt bei GitHub nach, solange er offen ist; ``alive()`` wird falsch, sobald er geschlossen wurde.
function githubPanel(body, alive) {
  let timer = 0;
  const stop = () => { clearTimeout(timer); timer = 0; };
  const hint = (text) => node("p", "mem-hint", text);
  const button = (label, kind, handler, logo = false) => {
    const b = node("button", `pill ${kind}`);
    if (logo) b.append(icon("github", true));
    b.append(node("span", "", label));
    b.type = "button";
    b.addEventListener("click", () => { handler(b); });
    return b;
  };
  const actions = (...buttons) => { const row = node("div", "gh-actions"); row.append(...buttons); return row; };
  const fail = (error, fallback) => toast(error?.detail || fallback);
  const refreshMe = async () => { try { state.me = await api("api/me"); syncIncognito(); } catch { /* beim nächsten Laden */ } };

  const show = (...parts) => { if (alive()) body.replaceChildren(...parts); };

  const load = async () => {
    stop();
    show(hint(tr("Lade …")));
    let info;
    try { info = await api("api/github/account"); } catch { show(hint(tr("GitHub ist gerade nicht abrufbar. Versuche es gleich noch einmal."))); return; }
    if (info.source === "personal") renderConnected(info);
    else renderStart(info);
  };

  const renderConnected = (info) => {
    const who = node("p", "gh-who");
    who.append(icon("github", true), node("span", "", tr("Verbunden als {0}", info.login || "GitHub")));
    if (info.expired) {
      const gone = node("p", "mem-hint gh-expired", tr("GitHub lehnt deinen Zugang ab: Er ist abgelaufen oder wurde widerrufen. Die KI kann dein GitHub gerade nicht nutzen. Verbinde dich neu."));
      show(
        who,
        gone,
        actions(
          button(tr("Neu verbinden"), "primary", async (b) => {
            b.disabled = true;
            try { await api("api/github/account", { method: "DELETE" }); await refreshMe(); } catch (e) { b.disabled = false; fail(e, tr("Das Trennen hat nicht geklappt.")); return; }
            startDevice(b);
          }),
          button(tr("Trennen"), "danger", () => renderDisconnect(info)),
        ),
      );
      return;
    }
    show(
      who,
      hint(githubLevelText(info.level)),
      hint(tr("Das Token liegt verschlüsselt im Add-on und verlässt es nicht. Beim Trennen löscht das Add-on es; der Zugang bei GitHub bleibt bestehen, bis du ihn dort unter Einstellungen → Anwendungen widerrufst.")),
      actions(button(tr("Trennen"), "danger", () => renderDisconnect(info))),
    );
  };

  // Rückfrage im selben Fenster: ein zweites Fenster würde dieses schließen.
  const renderDisconnect = (info) => {
    show(
      hint(tr("GitHub trennen? Die KI kann dann nicht mehr auf dein GitHub zugreifen.")),
      actions(
        button(tr("Trennen"), "danger", async (b) => {
          b.disabled = true;
          try { await api("api/github/account", { method: "DELETE" }); toast(tr("GitHub getrennt.")); await refreshMe(); load(); }
          catch (e) { b.disabled = false; fail(e, tr("Das Trennen hat nicht geklappt.")); }
        }),
        button(tr("Abbrechen"), "ghost", () => renderConnected(info)),
      ),
    );
  };

  const renderStart = (info) => {
    const parts = [];
    parts.push(hint(tr("Verbinde dein GitHub-Konto, dann kann die KI deine Repositories lesen und, wenn du es erlaubst, Änderungen vorschlagen. Jede Änderung bestätigst du im Chat.")));
    parts.push(hint(githubLevelText(info.level)));
    parts.push(actions(
      button(tr("Mit GitHub verbinden"), "primary", (b) => startDevice(b), true),
      button(tr("Token einfügen"), "ghost", () => renderToken()),
    ));
    show(...parts);
  };

  const startDevice = async (b) => {
    b.disabled = true;
    let data;
    try { data = await api("api/github/device", { method: "POST" }); } catch (e) { b.disabled = false; fail(e, tr("Die Anmeldung bei GitHub ließ sich nicht starten.")); return; }
    const status = node("p", "mem-hint gh-wait", tr("Warte auf deine Bestätigung bei GitHub …"));
    const link = node("a", "pill primary");
    link.append(icon("github", true), node("span", "", tr("GitHub öffnen")));
    if (GITHUB_URL.test(data.verification_uri)) { link.href = data.verification_uri; link.target = "_blank"; link.rel = "noopener noreferrer"; }
    const code = node("div", "gh-code");
    const copy = node("button", "icon-btn gh-copy");
    copy.type = "button";
    copy.title = tr("Kopieren");
    copy.setAttribute("aria-label", tr("Kopieren"));
    copy.append(icon("copy"));
    copy.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(data.user_code); toast(tr("Kopiert.")); } catch { toast(tr("Zum Kopieren Strg+C drücken.")); }
    });
    code.append(node("span", "gh-code-text", data.user_code), copy);
    show(
      hint(tr("1. Öffne GitHub und gib diesen Code ein. 2. Bestätige den Zugriff. Danach geht es hier von selbst weiter.")),
      code,
      actions(link, button(tr("Abbrechen"), "ghost", async () => { stop(); try { await api("api/github/device", { method: "DELETE" }); } catch { /* egal */ } load(); })),
      status,
      hint(tr("Der Code gilt {0} Minuten.", String(Math.round(data.expires_in / 60)))),
    );
    const wait = (data.interval || 5) * 1000;
    const poll = async () => {
      if (!alive()) return;
      let result;
      try { result = await api("api/github/device/poll", { method: "POST" }); } catch (e) { status.textContent = e?.detail || tr("GitHub antwortet gerade nicht. Ich versuche es weiter …"); timer = setTimeout(poll, wait * 2); return; }
      if (!alive()) return;
      if (result.status === "ok") { toast(tr("GitHub verbunden.")); await refreshMe(); load(); }
      else if (result.status === "pending") timer = setTimeout(poll, (result.interval || data.interval || 5) * 1000);
      else {
        const text = result.status === "denied" ? tr("Du hast den Zugriff bei GitHub abgelehnt.") : tr("Der Code ist abgelaufen.");
        show(hint(text), actions(button(tr("Neu starten"), "primary", () => load())));
      }
    };
    timer = setTimeout(poll, wait);
  };

  const renderToken = () => {
    const input = node("input", "field");
    input.type = "password";
    input.autocomplete = "off";
    input.spellcheck = false;
    input.maxLength = 400;
    input.setAttribute("aria-label", tr("GitHub-Token"));
    input.placeholder = "github_pat_…";
    const save = button(tr("Speichern"), "primary", async (b) => {
      if (!input.value.trim()) { input.focus(); return; }
      b.disabled = true;
      try { await api("api/github/token", { method: "POST", body: JSON.stringify({ token: input.value }) }); input.value = ""; toast(tr("GitHub verbunden.")); await refreshMe(); load(); }
      catch (e) { b.disabled = false; fail(e, tr("Das Token ließ sich nicht speichern.")); }
    });
    input.addEventListener("keydown", (event) => { if (event.key === "Enter") { event.preventDefault(); save.click(); } });
    show(
      hint(tr("Erzeuge bei GitHub unter Einstellungen → Entwicklereinstellungen → Personal access tokens ein Token, nur mit den Repositories und Rechten, die die KI haben soll (Contents, Pull requests, Issues). Das Token wird geprüft und verschlüsselt gespeichert.")),
      input,
      actions(save, button(tr("Zurück"), "ghost", () => load())),
    );
    if (window.matchMedia("(pointer: fine)").matches) input.focus();
  };

  load();
  return stop;
}

async function openGithub() {
  let open = true;
  let stop = () => {};
  await openSheet({
    title: tr("GitHub"),
    ok: tr("Fertig"),
    panel: (body) => {
      const logo = icon("github", true);
      logo.classList.add("gh-title-logo");
      $("sheet-title").prepend(logo);  // das Fenster wird für andere Inhalte weiterverwendet; setzt deren Titel neu und entfernt das Logo
      stop = githubPanel(body, () => open);
    },
  });
  open = false;
  stop();
}

// ------------------------------------------------- Einstellungen (eigene Seite)
// Links die Gruppen, rechts der Inhalt der gewählten Seite. Die Inhalte sind dieselben Fenster-Panels wie früher (Gedächtnis,
// GitHub, Meine Daten …), nur nicht mehr in einem Dialog. Auf schmalen Bildschirmen erscheint erst die Liste, dann der Inhalt.

const settingsUi = { page: "general", content: false, modal: false };
let settingsStop = () => {};

function rememberView(view) {
  try {
    if (view === "chat") sessionStorage.removeItem("ki-view");
    else sessionStorage.setItem("ki-view", view);
  } catch { /* optional */ }
}

function rememberDetail(detail) {
  try { sessionStorage.setItem("ki-view-detail", detail || ""); } catch { /* optional */ }
}

function rememberedView() {
  try { return [sessionStorage.getItem("ki-view") || "", sessionStorage.getItem("ki-view-detail") || ""]; } catch { return ["", ""]; }
}

// Das Theme aus Home Assistant gilt auch außerhalb von HA: Eingebettet meldet der Copilot dem Add-on, was die Person gerade sieht
// (bei jeder Änderung des Themes in HA); beim Zugriff über die Domain übernimmt er das zuletzt gemeldete.
function syncHaLook() {
  const theme = window.kiTheme;
  if (!theme) return;
  let timer = 0;
  let sent = JSON.stringify(state.me?.ha_look || null);
  const send = (look) => {
    const key = JSON.stringify(look);
    if (!look || key === sent) return;
    sent = key;
    api("api/me/ha-look", { method: "PUT", body: JSON.stringify(look) }).catch(() => { sent = ""; });
  };
  theme.onLook = (look) => { clearTimeout(timer); timer = setTimeout(() => send(look), 800); };
  const now = theme.look();
  if (now) send(now);
  else theme.remember(state.me?.ha_look);
}

function themeRow() {
  const row = node("div", "set-row");
  const text = node("div", "set-row-text");
  text.append(node("b", "", tr("Darstellung")), node("span", "", window.kiTheme.hasSaved() ? tr("Hell, dunkel, wie dein Gerät oder wie in Home Assistant.") : tr("Hell, dunkel oder wie dein Gerät.")));
  const seg = node("div", "seg");
  seg.setAttribute("role", "group");
  seg.setAttribute("aria-label", tr("Darstellung"));
  const current = () => window.kiTheme.get();
  const draw = () => seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.value === current())));
  const choices = window.kiTheme.hasSaved() ? [["ha", tr("Wie Home Assistant")], ...THEMES] : THEMES;
  for (const [value, label] of choices) {
    const b = node("button", "", label);
    b.type = "button";
    b.dataset.value = value;
    b.addEventListener("click", () => { window.kiTheme.set(value); draw(); });
    seg.append(b);
  }
  draw();
  row.append(text, seg);
  return row;
}

// „Standardmodell“: gilt in jedem neuen Chat. Auto = das in der App eingestellte Modell. Im Chat selbst lässt es sich jederzeit ändern.
// Hintergrund-Muster (Design): gilt für die Person auf jedem Gerät. Die Farben kommen immer vom aktiven Home-Assistant-Theme.
const DESIGN_CHOICES = [
  ["dots", tr("Punktraster")],
  ["hex", tr("Mikro-Wabe")],
  ["plus", tr("Plus-Raster")],
  ["plain", tr("Schlicht")],
];

function designRow() {
  const row = node("div", "set-row design-row");
  const text = node("div", "set-row-text");
  text.append(node("b", "", tr("Design")), node("span", "", tr("Ein feines Muster im Hintergrund. Die Farben kommen vom Theme aus Home Assistant, hell und dunkel.")));
  const pick = node("div", "design-pick");
  pick.setAttribute("role", "group");
  pick.setAttribute("aria-label", tr("Design"));
  const current = () => window.kiDesign?.get() || "dots";
  const draw = () => pick.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.value === current())));
  for (const [value, label] of DESIGN_CHOICES) {
    const b = node("button", "design-opt");
    b.type = "button";
    b.dataset.value = value;
    const swatch = node("span", "design-swatch");
    swatch.dataset.d = value;
    swatch.setAttribute("aria-hidden", "true");
    b.append(swatch, node("span", "", label));
    b.addEventListener("click", async () => {
      const before = current();
      if (value === before) return;
      window.kiDesign?.set(value);
      draw();
      try {
        await api("api/me/design", { method: "PUT", body: JSON.stringify({ design: value }) });
        if (state.me) state.me.design = value;
      } catch {
        window.kiDesign?.set(before);
        draw();
        toast(tr("Das hat nicht geklappt."));
      }
    });
    pick.append(b);
  }
  draw();
  row.append(text, pick);
  return row;
}

function defaultModelRow() {
  const row = node("div", "set-row");
  const text = node("div", "set-row-text");
  const hint = node("span", "", tr("Gilt in jedem neuen Chat; im Chat kannst du es jederzeit wechseln."));
  text.append(node("b", "", tr("Standardmodell")), hint);
  const select = node("select", "field set-select");
  select.setAttribute("aria-label", tr("Standardmodell"));
  select.append(new Option(`${tr("Auto")} (${autoDetail()})`, AUTO));
  const [claude, openai] = modelGroups();
  for (const m of claude) select.append(new Option(m.label, m.id));
  if (openai.length) {
    const group = document.createElement("optgroup");
    group.label = tr("ChatGPT (OpenAI)");
    for (const m of openai) group.append(new Option(m.label, m.id));
    select.append(group);
  }
  select.value = validModel(state.me?.user_model) && state.me.user_model ? state.me.user_model : AUTO;
  const note = () => {
    hint.textContent = modelProvider(select.value) === "openai"
      ? tr("ChatGPT läuft bei OpenAI: Nachrichten und Anhänge neuer Chats gehen dorthin, nicht an Claude.")
      : select.value === AUTO && autoChoices().length > 1
        ? tr("Auto wählt je Nachricht das passende Modell: einfache Fragen schnell, schwierige Aufgaben gründlich. Wählst du hier ein festes Modell, gilt es statt Auto in jedem neuen Chat.")
        : tr("Gilt in jedem neuen Chat; im Chat kannst du es jederzeit wechseln.");
  };
  note();
  select.addEventListener("change", async () => {
    const wanted = select.value;
    try {
      const saved = await api("api/me/model", { method: "PUT", body: JSON.stringify({ model: wanted }) });
      state.me.user_model = saved.model;
      note();
      markTools();
      refreshLimits().catch(() => {});
      toast(tr("Standardmodell gespeichert."));
    } catch {
      toast(tr("Das hat nicht geklappt."));
      select.value = validModel(state.me?.user_model) && state.me.user_model ? state.me.user_model : AUTO;
      note();
    }
  });
  row.append(text, select);
  return row;
}

// Stimme beim Sprechen: weiblich (Standard) oder männlich; gilt für die Person auf jedem Gerät. Nach dem Wechsel gibt es eine Probe.
function voiceGenderRow() {
  const row = node("div", "set-row");
  const text = node("div", "set-row-text");
  const hint = node("span", "", tr("Gilt für dich auf jedem Gerät. Nach dem Antippen hörst du eine Probe."));
  text.append(node("b", "", tr("Stimme beim Sprechen")), hint);
  const seg = node("div", "seg");
  seg.setAttribute("role", "group");
  seg.setAttribute("aria-label", tr("Stimme beim Sprechen"));
  const current = () => state.me?.voice_gender || "female";
  const draw = () => seg.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.value === current())));
  for (const [value, label] of [["female", tr("Weiblich")], ["male", tr("Männlich")]]) {
    const b = node("button", "", label);
    b.type = "button";
    b.dataset.value = value;
    b.addEventListener("click", async () => {
      unlockAudio(); // noch während der Berührung, sonst bleibt die Probe auf dem Handy stumm
      try {
        if (value !== current()) {
          await api("api/me/voice", { method: "PUT", body: JSON.stringify({ gender: value }) });
          state.me.voice_gender = value;
          draw();
        }
        const fits = await voicePreview();
        hint.textContent = fits ? tr("Gilt für dich auf jedem Gerät. Nach dem Antippen hörst du eine Probe.") : tr("Auf diesem Gerät gibt es keine männliche Stimme. Du hörst deshalb die vorhandene.");
      } catch {
        toast(tr("Das hat nicht geklappt."));
      }
    });
    seg.append(b);
  }
  draw();
  row.append(text, seg);
  return row;
}

function settingsGeneral(body) {
  const list = node("div", "set-rows");
  if (document.documentElement.dataset.themeSource !== "ha") list.append(themeRow());
  else list.append(node("p", "mem-hint", tr("Das Theme übernimmt der HA Copilot von Home Assistant (Profil → Theme).")));
  list.append(designRow());
  const lang = node("div", "set-row");
  const text = node("div", "set-row-text");
  text.append(node("b", "", tr("Sprache")), node("span", "", tr("Der Administrator legt sie in der Add-on-Konfiguration fest (language).")));
  lang.append(text, node("span", "set-value", kiLang === "en" ? "English" : "Deutsch"));
  list.append(lang);
  if ((state.me?.models?.length || 0) > 1) list.append(defaultModelRow());
  if (state.me?.voice) list.append(voiceGenderRow());
  const who = node("div", "set-row");
  const whoText = node("div", "set-row-text");
  whoText.append(node("b", "", tr("Angemeldet als")), node("span", "", state.me?.label || ""));
  who.append(whoText);
  list.append(who);
  body.append(list);
}

function usageBar(fraction, tone = "") {
  const bar = node("div", "usage-bar" + (tone ? ` ${tone}` : ""));
  bar.setAttribute("role", "progressbar");
  bar.setAttribute("aria-valuemin", "0");
  bar.setAttribute("aria-valuemax", "100");
  bar.setAttribute("aria-valuenow", String(Math.round(fraction * 100)));
  const fill = node("span");
  fill.style.width = `${Math.max(2, Math.min(100, Math.round(fraction * 100)))}%`;
  bar.append(fill);
  return bar;
}

// Bausteine der Seite „Nutzung“. Alles gilt für alle Personen im Add-on zusammen: jede Person sieht dieselben Zahlen.
// „Jetzt prüfen“ (nur mit Claude-Abo): Zustand bleibt hier, weil die Seite sich beim Abfragen neu aufbaut
const usageProbe = { busy: false, note: "", run: null };

function usageBlocks(data) {
  const parts = [];

  const plan = node("section", "set-block");
  plan.append(node("h4", "", tr("Claude-Abo")));
  const showPlan = data.subscription || (data.windows || []).length > 0 || data.limits.length > 0; // mit API-Schlüssel gibt es kein Abo-Limit, dann entfällt der ganze Block
  const WINDOW_NAMES = {
    five_hour: [tr("Aktuelle Sitzung"), tr("Fenster von 5 Stunden")],
    seven_day: [tr("Diese Woche"), tr("Wochenlimit")],
    seven_day_opus: [tr("Diese Woche: Opus"), tr("Wochenlimit für Opus")],
    seven_day_sonnet: [tr("Diese Woche: Sonnet"), tr("Wochenlimit für Sonnet")],
    overage: [tr("Zusatznutzung"), ""],
  };
  const windows = data.windows || [];
  if (!windows.length) {
    plan.append(node("p", "set-lead", data.limits.length ? tr("Ein Limit ist fast oder ganz erreicht.") : tr("Noch keine Angabe zum Limit.")));
    plan.append(node("p", "mem-hint", tr("Sobald die KI zum ersten Mal antwortet, meldet Claude den Stand, und er erscheint hier.")));
  }
  for (const w of windows) {
    const [name, hint] = WINDOW_NAMES[w.type] || [tr("Nutzungslimit"), ""];
    const pct = typeof w.utilization === "number" ? Math.max(0, Math.min(100, Math.round(w.utilization * 100))) : null;
    const rejected = w.status === "rejected";
    const row = node("div", "usage-row");
    const head = node("div", "usage-head");
    const title = node("b", "", name);
    if (hint) title.title = hint;
    head.append(title, node("span", "", rejected ? tr("erreicht") : pct !== null ? tr("{0} % verwendet", pct) : tr("kein Wert gemeldet")));
    row.append(head);
    if (pct !== null || rejected) row.append(usageBar(rejected ? 1 : pct / 100, rejected ? "bad" : w.status === "allowed_warning" ? "warn" : ""));
    const info = [];
    if (pct !== null && !rejected) info.push(tr("Noch {0} % übrig", 100 - pct));
    if (w.resets_at) info.push(w.expired ? tr("Zurückgesetzt {0}", whenText(w.resets_at)) : tr("Zurücksetzung {0}", whenText(w.resets_at)));
    if (w.seen_at && !w.expired) info.push(tr("Stand: {0}", ago(w.seen_at)));
    row.append(node("span", "usage-sub", info.join(" · ")));
    plan.append(row);
  }
  if (data.subscription && usageProbe.run) {
    const check = node("button", "pill ghost small", usageProbe.busy ? tr("Prüfe …") : tr("Jetzt prüfen"));
    check.type = "button";
    check.disabled = usageProbe.busy;
    check.title = tr("Schickt eine winzige Anfrage an Claude, damit der aktuelle Stand gemeldet wird.");
    check.addEventListener("click", () => usageProbe.run());
    plan.append(check);
    if (usageProbe.note) plan.append(node("p", "mem-hint", usageProbe.note));
  }
  plan.append(node("p", "mem-hint", tr("Das Limit gehört dem Abo und gilt für alle Personen im Add-on zusammen. Claude meldet den Stand mit jeder Antwort der KI, egal an wen; die Seite holt ihn alle paar Sekunden ab. Was außerhalb des Add-ons verbraucht wird (zum Beispiel in der Claude-App), erscheint erst mit der nächsten Antwort.")));
  if (showPlan) parts.push(plan);

  const gpt = data.openai;
  if (gpt?.enabled) {
    const box = node("section", "set-block");
    box.append(node("h4", "", tr("ChatGPT in diesem Monat")));
    const fmt = (n) => n.toLocaleString(kiLocale);
    box.append(node("p", "set-lead", gpt.limit ? tr("{0} von {1} Token verbraucht.", fmt(gpt.used), fmt(gpt.limit)) : tr("{0} Token verbraucht (kein Limit).", fmt(gpt.used))));
    if (gpt.limit) box.append(usageBar(Math.min(1, gpt.used / gpt.limit), gpt.used >= gpt.limit ? "bad" : gpt.used >= gpt.limit * 0.8 ? "warn" : ""));
    box.append(node("p", "mem-hint", tr("Zählt Eingabe und Ausgabe aller Chats mit ChatGPT-Modellen, von allen Personen zusammen. Titel und Zusammenfassungen zählen nicht mit. Ist das Limit erreicht, fragt der Chat vor jeder weiteren Antwort nach. Der Zähler beginnt jeden Monat neu.")));
    parts.push(box);
  }

  const img = data.images;
  const pics = node("section", "set-block");
  pics.append(node("h4", "", tr("Bilder in diesem Monat")));
  if (img.enabled) {
    const used = img.used;
    pics.append(node("p", "set-lead", img.limit ? tr("{0} von {1} Bildern erzeugt.", used, img.limit) : trn(used, "{0} Bild erzeugt (kein Limit).", "{0} Bilder erzeugt (kein Limit).", used)));
    if (img.limit) pics.append(usageBar(Math.min(1, used / img.limit), used >= img.limit ? "bad" : ""));
    if (img.cost > 0) pics.append(node("p", "set-lead", tr("Geschätzte Kosten: {0}", new Intl.NumberFormat(kiLocale, { style: "currency", currency: img.currency }).format(img.cost))));
    pics.append(node("p", "mem-hint", tr("Zählt Fotos und Kunstbilder von OpenAI oder Google, von allen Personen zusammen. Einfache Grafiken (SVG) kosten nichts und zählen nicht. Die Kosten sind eine Schätzung nach Listenpreisen; abgerechnet wird beim Anbieter.")));
  } else {
    pics.append(node("p", "mem-hint", tr("Fotos und Kunstbilder sind nicht eingerichtet. Einfache Grafiken zeichnet die KI kostenlos als SVG.")));
  }
  parts.push(pics);
  return parts;
}

// Die Seite fragt selbst nach, solange sie offen ist (``alive()`` wird falsch, sobald das Fenster geschlossen wurde): Jede Antwort der KI
// und jedes erzeugte Bild, auch von anderen Personen, steht damit ohne eigene Nachricht und ohne Neuladen da.
const USAGE_POLL_MS = 8000;

async function settingsUsage(body, alive) {
  body.append(node("p", "mem-hint", tr("Wird geladen …")));
  const live = node("div", "usage-live");
  const fresh = node("p", "mem-hint usage-fresh");
  let admin = null;
  let ready = false;
  let busy = false;
  let signature = "";
  let latest = null;
  usageProbe.run = async () => {
    if (usageProbe.busy) return;
    usageProbe.busy = true;
    usageProbe.note = "";
    if (latest) live.replaceChildren(...usageBlocks(latest));
    try {
      const result = await api("api/usage/refresh", { method: "POST" });
      if (!result.checked) usageProbe.note = tr("Der Stand wurde gerade erst geprüft. Nächste Prüfung in {0} s.", result.retry_in);
      else if (!result.reported) usageProbe.note = tr("Claude hat diesmal keinen neuen Stand gemeldet. Er erscheint mit der nächsten Antwort der KI.");
      else usageProbe.note = tr("Der Stand ist aktuell.");
    } catch (err) {
      usageProbe.note = errorText(err, tr("Die Prüfung hat nicht geklappt."));
    }
    usageProbe.busy = false;
    signature = "";
    if (alive()) await pull();
  };
  const pull = async () => {
    if (busy) return;
    busy = true;
    try {
      const data = await api("api/usage");
      if (!alive()) return;
      // „Stand: vor 3 Min.“ ändert sich mit der Zeit, deshalb zählt die Minute zur Unterscheidung
      latest = data;
      const sig = JSON.stringify({ ...data, server_time: 0, minute: Math.floor(Date.now() / 60000), probe: [usageProbe.busy, usageProbe.note] });
      if (sig !== signature) { signature = sig; live.replaceChildren(...usageBlocks(data)); }
      fresh.textContent = tr("Aktualisiert sich automatisch · zuletzt abgefragt um {0} Uhr", new Date().toLocaleTimeString(kiLocale, { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
      if (!ready) {
        ready = true;
        const parts = [live, fresh];
        if (state.me?.usage_all) { admin = usageAllBlock(alive); parts.push(admin); }
        body.replaceChildren(...parts);
      } else admin?.refresh();
    } catch {
      if (!alive()) return;
      if (!ready) body.replaceChildren(node("p", "mem-empty", tr("Die Nutzung ist gerade nicht erreichbar.")));
      else fresh.textContent = tr("Die Nutzung ist gerade nicht erreichbar. Ich versuche es weiter.");
    } finally { busy = false; }
  };
  await pull();
  const timer = setInterval(() => { if (!alive()) clearInterval(timer); else if (!document.hidden) pull(); }, USAGE_POLL_MS);
}

// Nur für Administratoren: wer wie viel genutzt hat (Zahlen, keine Inhalte)
const usageRanges = () => [["24h", tr("24 Stunden")], ["today", tr("Heute")], ["week", tr("Diese Woche")], ["month", tr("Dieser Monat")], ["lastmonth", tr("Letzter Monat")]];
let usageAllRange = "month";

// Was eine Person gerade tut, ohne Einzelheiten: läuft eine Antwort, wartet sie auf Zulassen, sonst wann zuletzt etwas geschah
function usageState(r) {
  let text;
  let on = false;
  if (r.waiting) { text = tr("wartet auf Zulassen"); on = true; }
  else if (r.active) { text = trn(r.active, "arbeitet gerade", "arbeitet gerade ({0} Antworten)", r.active); on = true; }
  else if (r.last_active) text = tr("zuletzt aktiv {0}", ago(r.last_active));
  else text = tr("noch nie aktiv");
  return node("span", on ? "usage-state on" : "usage-state", text);
}

function usageAllBlock(alive) {
  const box = node("section", "set-block");
  box.append(node("h4", "", tr("Alle Personen")));
  const tabs = node("div", "usage-ranges");
  const list = node("div", "usage-all");
  const note = node("p", "mem-hint", tr("Nur für Administratoren. Es werden nur Zahlen und Zeitpunkte gezählt, keine Inhalte. Geld zählt nur, wo es wirklich anfällt: Bilder (geschätzt) und Claude mit API-Schlüssel. Claude im Abo ist durch die Pauschale gedeckt, ChatGPT-Token haben keinen Preis."));
  const buttons = new Map();
  let seq = 0;
  const load = async (quiet = false) => {
    const mine = ++seq;
    if (!quiet) list.replaceChildren(node("p", "mem-hint", tr("Wird geladen …")));
    for (const [key, button] of buttons) button.setAttribute("aria-pressed", String(key === usageAllRange));
    let data;
    try { data = await api(`api/usage/all?range=${encodeURIComponent(usageAllRange)}`); } catch { if (alive() && !quiet) list.replaceChildren(node("p", "mem-empty", tr("Die Übersicht ist gerade nicht erreichbar."))); return; }
    if (!alive() || mine !== seq) return;
    const count = new Intl.NumberFormat(kiLocale, { notation: "compact", maximumFractionDigits: 1 });
    const money = new Intl.NumberFormat(kiLocale, { style: "currency", currency: data.currency });
    const line = (r) => [tr("{0} Token", count.format(r.tokens)), r.images ? trn(r.images, "{0} Bild", "{0} Bilder", r.images) : "", r.cost ? money.format(r.cost) : ""].filter(Boolean).join(" · ");
    const rows = data.people.map((r) => {
      const row = node("div", "usage-row");
      const head = node("div", "usage-head");
      const who = node("span", "usage-who");
      who.append(node("b", "", r.label), usageState(r));
      head.append(who, node("span", "", r.tokens ? tr("{0} % der Token", String(r.share).replace(".", kiLocale.startsWith("de") ? "," : ".")) : tr("nichts genutzt")));
      row.append(head);
      if (r.tokens) row.append(usageBar(Math.min(1, r.share / 100)));
      row.append(node("span", "usage-sub", r.tokens || r.images ? line(r) : ""));
      return row;
    });
    const total = node("p", "set-lead", tr("Zusammen: {0}", line(data.total) || tr("noch nichts")));
    const covered = data.subscription && data.total.covered > 0 ? [node("p", "mem-hint", tr("Claude im Abo: {0} nach API-Liste, nicht bezahlt", money.format(data.total.covered)))] : [];
    list.replaceChildren(total, ...covered, ...rows);
  };
  for (const [key, label] of usageRanges()) {
    const button = node("button", "pill ghost small", label);
    button.type = "button";
    button.addEventListener("click", () => { usageAllRange = key; load(); });
    buttons.set(key, button);
    tabs.append(button);
  }
  box.append(tabs, list, note);
  box.refresh = () => load(true);
  load();
  return box;
}

// Meldungen aufs Handy: an/aus und auf welchen Geräten (Home-Assistant-App). Die Meldung kommt nur, wenn eine Antwort ungelesen bleibt oder eine Rückfrage wartet.
function notifyPanel(body, alive) {
  const box = node("div", "notify-box");
  body.append(box);
  let data = null;
  let busy = false;
  const save = async (enabled, devices) => {
    if (busy) return;
    busy = true;
    try {
      data = await api("api/notify", { method: "PUT", body: JSON.stringify({ enabled, devices }) });
    } catch { toast(tr("Das hat nicht geklappt.")); }
    busy = false;
    if (alive()) draw();
  };
  const chosen = () => data.devices.filter((d) => d.selected).map((d) => d.service);
  const draw = () => {
    const parts = [];
    const row = node("div", "set-row");
    const text = node("div", "set-row-text");
    text.append(node("b", "", tr("Meldungen aufs Handy")), node("span", "", tr("Wenn du eine Antwort nicht liest oder ich dir eine Rückfrage stelle, melde ich mich nach etwa {0} Sekunden. Ist der Chat auf einem deiner Geräte offen, bleibt es still. Sobald du ihn liest oder die Rückfrage beantwortest, verschwindet die Meldung wieder.", data.delay)));
    const toggle = node("button", "sched-switch");
    toggle.type = "button";
    toggle.setAttribute("role", "switch");
    toggle.setAttribute("aria-checked", String(data.enabled));
    toggle.setAttribute("aria-label", tr("Meldungen aufs Handy"));
    toggle.append(node("span", "knob"));
    toggle.addEventListener("click", () => save(!data.enabled, chosen()));
    row.append(text, toggle);
    parts.push(row);
    const list = node("div", "notify-devices");
    list.append(node("h4", "", tr("Geräte")));
    if (!data.devices.length) {
      list.append(node("p", "mem-hint", tr("Zu dir gehört in Home Assistant noch kein Gerät mit der App. Melde dich in der App an und ordne das Gerät in Home Assistant deiner Person zu (Einstellungen → Personen), dann erscheint es hier.")));
    }
    for (const device of data.devices) {
      const label = node("label", "notify-dev");
      const box2 = node("input");
      box2.type = "checkbox";
      box2.checked = device.selected;
      box2.disabled = !data.enabled;
      box2.addEventListener("change", () => save(data.enabled, data.devices.filter((d) => (d === device ? box2.checked : d.selected)).map((d) => d.service)));
      const name = node("span", "notify-dev-name", device.label);
      label.append(box2, name);
      list.append(label);
    }
    if (data.devices.length) list.append(node("p", "mem-hint", tr("Hier stehen nur Geräte, die in Home Assistant zu dir gehören. Fehlt eins, ordne es dort deiner Person zu (Einstellungen → Personen). Die Auswahl gilt auch für geplante Aufgaben mit „Zusätzlich aufs Handy“.")));
    parts.push(list);
    box.replaceChildren(...parts);
  };
  api("api/notify").then((value) => { if (alive()) { data = value; draw(); } }).catch(() => {
    if (alive()) box.replaceChildren(node("p", "mem-empty", tr("Die Geräte sind gerade nicht abrufbar.")));
  });
}

// ------------------------------------------------- Geräte der mobilen App

function devicesPanel(body, alive) {
  const box = node("div", "dev-box");
  body.append(box);
  let list = [];
  const remove = async (device) => {
    const go = await openSheet({
      title: tr("Gerät entfernen?"),
      sub: tr("{0} wird abgemeldet. Zum erneuten Anmelden öffnest du die App und meldest dich wieder an.", device.name),
      ok: tr("Entfernen"),
      danger: true,
    });
    if (!go) return;
    try { await api(`api/devices/${encodeURIComponent(device.id)}`, { method: "DELETE" }); } catch { toast(tr("Das hat nicht geklappt.")); }
    if (alive()) load();
  };
  const removeAll = async () => {
    const go = await openSheet({
      title: tr("Alle Geräte entfernen?"),
      sub: tr("Alle Geräte mit der App werden abgemeldet, auch dieses, falls du gerade in der App bist."),
      ok: tr("Alle entfernen"),
      danger: true,
    });
    if (!go) return;
    try { await api("api/devices", { method: "DELETE" }); } catch { toast(tr("Das hat nicht geklappt.")); }
    if (alive()) load();
  };
  const draw = () => {
    const parts = [];
    if (!list.length) {
      parts.push(node("p", "mem-empty", tr("Noch kein Gerät mit der App angemeldet.")));
    }
    for (const device of list) {
      const row = node("div", "dev-row");
      const text = node("div", "dev-text");
      const status = device.status === "revoked" ? (device.reason === "reuse" ? tr("Gesperrt (Anmeldung wurde doppelt verwendet)") : tr("Entfernt")) : tr("Zuletzt aktiv: {0}", dayText(device.last_seen_at));
      text.append(node("b", "", device.name), node("span", "", `${device.platform === "ios" ? "iOS" : "Android"}${device.app_version ? ` · ${device.app_version}` : ""} · ${status}`));
      const drop = node("button", "pill ghost");
      drop.type = "button";
      drop.setAttribute("aria-label", tr("{0} entfernen", device.name));
      drop.append(icon("trash"), node("span", "", tr("Entfernen")));
      drop.addEventListener("click", () => { remove(device).catch(() => {}); });
      row.append(icon("phone"), text, drop);
      parts.push(row);
    }
    parts.push(node("p", "mem-hint", tr("Hier stehen die Geräte, auf denen du dich mit der App angemeldet hast. Ein Gerät, das du nicht kennst, entfernst du hier sofort. Die Anmeldung wird dabei sofort ungültig.")));
    if (window.ReactNativeWebView) { // nur im App-Fenster der mobilen App: deren eigene Einstellungen (App-Sperre, Abmelden)
      const own = node("button", "pill");
      own.type = "button";
      own.append(icon("sliders"), node("span", "", tr("App-Einstellungen")));
      own.addEventListener("click", () => { window.ReactNativeWebView.postMessage(JSON.stringify({ type: "settings" })); });
      parts.push(own);
    }
    if (list.some((d) => d.status === "active")) {
      const all = node("button", "pill ghost data-danger");
      all.type = "button";
      all.append(icon("trash"), node("span", "", tr("Alle Geräte entfernen …")));
      all.addEventListener("click", () => { removeAll().catch(() => {}); });
      parts.push(all);
    }
    box.replaceChildren(...parts);
  };
  const load = () => api("api/devices").then((value) => { if (alive()) { list = value.devices; draw(); } }).catch(() => {
    if (alive()) box.replaceChildren(node("p", "mem-empty", tr("Die Geräte sind gerade nicht abrufbar.")));
  });
  load();
}

function settingsGroups() {
  const me = state.me || {};
  const page = (id, iconName, label, sub, render, extra = {}) => ({ id, icon: iconName, label, sub, render, ...extra });
  const prefs = [
    page("general", "sliders", tr("Allgemein"), "", settingsGeneral),
    page("usage", "gauge", tr("Nutzung"), tr("Wie viel vom Abo, von ChatGPT und von den Bildern verbraucht ist."), settingsUsage),
  ];
  prefs.push(page("styles", "edit", tr("Schreibstile"), tr("Wie ich antworte: kurz, ausführlich, locker, formell oder in deinem eigenen Stil."), stylesPanel));
  if (me.memory) prefs.push(page("memory", "memory", tr("Gedächtnis"), tr("Die KI merkt sich, was du ihr sagst, und nutzt es in allen Chats. Du kannst jeden Eintrag löschen."), memoryPanel));
  prefs.push(page("github", "github", "GitHub", tr("Verbinde dein GitHub-Konto, damit die KI mit deinen Repositories arbeiten kann."), githubPanel, { solid: true }));
  if (me.notify) prefs.push(page("notify", "bell", tr("Benachrichtigungen"), tr("Wann und wohin ich dir aufs Handy Bescheid gebe."), notifyPanel));
  if (me.app_access) prefs.push(page("devices", "phone", tr("Geräte (App)"), tr("Die Geräte, auf denen du dich mit der HA-Copilot-App angemeldet hast."), devicesPanel));
  prefs.push(page("data", "data", tr("Meine Daten"), tr("Nimm deine Daten mit oder räume auf. Es betrifft nur dein Profil."), dataPanel));
  const help = [
    page("guide", "info", tr("Kurzanleitung"), tr("Kurz erklärt, wie du mit mir arbeitest."), introPanel),
    page("news", "bolt", tr("Das ist neu"), tr("Die Neuerungen der letzten Versionen."), async (body, alive) => {
      let history = [];
      try { history = await api("api/news"); } catch { /* leer */ }
      if (alive()) newsPanel(history)(body);
    }),
  ];
  if (me.setup) help.push(page("setup", "setup", tr("Einrichtungsprüfung"), tr("Was eingerichtet ist und was noch fehlt, mit den genauen Schritten. Geändert wird in der Add-on-Konfiguration."), setupPanel));
  return [{ title: tr("Präferenzen"), items: prefs }, { title: tr("Hilfe"), items: help }];
}

// Ein Eintrag der Einstellungsliste. Am Handy wird daraus eine Zeile mit Pfeil, am Laptop ein Menüpunkt.
function settingsItem(item, current) {
  const b = node("button", "set-item" + (item.link ? " is-link" : "") + (item.out ? " is-out" : ""));
  b.type = "button";
  b.append(icon(item.icon, !!item.solid), node("span", "", item.label), icon("chevron"));
  b.lastChild.classList.add("set-chev");
  if (!item.link && item === current) b.setAttribute("aria-current", "page");
  b.addEventListener("click", () => {
    if (item.link) { closeSettingsModal(true); item.go(); return; }
    settingsUi.page = item.id;
    settingsUi.content = true;
    if (!settingsUi.modal) rememberDetail(item.id);
    renderSettings();
    settingsScrollTop();
  });
  return b;
}

function renderSettings() {
  settingsStop();
  settingsStop = () => {};
  const wrap = $(settingsUi.modal ? "set-modal-wrap" : "set-wrap");
  const me = state.me || {};
  const groups = settingsGroups();
  const pages = groups.flatMap((g) => g.items).filter((i) => !i.link);
  const current = pages.find((i) => i.id === settingsUi.page) || pages[0];
  settingsUi.page = current.id;
  wrap.classList.toggle("on-content", settingsUi.content);

  const nav = node("nav", "set-nav");
  nav.setAttribute("aria-label", tr("Einstellungen"));
  // Nur am Handy sichtbar: wer eingeloggt ist, wie in der Claude-App.
  const who = node("header", "set-user");
  const whoAvatar = node("span", "avatar", "");
  fillAvatar(whoAvatar, me.label);
  who.append(whoAvatar, node("span", "set-user-text", me.label || ""));
  nav.append(who);
  const section = (title, items) => {
    const sec = node("div", title ? "set-sec" : "set-sec set-sec-plain");
    if (title) sec.append(node("p", "set-group", title));
    const card = node("div", "set-card");
    for (const item of items) card.append(settingsItem(item, current));
    sec.append(card);
    nav.append(sec);
  };
  for (const group of groups) section(group.title, group.items);
  // Am Laptop steht „Abmelden“ im Konto-Menü, am Handy gibt es kein Menü mehr.
  if (me.can_logout) section("", [{ id: "logout", icon: "logout", label: tr("Abmelden"), go: logout, link: true, out: true }]);

  const main = node("section", "set-main");
  const back = node("button", "set-back");
  back.type = "button";
  back.append(icon("chevron"), node("span", "", tr("Zurück")));
  back.addEventListener("click", () => { settingsUi.content = false; renderSettings(); });
  const title = node("h3", "", current.label);
  main.append(back, title);
  if (current.sub) main.append(node("p", "set-sub", current.sub));
  const body = node("div", "set-body");
  main.append(body);
  wrap.replaceChildren(nav, main);

  let alive = true;
  const stop = current.render(body, () => alive);
  settingsStop = () => { alive = false; if (typeof stop === "function") stop(); };
  if (stop && typeof stop.catch === "function") stop.catch(() => {});
}

// Laptop und Tablet: großes Fenster über dem Chat (wie bei Claude). Handy: eigene Seite mit Liste und Inhalt.
function settingsScrollTop() {
  if (settingsUi.modal) document.querySelectorAll("#set-modal .set-main").forEach((el) => { el.scrollTop = 0; });
  else $("settings").scrollTop = 0;
}

let settingsReturn = null;

function closeSettingsModal(keepFocus = false) {
  if (!settingsUi.modal) return;
  settingsUi.modal = false;
  settingsStop();
  settingsStop = () => {};
  $("set-modal").classList.remove("show");
  $("set-scrim").classList.remove("show");
  setTimeout(() => { if (!settingsUi.modal) $("set-modal").hidden = true; }, 220);
  const back = settingsReturn;
  settingsReturn = null;
  if (!keepFocus && back && document.contains(back)) back.focus();
}

function openSettingsModal(page) {
  const modal = $("set-modal");
  settingsReturn = document.activeElement instanceof HTMLElement ? document.activeElement : $("account");
  settingsUi.modal = true;
  if (page) settingsUi.page = page;
  settingsUi.content = true;
  $("set-modal-title").textContent = tr("Einstellungen");
  $("set-modal-close").setAttribute("aria-label", tr("Schließen"));
  modal.hidden = false;
  renderSettings();
  requestAnimationFrame(() => {
    modal.classList.add("show");
    $("set-scrim").classList.add("show");
    modal.focus({ preventScroll: true });
  });
}

function initSettingsModal() {
  $("set-modal-close").append(icon("close"));
  $("set-modal-close").addEventListener("click", () => closeSettingsModal());
  $("set-scrim").addEventListener("click", () => closeSettingsModal());
  $("set-modal").addEventListener("keydown", (event) => {
    if (event.key !== "Tab") return;
    const items = [...$("set-modal").querySelectorAll("button, a[href], input, select, textarea, [tabindex]:not([tabindex='-1'])")].filter((el) => !el.disabled && el.offsetParent !== null);
    if (!items.length) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (event.shiftKey && (document.activeElement === first || document.activeElement === $("set-modal"))) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
  });
  window.matchMedia("(max-width: 760px)").addEventListener("change", (event) => { if (event.matches) closeSettingsModal(true); });
}

async function openSettings(page = "") {
  if (!state.me) return;
  if (!narrowScreen()) { openSettingsModal(page); return; }
  settingsUi.modal = false;
  setView("settings");
  detachRun();
  releaseRecent();
  state.activeId = null;
  rememberActive();
  state.newProject = null;
  state.heldUnread = null;
  renderSide();
  closeMenu();
  setTitle(tr("Einstellungen"));
  if (page) { settingsUi.page = page; settingsUi.content = true; }
  else settingsUi.content = false;
  rememberDetail(page || settingsUi.page);
  renderSettings();
  settingsScrollTop();
}

// ------------------------------------------------- Konto-Menü (unten in der Seitenleiste)

const THEMES = [["auto", tr("Auto")], ["light", tr("Hell")], ["dark", tr("Dunkel")]];

// Wie bei Claude: nur das Wichtigste im Popup; Gedächtnis, Kurzanleitung, Neuerungen usw. stehen in den Einstellungen.
function accountEntries() {
  const entries = [{ value: "settings", icon: "sliders", label: tr("Einstellungen") }, { value: "usage", icon: "gauge", label: tr("Nutzung") }];
  if (state.me?.setup) entries.push({ value: "setup", icon: "setup", label: tr("Einrichtungsprüfung") });
  if (state.me?.can_logout) {
    entries.push({ divider: true });
    entries.push({ value: "logout", icon: "logout", label: tr("Abmelden") });
  }
  return entries;
}

async function logout() {
  try { await api("auth/logout", { method: "POST" }); } catch { /* Sitzung ist dann ohnehin weg */ }
  window.location.assign("login");
}

async function accountMenu() {
  // Am Handy kein Menü: wie in der Claude-App geht es direkt in die Einstellungen (Nutzung, Abmelden usw. stehen dort).
  if (narrowScreen()) { await openSettings(); return; }
  const entries = accountEntries();
  const button = $("account");
  button.setAttribute("aria-expanded", "true");
  let choice;
  try {
    choice = wideScreen()
      ? await openPopover(button, state.me?.label ? [{ heading: state.me.label }, ...entries] : entries)
      : await openSheet({ title: state.me?.label || tr("Konto"), items: entries.filter((e) => !e.divider) });
  } finally {
    button.setAttribute("aria-expanded", "false");
  }
  closeMenu();
  const pages = { settings: "", usage: "usage", setup: "setup" };
  if (typeof choice === "string" && choice in pages) openSettings(pages[choice]).catch(() => {});
  else if (choice === "logout") await logout();
}

// Listen im Eingabefeld: „1. “, „- “ oder „* “ am Zeilenanfang wird eingerückt; Umschalt+Enter (am Handy Enter) führt die Liste fort,
// auf einem leeren Punkt beendet es sie; Tab und Umschalt+Tab rücken einen Punkt ein oder aus.
const LIST_LINE = /^(\s*)(?:(\d{1,3})([.)])|([-*•]))\s+(.*)$/;
const LIST_INDENT = "  ";
const LIST_MAX_INDENT = 6;

// Ersetzt from..to; mit ``caret`` steht der Cursor danach dort (sonst hinter dem eingefügten Text)
function replaceInField(area, from, to, text, caret) {
  area.setSelectionRange(from, to);
  let done = false;
  try { done = document.execCommand("insertText", false, text); } catch { /* ältere Browser */ }
  if (!done) {
    area.setRangeText(text, from, to, "end");
    area.dispatchEvent(new Event("input", { bubbles: true }));
  }
  if (caret !== undefined) area.setSelectionRange(caret, caret);
}

function currentLine(area) {
  const value = area.value;
  const caret = area.selectionStart;
  const start = value.lastIndexOf("\n", caret - 1) + 1;
  let end = value.indexOf("\n", caret);
  if (end < 0) end = value.length;
  return { start, end, caret, text: value.slice(start, end) };
}

// true, wenn die Taste behandelt wurde (dann kein Standardverhalten)
function listEnter(area) {
  if (area.selectionStart !== area.selectionEnd) return false;
  const line = currentLine(area);
  const m = LIST_LINE.exec(line.text);
  if (!m || line.caret - line.start < m[0].length - m[5].length) return false; // Cursor steht noch vor dem Aufzählungszeichen
  const [, indent, number, sep, bullet, content] = m;
  if (!content.trim()) {
    replaceInField(area, line.start, line.end, "", line.start); // leerer Punkt: Liste beenden
    return true;
  }
  const marker = number ? `${Number(number) + 1}${sep}` : bullet;
  replaceInField(area, line.caret, line.caret, `\n${indent}${marker} `);
  return true;
}

function listTab(area, outdent) {
  if (area.selectionStart !== area.selectionEnd) return false;
  const line = currentLine(area);
  const m = LIST_LINE.exec(line.text);
  if (!m) return false;
  const indent = m[1].length;
  if (outdent) {
    if (!indent) return false;
    const cut = Math.min(indent, LIST_INDENT.length);
    replaceInField(area, line.start, line.start + cut, "", Math.max(line.start, line.caret - cut));
    return true;
  }
  if (indent >= LIST_MAX_INDENT) return false;
  replaceInField(area, line.start, line.start, LIST_INDENT, line.caret + LIST_INDENT.length);
  return true;
}

// Wer am Zeilenanfang „1. “, „- “ oder „* “ tippt, bekommt den Punkt gleich eingerückt
function listIndentOnType(area, event) {
  if (event.inputType !== "insertText" || event.data !== " " || area.selectionStart !== area.selectionEnd) return;
  const line = currentLine(area);
  const before = line.text.slice(0, line.caret - line.start);
  if (/^(?:[-*•]|\d{1,2}[.)]) $/.test(before)) replaceInField(area, line.start, line.start, LIST_INDENT, line.caret + LIST_INDENT.length);
}

async function init() {
  initSheet();
  initSettingsModal();
  setStreaming(false);

  loadUi();
  $("menu").addEventListener("click", openMenu);
  $("menu-composer").addEventListener("click", openMenu);
  $("drawer-scrim").addEventListener("click", closeMenu);
  $("new-chat").addEventListener("click", () => startNew());
  $("nav-schedules").addEventListener("click", () => { openSchedules().catch(() => {}); });
  $("nav-search").addEventListener("click", () => { openSearch().catch(() => {}); });
  $("nav-house").addEventListener("click", () => { openHouse().catch(() => {}); });
  $("nav-skills").addEventListener("click", () => { openSkills().catch(() => {}); });
  $("nav-shared").addEventListener("click", () => { openSharedChats().catch(() => {}); });
  $("nav-artifacts").addEventListener("click", () => { openArtifactLibrary().catch(() => {}); });
  initCrumbs();
  initShortcuts();
  $("account").addEventListener("click", () => { accountMenu().catch(() => {}); });
  $("new-chat-top").addEventListener("click", () => startNew());
  $("incognito-top").addEventListener("click", () => toggleIncognito());
  initSideToggle();
  initAttachments();
  initFollow();
  initSideSwipe();
  initQuotePicker();
  $("composer").addEventListener("submit", (event) => {
    event.preventDefault();
    submitComposer().catch(() => {});
  });
  $("input").addEventListener("input", (event) => { listIndentOnType($("input"), event); autosize(); saveDraftSoon(); });
  window.addEventListener("pagehide", stashDraft);
  $("input").addEventListener("keydown", (event) => {
    if (event.isComposing) return;
    const touch = window.matchMedia("(pointer: coarse)").matches;
    if (event.key === "Enter" && !event.ctrlKey && !event.metaKey && !event.altKey && (event.shiftKey || touch) && listEnter($("input"))) {
      event.preventDefault(); // Liste fortführen (Umschalt+Enter; am Handy Enter)
    } else if (event.key === "Enter" && !event.shiftKey && !touch) {
      event.preventDefault();
      if (state.streaming && !state.asking) {  // Enter stoppt die Antwort nicht (das tut nur der Stopp-Knopf); der Text bleibt als Entwurf stehen
        if ($("input").value.trim()) toast(tr("Die Antwort läuft noch. Dein Text bleibt stehen, senden kannst du danach."));
        return;
      }
      submitComposer().catch(() => {});
    } else if (event.key === "Tab" && !event.ctrlKey && !event.metaKey && !event.altKey && listTab($("input"), event.shiftKey)) {
      event.preventDefault();
    }
  });

  try {
    state.me = await api("api/me");
    window.kiDesign?.set(state.me.design);
    syncHaLook();
    syncIncognito();
    initVoiceButton();
    if (typeof initServers === "function") initServers();
    $("who").textContent = state.me.label;
    fillAvatar($("avatar"), state.me.label);
    let stored = null;
    try { stored = localStorage.getItem("ki-effort"); } catch { /* optional */ }
    state.effort = ["low", "medium", "high"].includes(stored) ? stored : state.me.default_effort;
    markTools();
    $("test-badge").hidden = !state.me.test_mode;
    let webStored = null;
    try { webStored = localStorage.getItem("ki-web"); } catch { /* optional */ }
    state.web = webStored !== "off";
    useChatModel(null);
    $("nav-schedules").hidden = !state.me.schedules;
    $("nav-house").hidden = !state.me.house;
    houseBadge(state.me.house_open);
    $("tools").addEventListener("click", () => { toolsMenu().catch(() => {}); });
    syncTopbar();
    renderNotices(state.me.setup_open
      ? [{ id: "setup", level: "warn", text: state.me.setup_open, action: { label: tr("Schritte anzeigen"), run: () => { openSetup().catch(() => {}); } } }, ...state.me.notices]
      : state.me.notices);
    renderNotices(limitNotices(state.me.limits), $("limit-notices"));
    if (state.me.overview_notice) pollOverview().catch(() => {});
    $("side-foot").classList.toggle("has-menu", accountEntries().length > 0);
    if (state.me.app_name) document.title = state.me.app_name;
    setTitle(idleTitle());
    showHello();
    readDrafts();
    syncDraft();
    await loadAll();
    document.addEventListener("visibilitychange", refreshWhenSeen);
    window.addEventListener("focus", refreshWhenSeen);
    setInterval(refreshWhenSeen, 45000);
    setInterval(pollRunning, 3000);
    setInterval(syncPresence, 5000);
    document.addEventListener("visibilitychange", syncPresence);
    window.addEventListener("pagehide", syncPresence);
    syncPresence();
    const [view, detail] = rememberedView();
    const again = rememberedActive();
    if (view === "settings" && narrowScreen()) await openSettings(detail);
    else if (view === "skills") await openSkills(["connectors", "skills"].includes(detail) ? detail : "all");
    else if (view === "schedules" && state.me.schedules) await openSchedules();
    else if (view === "servers" && state.me.servers) await openServers(["updates", "activity", "add"].includes(detail) ? detail : "overview");
    else if (view === "house" && state.me.house) await openHouse(detail);
    else if (view === "allchats") await openAllChats(["shared", "archived"].includes(detail) ? detail : "active");
    else if (view === "project" && projectOf(detail)) await openProject(detail);
    else if (again && state.chats.some((c) => c.id === again)) await selectChat(again);
    openFromNotification().then(showWaiting).catch(() => {});
    document.addEventListener("visibilitychange", () => { returnToWaiting().catch(() => {}); });
    openSharedFromAddress().catch(() => {});
    showWelcome().catch(() => {});
  } catch {
    $("who").textContent = tr("Nicht angemeldet");
  }
}

init();
