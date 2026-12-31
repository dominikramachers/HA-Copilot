"use strict";
// Seite „Haus“: Befunde des Haus-Checks ansehen, erklären oder beheben lassen (im Chat) und ignorieren; dazu der Reiter
// „Änderungen“ mit dem Protokoll dessen, was die KI an Home Assistant geändert hat (vergleichen und zurücknehmen).
// Befunde und Einträge kommen als Fakten vom Server (house.py, changes.py); die Sätze dazu entstehen hier.

const houseUi = {
  data: null, filter: "all", ignoring: "", open: new Set(), busy: false, error: "",
  tab: "check", log: null, logError: "", kind: "all", actor: "", diffs: new Map(), undoing: 0,
};

const HOUSE_KINDS = {
  automation: () => tr("Automation"), script: () => tr("Skript"), scene: () => tr("Szene"), dashboard: () => tr("Dashboard"),
  resource: () => tr("Ressource"), file: () => tr("Datei"), other: () => tr("Befehl"),
};
const HOUSE_KIND_FILTERS = [
  ["all", () => tr("Alle"), null],
  ["automation", () => tr("Automationen"), ["automation"]],
  ["script", () => tr("Skripte & Szenen"), ["script", "scene"]],
  ["dashboard", () => tr("Dashboards"), ["dashboard"]],
  ["file", () => tr("Dateien"), ["file", "resource"]],
  ["other", () => tr("Sonstiges"), ["other"]],
];

const HOUSE_SEVERITY = {
  urgent: () => tr("Dringend"),
  check: () => tr("Prüfen"),
  cleanup: () => tr("Aufräumen"),
  hint: () => tr("Hinweis"),
};

function houseBadge(count) {
  const badge = $("house-count");
  badge.textContent = count ? String(count) : "";
  badge.hidden = !count;
}

function houseTime(seconds) {
  return new Date(seconds * 1000).toLocaleString(kiLocale, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

function houseTitle(f) {
  if (f.kind === "device") return f.count < f.total ? tr("{0} teilweise nicht erreichbar", f.name) : tr("{0} nicht erreichbar", f.name);
  if (f.kind === "loose") return trn(f.count, "1 Entität ohne Gerät nicht erreichbar", "{0} Entitäten ohne Gerät nicht erreichbar");
  if (f.kind === "orphan") return trn(f.count, "1 verwaister Eintrag ({0})", "{0} verwaiste Einträge ({1})", f.name);
  if (f.kind === "battery") return tr("Batterie schwach: {0}", f.name);
  if (f.kind === "automation") return tr("Automation „{0}“ ist fehlgeschlagen", f.name);
  if (f.kind === "update") return tr("Update verfügbar: {0}", f.name);
  return f.name;
}

function houseText(f) {
  if (f.kind === "device") {
    const parts = [trn(f.count, "1 Entität nicht verfügbar.", "{0} Entitäten nicht verfügbar.")];
    if (f.integration) parts.push(tr("Integration: {0}.", f.integration));
    if (f.area) parts.push(tr("Bereich: {0}.", f.area));
    return parts.join(" ");
  }
  if (f.kind === "loose") return tr("Integration: {0}.", f.name);
  if (f.kind === "orphan") return tr("Keine Integration liefert diese Einträge mehr.");
  if (f.kind === "battery") return f.level == null ? tr("Meldet eine schwache Batterie.") : tr("Noch {0} % geladen.", f.level);
  if (f.kind === "automation") {
    const when = f.when ? tr("Letzter Lauf {0}.", houseTime(f.when)) : "";
    return [when, f.error ? tr("Fehler: {0}", f.error) : ""].filter(Boolean).join(" ");
  }
  if (f.kind === "repair") return tr("Home Assistant meldet eine Reparatur ({0}).", f.integration);
  if (f.kind === "update") return `${f.installed || "?"} → ${f.latest || "?"}`;
  return "";
}

// Legt die Frage in einen neuen Chat; gesendet wird erst, wenn die Person es selbst tut.
function houseAsk(f, fix) {
  const lines = [
    fix ? tr("Behebe diesen Befund aus dem Haus-Check: {0}", houseTitle(f)) : tr("Erkläre mir diesen Befund aus dem Haus-Check: {0}", houseTitle(f)),
    houseText(f),
  ];
  if (f.entities?.length) lines.push(tr("Betroffene Entitäten: {0}", f.entities.join(", ")));
  lines.push(fix
    ? tr("Prüfe zuerst die Ursache, schlage mir dann die Änderung vor und führe sie erst nach meiner Freigabe aus.")
    : tr("Sieh dir Zustände, Verlauf und Protokoll an und nenne die wahrscheinliche Ursache. Ändere nichts."));
  startNew();
  $("input").value = lines.filter(Boolean).join("\n");
  autosize();
  stashDraft();
}

function houseButton(label, className, run) {
  const b = node("button", className, label);
  b.type = "button";
  b.addEventListener("click", run);
  return b;
}

async function houseIgnore(id, ignore, days = 0) {
  try {
    houseUi.data = await api("api/house/ignore", { method: "POST", body: JSON.stringify({ id, ignore, days }) });
  } catch (err) {
    toast(errorText(err, tr("Das hat nicht geklappt.")));
  }
  houseUi.ignoring = "";
  renderHouse();
}

async function houseCheckNow() {
  if (houseUi.busy) return;
  houseUi.busy = true;
  renderHouse();
  try {
    houseUi.data = await api("api/house/check", { method: "POST" });
    houseUi.error = "";
  } catch (err) {
    toast(errorText(err, tr("Die Prüfung hat nicht geklappt.")));
  }
  houseUi.busy = false;
  renderHouse();
}

function houseCard(f, data) {
  const card = node("article", "house-card");
  const body = node("div", "house-body");
  const head = node("div", "house-head");
  head.append(node("span", `house-sev ${f.severity}`, HOUSE_SEVERITY[f.severity]()), node("h3", "", houseTitle(f)));
  body.append(head, node("p", "house-text", houseText(f)));
  if (f.ignored) {
    body.append(node("p", "house-text", f.ignored_until ? tr("Ignoriert bis {0}.", houseTime(f.ignored_until)) : tr("Dauerhaft ignoriert.")));
  }
  if (f.entities?.length && f.kind !== "automation" && f.kind !== "update") {
    const details = node("details", "house-entities");
    details.open = houseUi.open.has(f.id);
    details.addEventListener("toggle", () => { if (details.open) houseUi.open.add(f.id); else houseUi.open.delete(f.id); });
    details.append(node("summary", "", tr("Betroffene Entitäten")), node("p", "", f.entities.join(", ") + (f.count > f.entities.length ? " …" : "")));
    body.append(details);
  }
  const actions = node("div", "house-actions");
  if (data.can_explain) actions.append(houseButton(tr("Erklären"), "house-btn", () => houseAsk(f, false)));
  if (data.can_fix && f.kind !== "update" && !f.ignored) actions.append(houseButton(tr("Beheben"), "house-btn primary", () => houseAsk(f, true)));
  if (data.level === "manage") {
    if (f.ignored) {
      actions.append(houseButton(tr("Wieder anzeigen"), "house-btn quiet", () => { houseIgnore(f.id, false); }));
    } else if (houseUi.ignoring === f.id) {
      actions.append(
        houseButton(tr("7 Tage ignorieren"), "house-btn", () => { houseIgnore(f.id, true, 7); }),
        houseButton(tr("Dauerhaft"), "house-btn", () => { houseIgnore(f.id, true); }),
        houseButton(tr("Abbrechen"), "house-btn quiet", () => { houseUi.ignoring = ""; renderHouse(); }),
      );
    } else {
      actions.append(houseButton(tr("Ignorieren"), "house-btn quiet", () => { houseUi.ignoring = f.id; renderHouse(); }));
    }
  }
  card.append(body, actions);
  return card;
}

function houseFine(data) {
  const ok = data.ok || {};
  const missing = data.missing || [];
  const lines = [];
  if (ok.batteries) {
    const low = ok.battery_lowest;
    lines.push(low ? tr("Batterien ab {0} % aufwärts in Ordnung (niedrigste: {1} {2} %)", ok.battery_limit, low.name, low.level) : tr("Keine schwachen Batterien"));
  }
  if (ok.repairs && !missing.includes("repairs")) lines.push(tr("Keine Reparaturen"));
  if (ok.updates) lines.push(tr("Keine offenen Updates"));
  if (!lines.length) return null;
  const section = node("section", "house-fine");
  section.append(node("h3", "", tr("In Ordnung")));
  const list = node("ul", "");
  for (const line of lines) list.append(node("li", "", line));
  section.append(list);
  return section;
}

function houseTabs() {
  const bar = node("div", "skills-bar");
  const tabs = node("div", "skills-tabs");
  tabs.setAttribute("role", "tablist");
  for (const [id, label] of [["check", tr("Haus-Check")], ["changes", tr("Änderungen")]]) {
    const tab = houseButton(label, "skills-tab", () => { showHouseTab(id).catch(() => {}); });
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", String(houseUi.tab === id));
    tabs.append(tab);
  }
  bar.append(tabs);
  return bar;
}

async function showHouseTab(tab) {
  houseUi.tab = tab;
  rememberDetail(tab);
  renderHouse();
  if (tab === "changes") await loadHouseLog();
}

async function loadHouseLog() {
  try {
    houseUi.log = await api("api/house/changes");
    houseUi.logError = "";
  } catch (err) {
    houseUi.logError = errorText(err, tr("Die Änderungen sind gerade nicht abrufbar."));
  }
  houseUi.diffs.clear();
  if (state.view === "house") renderHouse();
}

function houseChangeTitle(c) {
  const kind = (HOUSE_KINDS[c.kind] || HOUSE_KINDS.other)();
  const name = c.name || tr("Standard");
  if (c.action === "created") return tr("{0} „{1}“ neu angelegt", kind, name);
  if (c.action === "deleted") return tr("{0} „{1}“ gelöscht", kind, name);
  if (c.action === "undo") return tr("{0} „{1}“ zurückgesetzt", kind, name);
  if (c.action === "other") return tr("Befehl ausgeführt: {0}", name);
  return tr("{0} „{1}“ geändert", kind, name);
}

async function houseCompare(c) {
  if (houseUi.diffs.has(c.id)) {
    houseUi.diffs.delete(c.id);
    renderHouse();
    return;
  }
  houseUi.diffs.set(c.id, null);
  renderHouse();
  try {
    const diff = await api(`api/house/changes/${c.id}`);
    if (houseUi.diffs.has(c.id)) houseUi.diffs.set(c.id, diff);
  } catch (err) {
    houseUi.diffs.delete(c.id);
    toast(errorText(err, tr("Der Vergleich hat nicht geklappt.")));
  }
  renderHouse();
}

async function houseUndo(c) {
  const name = c.name || tr("Standard");
  const sub = c.action === "created"
    ? tr("„{0}“ wird gelöscht. Der heutige Stand bleibt im Protokoll, du kannst ihn von dort zurückholen.", name)
    : tr("„{0}“ bekommt wieder den Stand von vor dieser Änderung. Der heutige Stand bleibt im Protokoll.", name);
  if (!(await openSheet({ title: tr("Änderung zurücknehmen?"), sub, ok: tr("Zurücknehmen"), danger: c.action === "created" }))) return;
  houseUi.undoing = c.id;
  renderHouse();
  const send = (force) => api(`api/house/changes/${c.id}/undo`, { method: "POST", body: JSON.stringify({ force }) });
  try {
    let result = await send(false);
    if (result.changed_since) {
      const sure = await openSheet({
        title: tr("Seither geändert"), ok: tr("Überschreiben"), danger: true,
        sub: tr("An „{0}“ wurde seither noch etwas geändert. Beim Zurücknehmen geht diese spätere Änderung verloren; sie bleibt im Protokoll.", name),
      });
      result = sure ? await send(true) : null;
    }
    if (result) {
      houseUi.log = result;
      houseUi.diffs.clear();
      toast(tr("Zurückgenommen."));
    }
  } catch (err) {
    toast(errorText(err, tr("Das hat nicht geklappt.")));
  }
  houseUi.undoing = 0;
  renderHouse();
}

function houseDiff(c, diff) {
  const box = node("div", "house-diff");
  if (!diff) {
    box.append(node("p", "house-text", tr("Lade …")));
    return box;
  }
  if (diff.already) box.append(node("p", "house-text", tr("Der Stand ist schon wieder wie vor dieser Änderung.")));
  else if (diff.changed_since) box.append(node("p", "house-warn", tr("Seither wurde daran noch etwas geändert.")));
  if (!diff.lines.length) {
    box.append(node("p", "house-text", tr("Kein Unterschied im Inhalt.")));
    return box;
  }
  const code = node("pre", "");
  code.tabIndex = 0;
  code.setAttribute("aria-label", tr("Vergleich: entfernte Zeilen beginnen mit −, neue mit +"));
  for (const line of diff.lines) {
    const type = line.startsWith("+") ? "add" : line.startsWith("-") ? "del" : line.startsWith("@") ? "gap" : "";
    code.append(node("span", type, type === "gap" ? "···" : line));
  }
  box.append(code);
  if (diff.cut) box.append(node("p", "house-text", tr("Gekürzt: Der Vergleich ist länger.")));
  return box;
}

function houseChangeCard(c, log) {
  const card = node("article", "house-card");
  const body = node("div", "house-body");
  const head = node("div", "house-head");
  head.append(node("h3", "", houseChangeTitle(c)));
  const meta = [houseTime(c.ts), c.actor];
  if (c.undone_at) meta.push(tr("zurückgenommen von {0}", c.undone_by));
  body.append(head, node("p", "house-text", meta.join(" · ")));
  const actions = node("div", "house-actions");
  if (log.can_compare) {
    const [show, hide] = c.action === "other" ? [tr("Details"), tr("Details schließen")] : [tr("Vergleichen"), tr("Vergleich schließen")];
    const compare = houseButton(houseUi.diffs.has(c.id) ? hide : show, "house-btn", () => { houseCompare(c).catch(() => {}); });
    compare.setAttribute("aria-expanded", String(houseUi.diffs.has(c.id)));
    actions.append(compare);
  }
  if (c.chat_id && state.chats.some((chat) => chat.id === c.chat_id)) actions.append(houseButton(tr("Chat öffnen"), "house-btn quiet", () => { selectChat(c.chat_id).catch(() => {}); }));
  if (log.can_undo && c.undoable && !c.undone_at) {
    const undo = houseButton(tr("Zurücknehmen"), "house-btn quiet", () => { houseUndo(c).catch(() => {}); });
    undo.disabled = houseUi.undoing === c.id;
    actions.append(undo);
  }
  card.append(body, actions);
  if (houseUi.diffs.has(c.id)) card.append(houseDiff(c, houseUi.diffs.get(c.id)));
  return card;
}

function houseChipBar(chips, active, pick) {
  const bar = node("div", "skills-cats house-filters");
  for (const [key, label] of chips) {
    const chip = houseButton(label, "skills-cat", () => { pick(key); renderHouse(); });
    chip.setAttribute("aria-pressed", String(active === key));
    bar.append(chip);
  }
  return bar;
}

function renderHouseLog(wrap) {
  const log = houseUi.log;
  skillHead(wrap, tr("Haus"), tr("Was die KI in Home Assistant geändert hat, und wie du zurückkommst."));
  wrap.append(houseTabs());
  if (!log) {
    wrap.append(node("p", "skills-status", houseUi.logError || tr("Lade …")));
    return;
  }
  if (houseUi.logError) wrap.append(node("p", "house-warn", houseUi.logError));
  if (!log.changes.length) {
    wrap.append(node("p", "house-empty", tr("Noch keine Änderungen. Festgehalten wird, was die KI von jetzt an ändert.")));
    return;
  }
  if (!log.can_compare) wrap.append(node("p", "skills-status", tr("Inhalte vergleichen kann nur, wer Home Assistant ändern darf.")));
  const kinds = HOUSE_KIND_FILTERS.filter(([key, , members]) => !members || key === houseUi.kind || log.changes.some((c) => members.includes(c.kind)));
  wrap.append(houseChipBar(kinds.map(([key, label]) => [key, label()]), houseUi.kind, (key) => { houseUi.kind = key; }));
  const actors = [...new Set(log.changes.map((c) => c.actor))];
  if (actors.length > 1) {
    wrap.append(houseChipBar([["", tr("Alle Personen")], ...actors.map((a) => [a, a])], houseUi.actor, (key) => { houseUi.actor = key; }));
  }
  const members = HOUSE_KIND_FILTERS.find(([key]) => key === houseUi.kind)[2];
  const shown = log.changes.filter((c) => (!members || members.includes(c.kind)) && (!houseUi.actor || c.actor === houseUi.actor));
  const list = node("div", "house-list");
  for (const c of shown) list.append(houseChangeCard(c, log));
  if (!shown.length) list.append(node("p", "house-empty", tr("Hier gibt es gerade nichts.")));
  wrap.append(list);
}

function renderHouse() {
  const wrap = $("house-wrap");
  const data = houseUi.data;
  wrap.replaceChildren();
  if (houseUi.tab === "changes") {
    renderHouseLog(wrap);
    return;
  }
  const check = houseButton(houseUi.busy ? tr("Prüfe …") : tr("Jetzt prüfen"), "pill ghost", () => { houseCheckNow(); });
  check.disabled = houseUi.busy || !data;
  skillHead(wrap, tr("Haus"), tr("Wo es in Home Assistant gerade hakt. Geprüft wird ohne KI und ohne etwas zu ändern."), check);
  wrap.append(houseTabs());
  if (!data) {
    wrap.append(node("p", "skills-status", houseUi.error || tr("Lade …")));
    return;
  }
  const status = [data.checked_at ? tr("Zuletzt geprüft: {0}.", houseTime(data.checked_at)) : tr("Noch nicht geprüft.")];
  status.push(trn(data.interval_hours, "Automatisch jede Stunde.", "Automatisch alle {0} Stunden."));
  if (data.level !== "manage") status.push(tr("Du kannst die Befunde nur ansehen."));
  wrap.append(node("p", "skills-status", status.join(" ")));
  if (data.failed) wrap.append(node("p", "house-warn", tr("Die letzte Prüfung ist fehlgeschlagen; du siehst den Stand davor.")));
  const missing = { devices: tr("Gerätenamen"), automations: tr("Automationsläufe"), repairs: tr("Reparaturen") };
  if (data.missing?.length) wrap.append(node("p", "house-warn", tr("Nicht abrufbar war: {0}.", data.missing.map((m) => missing[m] || m).join(", "))));

  const open = data.findings.filter((f) => !f.ignored);
  houseBadge(open.length);
  const ignored = data.findings.filter((f) => f.ignored);
  const chips = [["all", tr("Alle"), open.length]];
  for (const [key, label] of Object.entries(HOUSE_SEVERITY)) chips.push([key, label(), open.filter((f) => f.severity === key).length]);
  chips.push(["ignored", tr("Ignoriert"), ignored.length]);
  const bar = node("div", "skills-cats house-filters");
  for (const [key, label, count] of chips) {
    if (!count && key !== "all" && key !== houseUi.filter) continue;
    const chip = houseButton(`${label} ${count}`, "skills-cat", () => { houseUi.filter = key; renderHouse(); });
    chip.setAttribute("aria-pressed", String(houseUi.filter === key));
    bar.append(chip);
  }
  wrap.append(bar);

  const shown = houseUi.filter === "ignored" ? ignored : open.filter((f) => houseUi.filter === "all" || f.severity === houseUi.filter);
  const list = node("div", "house-list");
  for (const f of shown) list.append(houseCard(f, data));
  if (!shown.length && data.checked_at) list.append(node("p", "house-empty", houseUi.filter === "all" ? tr("Nichts zu tun: Der Haus-Check hat nichts gefunden.") : tr("Hier gibt es gerade nichts.")));
  wrap.append(list);
  const fine = houseFine(data);
  if (fine) wrap.append(fine);
}

async function openHouse(tab = "check") {
  if (!state.me?.house) return;
  setView("house");
  detachRun();
  releaseRecent();
  state.activeId = null;
  rememberActive();
  state.newProject = null;
  state.heldUnread = null;
  renderSide();
  closeMenu();
  setTitle(tr("Haus"));
  houseUi.filter = "all";
  houseUi.kind = "all";
  houseUi.actor = "";
  houseUi.tab = tab === "changes" ? "changes" : "check";
  rememberDetail(houseUi.tab);
  houseUi.ignoring = "";
  houseUi.error = "";
  renderHouse();
  try {
    houseUi.data = await api("api/house");
  } catch (err) {
    houseUi.data = null;
    houseUi.error = errorText(err, tr("Der Haus-Check ist gerade nicht erreichbar."));
  }
  if (state.view !== "house") return;
  renderHouse();
  $("house").scrollTop = 0;
  if (houseUi.tab === "changes") await loadHouseLog();
}
