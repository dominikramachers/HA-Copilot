"use strict";
// Linux-Server (ab 0.60.4): Übersicht, Aktivität und „Server hinzufügen“ (Installationsskript mit allen Angaben).
// Nutzt die Hilfen aus app.js ($, node, icon, api, tr, toast, state, skillHead, errorText, ago, kiLocale, setView …).
//
// Die Seite zeigt nur, was der Hub im Add-on weiß. Ein neuer Server erscheint als „Ausstehend“ und wird erst nach der
// Bestätigung hier für die KI nutzbar. Das Skript enthält einen frischen Registrierungsschlüssel, die Adresse des Hubs
// und den Fingerabdruck der Hub-CA; der Hub hält es nur im Arbeitsspeicher (nie auf der Platte), solange der Schlüssel gilt.

const srvUi = {
  tab: "overview",            // overview | updates | activity | add
  data: null,                 // Antwort von api/servers
  activity: null,
  filter: { server: "", kind: "", days: 7 },
  form: { hub: "", name: "", hours: 24, uses: 1, changes: true, autoUpdate: true, signedOnly: true },
  script: null,               // { script, filename, expires, uses }
  busy: false,
  status: "",
  editing: false,             // Name wird gerade geändert: Aktualisierung pausiert
  open: new Set(),            // Kennungen der aufgeklappten Server (bleibt bei der Aktualisierung erhalten)
  timer: 0,
  last: 0,                    // Zeitpunkt der letzten Aktualisierung (ms)
  live: null,                 // { keys, state, tab }: Teile des Reiters „Server hinzufügen“, die sich von selbst erneuern
};

const SRV_STATUS = {
  online: ["●", () => tr("Online")],
  degraded: ["▲", () => tr("Eingeschränkt")],
  offline: ["○", () => tr("Offline")],
  pending: ["◆", () => tr("Ausstehend")],
  blocked: ["⊘", () => tr("Gesperrt")],
};

function initServers() {
  const button = $("nav-servers");
  if (!button) return;
  button.hidden = !state.me?.servers;
  if (button.dataset.bound) return;
  button.dataset.bound = "1";
  button.addEventListener("click", () => { openServers().catch(() => {}); });
}

function srvStop() {
  clearInterval(srvUi.timer);
  srvUi.timer = 0;
}

async function openServers(tab = "overview") {
  if (!state.me?.servers) return;
  setView("servers");
  rememberDetail(tab);
  detachRun();
  releaseRecent();
  state.activeId = null;
  rememberActive();
  state.newProject = null;
  state.heldUnread = null;
  renderSide();
  closeMenu();
  setTitle(tr("Server"));
  srvUi.tab = ["overview", "updates", "activity", "add"].includes(tab) ? tab : "overview";
  srvUi.status = "";
  srvUi.script = null;
  srvUi.editing = false;
  renderServers();
  await srvLoad();
  srvStop();
  // Alle 15 Sekunden; solange ein Skript angezeigt wird und auf seinen Server wartet, alle 5 Sekunden.
  srvUi.timer = setInterval(() => {
    if (state.view !== "servers" || document.hidden) return;
    const waiting = srvUi.tab === "add" && srvUi.script;
    if (waiting || Date.now() - srvUi.last >= 14000) srvLoad(true).catch(() => {});
  }, 5000);
  $("servers").scrollTop = 0;
}

async function srvLoad(quiet = false) {
  srvUi.last = Date.now();
  try {
    srvUi.data = await api("api/servers");
    if (!srvUi.form.hub) srvUi.form.hub = srvUi.data.hub.address || location.hostname || "";
    if (srvUi.tab === "activity") await srvLoadActivity(true);
    if (srvUi.tab === "updates") await srvPlansFetch();
  } catch (err) {
    if (!quiet) srvUi.status = errorText(err, tr("Die Server sind gerade nicht erreichbar."));
  }
  if (state.view !== "servers") return;
  // Im Reiter „Server hinzufügen“ bleibt das Formular unangetastet; nur Schlüsselliste, Skriptstatus und Zähler erneuern sich.
  if (quiet && srvUi.tab === "add") srvRefreshAdd();
  else if (!(quiet && srvUi.editing)) renderServers();
}

function srvRefreshAdd() {
  const live = srvUi.live;
  if (!live || !live.keys.isConnected || !srvUi.data) return;
  srvFillKeys(live.keys);
  if (live.state.isConnected) srvFillScriptState(live.state);
  const tab = live.tab;
  if (tab?.isConnected) {
    tab.querySelector(".srv-count")?.remove();
    const pending = srvUi.data.summary?.pending || 0;
    if (pending) tab.append(node("span", "srv-count", String(pending)));
  }
}

async function srvLoadActivity(skipRender = false) {
  const q = new URLSearchParams({ days: String(srvUi.filter.days) });
  if (srvUi.filter.server) q.set("server", srvUi.filter.server);
  if (srvUi.filter.kind) q.set("kind", srvUi.filter.kind);
  try { srvUi.activity = (await api(`api/servers/activity?${q}`)).items; } catch (err) { srvUi.status = errorText(err, tr("Die Aktivität ist gerade nicht erreichbar.")); }
  if (!skipRender && state.view === "servers") renderServers();
}

function srvTime(iso) {
  try { return new Date(iso).toLocaleString(kiLocale, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }); } catch { return ""; }
}

function srvAgo(iso) {
  const ms = Date.parse(iso || "");
  return Number.isFinite(ms) ? ago(ms / 1000) : tr("noch nie");
}

function srvDuration(seconds) {
  if (!Number.isFinite(seconds)) return "–";
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (days) return tr("{0} Tage {1} Std.", days, hours);
  if (hours) return tr("{0} Std. {1} Min.", hours, minutes);
  return tr("{0} Min.", minutes);
}

function srvBadge(status) {
  const [glyph, label] = SRV_STATUS[status] || SRV_STATUS.offline;
  const badge = node("span", `srv-badge ${status}`);
  badge.append(node("span", "srv-glyph", glyph), node("span", "", label()));
  return badge;
}

async function srvAct(path, method, body, done) {
  try {
    await api(path, { method, ...(body ? { body: JSON.stringify(body) } : {}) });
    if (done) toast(done);
  } catch (err) {
    toast(errorText(err, tr("Das hat nicht geklappt.")));
  }
  await srvLoad();
}

// ------------------------------------------------------------- Seite

// Kurzer Hinweis oben im Reiter (Beschreibung, optional mit der wichtigsten Aktion rechts). Auch vom Reiter „Automatische Updates“ genutzt.
function srvHero(wrap, text, ...buttons) {
  const hero = node("section", "srv-hero");
  hero.append(node("p", "srv-hero-text", text));
  if (buttons.length) {
    const box = node("div", "srv-hero-buttons");
    box.append(...buttons);
    hero.append(box);
  }
  wrap.append(hero);
  return hero;
}

function srvHeroButton(label, glyph, run, primary = true) {
  const b = node("button", `pill ${primary ? "primary" : "ghost"}`);
  b.type = "button";
  b.append(icon(glyph), node("span", "", label));
  b.addEventListener("click", run);
  return b;
}

function renderServers() {
  const wrap = $("servers-wrap");
  wrap.replaceChildren();
  skillHead(wrap, tr("Server"), tr("Deine Linux-Server melden sich hier von selbst. Die KI sieht sie an und ändert etwas nur nach deiner Freigabe im Chat."));
  wrap.lastElementChild.classList.add("with-tile", "srv-head");
  wrap.lastElementChild.prepend(tile("server"));

  const bar = node("div", "skills-bar");
  const tabs = node("div", "skills-tabs srv-tabs");
  tabs.setAttribute("role", "tablist");
  const pending = srvUi.data?.summary?.pending || 0;
  for (const [id, label, glyph] of [["overview", tr("Übersicht"), "chart"], ["updates", tr("Automatische Updates"), "refresh"], ["activity", tr("Aktivität"), "pulse"], ["add", tr("Server hinzufügen"), "plus"]]) {
    const tab = node("button", "skills-tab srv-tab");
    tab.append(icon(glyph), node("span", "", label));
    tab.type = "button";
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-selected", String(srvUi.tab === id));
    if (id === "overview" && pending) tab.append(node("span", "srv-count", String(pending)));
    if (id === "overview") srvUi.overviewTab = tab;
    tab.addEventListener("click", () => {
      srvUi.tab = id;
      srvUi.status = "";
      srvUi.editing = false;
      rememberDetail(id);
      renderServers();
      if (id === "activity") srvLoadActivity().catch(() => {});
      if (id === "updates") srvPlansFetch().then(() => { if (state.view === "servers" && srvUi.tab === "updates") renderServers(); });
    });
    tabs.append(tab);
  }
  bar.append(tabs);
  wrap.append(bar);

  const status = node("p", "skills-status", srvUi.status);
  status.setAttribute("role", "status");
  wrap.append(status);

  if (!srvUi.data) {
    if (!srvUi.status) wrap.append(node("p", "skills-status", tr("Wird geladen …")));
    return;
  }
  if (srvUi.tab === "activity") renderServerActivity(wrap);
  else if (srvUi.tab === "updates") renderServerUpdates(wrap);
  else if (srvUi.tab === "add") renderServerAdd(wrap);
  else renderServerOverview(wrap);
}

// ------------------------------------------------------------- Übersicht

function renderServerOverview(wrap) {
  const { servers, summary } = srvUi.data;
  srvHero(wrap, tr("So geht es deinen Servern auf einen Blick. Neue Server erscheinen hier zuerst als „Ausstehend“, bis du sie bestätigst."),
    srvHeroButton(tr("Server hinzufügen"), "plus", () => { srvUi.tab = "add"; srvUi.status = ""; rememberDetail("add"); renderServers(); }));
  const tiles = node("div", "srv-tiles");
  for (const key of ["online", "degraded", "offline", "pending", "blocked"]) {
    const tile = node("div", `srv-tile ${key}`);
    tile.append(node("b", "", String(summary[key] || 0)), srvBadge(key));
    tiles.append(tile);
  }
  wrap.append(tiles);

  const pending = servers.filter((s) => s.status === "pending");
  if (pending.length) {
    const box = node("section", "srv-pending");
    box.append(node("h3", "", tr("Ausstehend: wartet auf deine Bestätigung")));
    box.append(node("p", "srv-note", tr("Diese Server haben sich gemeldet, aber noch niemand hat sie bestätigt. Erst danach darf die KI sie ansehen. Bestätige nur Server, die du kennst.")));
    for (const s of pending) box.append(serverCard(s));
    wrap.append(box);
  }

  const rest = servers.filter((s) => s.status !== "pending");
  if (!servers.length) {
    const empty = node("div", "sched-empty");
    empty.append(node("p", "", tr("Noch kein Server gemeldet.")), node("p", "sched-note", tr("Unter „Server hinzufügen“ bekommst du ein Skript, das du auf dem Server ausführst.")));
    wrap.append(empty);
    return;
  }
  if (rest.length) {
    const list = node("div", "srv-list");
    for (const s of rest) list.append(serverCard(s));
    wrap.append(list);
  }
}

function srvFact(label, value, bad) {
  const dt = node("dt", "", label);
  const dd = node("dd", bad ? "bad" : "", value);
  return [dt, dd];
}

function srvDot(status) {
  const dot = node("span", `srv-dot ${status}`);
  dot.setAttribute("aria-hidden", "true");
  return dot;
}

function serverCard(s) {
  const info = s.info || {};
  const [, statusLabel] = SRV_STATUS[s.status] || SRV_STATUS.offline;
  // Ein Eintrag pro Server, aufklappbar. Was aufgeklappt war, bleibt es bei der regelmäßigen Aktualisierung (srvUi.open).
  const card = node("details", `srv-card ${s.status}`);
  card.open = srvUi.open.has(s.id) || s.state === "pending";
  card.addEventListener("toggle", () => { if (card.open) srvUi.open.add(s.id); else srvUi.open.delete(s.id); });

  const sum = node("summary", "srv-sum");
  const name = node("h3", "srv-name", s.name);
  const state = node("span", "srv-state", statusLabel());
  sum.append(srvDot(s.status), name, state);
  const meta = [s.ip, s.status === "offline" ? `${tr("Letzte Meldung")}: ${s.last_seen_at ? srvAgo(s.last_seen_at) : tr("noch nie")}` : info.os].filter(Boolean).join(" · ");
  if (meta) sum.append(node("span", "srv-meta", meta));
  const chips = node("span", "srv-chips");
  for (const text of s.reasons || []) chips.append(node("span", "srv-chip bad", text));
  for (const text of s.hints || []) chips.append(node("span", "srv-chip warn", text));
  if (chips.childNodes.length) sum.append(chips);
  sum.append(node("span", "srv-chevron"));
  card.append(sum);

  const body = node("div", "srv-body");
  const facts = node("dl", "srv-facts");
  const add = (label, value, bad) => { if (value !== "" && value != null) facts.append(...srvFact(label, String(value), bad)); };
  add(tr("Adresse"), s.ip || "–");
  add(tr("System"), info.os || "–");
  add(tr("Laufzeit"), info.uptime_s != null ? srvDuration(info.uptime_s) : "–");
  if (info.load1 != null) add(tr("Last"), `${info.load1} / ${info.cpus || "?"} ${tr("Kerne")}`, info.cpus && info.load1 > info.cpus * 1.5);
  if (info.mem_used_pct != null) add(tr("Arbeitsspeicher"), `${Math.round(info.mem_used_pct)} %`, info.mem_used_pct >= 90);
  if (info.disk_worst_pct != null) add(tr("Fester Speicher"), `${Math.round(info.disk_worst_pct)} % ${info.disk_worst_mount || ""}`.trim(), info.disk_worst_pct >= 90);
  if (info.failed_units != null) add(tr("Fehlgeschlagene Dienste"), info.failed_units ? `${info.failed_units}: ${(info.failed_unit_names || []).join(", ")}` : tr("keine"), info.failed_units > 0);
  if (info.updates != null) add(tr("Updates"), info.updates === 0 ? tr("keine") : String(info.updates));
  if (info.reboot_required) add(tr("Neustart"), tr("erforderlich"), true);
  add(tr("Letzte Meldung"), s.last_seen_at ? srvAgo(s.last_seen_at) : tr("noch nie"));
  if (info.agent_version) add(tr("Agent"), s.update?.available ? `${info.agent_version} → ${s.update.available}` : info.agent_version);
  if (s.update?.mode && s.status !== "offline") add(tr("Aktualisierung des Agenten"), SRV_UPDATE_MODES()[s.update.mode] || s.update.mode);
  if (s.update?.failed) add(tr("Zurückgenommen"), tr("Fassung {0}: {1}", s.update.failed, s.update.reason || tr("Der Agent ist nicht angelaufen.")), true);
  if (s.autoupdate && s.status !== "pending") add(tr("Automatische Updates"), srvAuBrief(s.autoupdate), ["attention", "failed"].includes(s.autoupdate.last?.status));
  if (s.cert_days != null) add(tr("Zertifikat"), s.cert_days < 0 ? tr("abgelaufen") : tr("gültig noch {0} Tage", s.cert_days), s.cert_days < 30);
  // Was die lokale Richtlinie auf dem Server erlaubt: nicht über die App änderbar
  if (s.status !== "pending" && s.status !== "offline" && s.status !== "blocked") add(tr("Änderungen"), info.operate ? tr("erlaubt, nur nach deiner Freigabe") : tr("nur lesen (lokale Richtlinie)"));
  body.append(facts);

  const foot = node("div", "sched-foot");
  const button = (label, cls, run) => {
    const b = node("button", `pill ${cls}`, label);
    b.type = "button";
    b.addEventListener("click", run);
    return b;
  };
  if (s.state === "pending") {
    foot.append(
      button(tr("Ablehnen"), "ghost", () => srvAct(`api/servers/${s.id}`, "DELETE", null, tr("Der Server wurde abgelehnt."))),
      button(tr("Bestätigen"), "primary", () => srvAct(`api/servers/${s.id}/confirm`, "POST", null, tr("Bestätigt. Die KI darf diesen Server jetzt ansehen."))),
    );
  } else {
    const live = s.status === "online" || s.status === "degraded";
    if (live) foot.append(button(tr("Untersuchen"), "primary", () => srvInvestigate(s)));
    if (live && s.update?.available && s.update.mode !== "off") {
      foot.append(button(tr("Agent aktualisieren"), "ghost", () => srvAct(`api/servers/${s.id}/update`, "POST", null, tr("Die Aktualisierung läuft. Der Agent meldet sich gleich wieder."))));
    }
    if (s.state === "active") foot.append(button(tr("Automatische Updates"), "ghost", () => srvAuOpen(s)));
    if (live) foot.append(button(tr("Zertifikat erneuern"), "ghost", () => srvAct(`api/servers/${s.id}/renew`, "POST", null, tr("Die Erneuerung des Zertifikats wurde angestoßen."))));
    foot.append(button(tr("Umbenennen"), "ghost", () => srvRename(body, foot, s)));
    if (s.state === "blocked") foot.append(button(tr("Entsperren"), "ghost", () => srvAct(`api/servers/${s.id}/unblock`, "POST", null, tr("Entsperrt."))));
    else foot.append(button(tr("Sperren"), "ghost", () => srvAct(`api/servers/${s.id}/block`, "POST", null, tr("Gesperrt. Der Server wird getrennt."))));
    let armed = 0;
    const remove = button(tr("Entfernen"), "ghost", () => {
      if (!armed) {
        remove.textContent = tr("Wirklich entfernen?");
        remove.classList.add("danger");
        armed = setTimeout(() => { armed = 0; remove.textContent = tr("Entfernen"); remove.classList.remove("danger"); }, 3500);
        return;
      }
      clearTimeout(armed);
      srvAct(`api/servers/${s.id}`, "DELETE", null, tr("Der Server wurde entfernt."));
    });
    foot.append(remove);
  }
  body.append(foot);
  card.append(body);
  return card;
}

function srvAuBrief(a) {
  if (a.running) return SRV_AU_PHASES()[a.running.phase] || tr("läuft");
  const parts = [];
  if (a.plan) parts.push(tr("Plan {0}", a.plan.name));
  if (a.plan?.paused) parts.push(tr("im Plan pausiert"));
  else if (a.plan && !a.plan.enabled) parts.push(tr("Plan aus"));
  else if (a.enabled) {
    parts.push(a.mode === "all" ? tr("alle Updates") : tr("nur Sicherheit"));
    parts.push(a.skip_next ? tr("nächster Lauf wird übersprungen") : tr("nächster Lauf {0}", srvAuWhen(a.next_run)));
  } else parts.push(tr("aus"));
  if (a.last && ["attention", "failed", "partial"].includes(a.last.status)) parts.push(a.last.summary);
  return parts.join(" · ");
}

const SRV_UPDATE_MODES = () => ({ auto: tr("automatisch"), manual: tr("auf Knopfdruck"), off: tr("aus (lokale Richtlinie)") });

// Öffnet einen neuen Chat mit einer Vorlage; abgeschickt wird erst, wenn du es willst.
function srvInvestigate(s) {
  startNew();
  const input = $("input");
  input.value = tr("Untersuche den Server „{0}“: Prüfe Last, Speicher, Festplatten, Dienste, Protokolle und Updates, und sag mir, was auffällt. Ändere nichts ohne meine Freigabe.", s.name);
  input.dispatchEvent(new Event("input", { bubbles: true }));
  input.focus();
}

function srvRename(body, foot, s) {
  srvUi.editing = true;
  const input = node("input", "field srv-rename");
  input.value = s.name;
  input.maxLength = 120;
  input.setAttribute("aria-label", tr("Name des Servers"));
  const save = async () => {
    const value = input.value.trim();
    srvUi.editing = false;
    if (value && value !== s.name) await srvAct(`api/servers/${s.id}`, "PATCH", { name: value }, tr("Umbenannt."));
    else renderServers();
  };
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") { event.preventDefault(); save(); }
    if (event.key === "Escape") { srvUi.editing = false; renderServers(); }
  });
  input.addEventListener("blur", save);
  foot.before(input);
  input.focus();
  input.select();
}

// ------------------------------------------------------------- Aktivität

const SRV_KINDS = () => [["", tr("Alle Arten")], ["read", tr("Lesen")], ["change", tr("Änderungen")], ["event", tr("Ereignisse")]];
const SRV_DAYS = () => [[1, tr("Letzte 24 Stunden")], [7, tr("Letzte 7 Tage")], [30, tr("Letzte 30 Tage")], [90, tr("Letzte 90 Tage")]];

function renderServerActivity(wrap) {
  srvHero(wrap, tr("Was auf deinen Servern passiert ist: was die KI angesehen oder geändert hat und was die automatischen Updates gemacht haben."));
  const filter = node("div", "skills-filter srv-filter");
  const select = (label, options, current, set) => {
    const el = node("select", "field");
    el.setAttribute("aria-label", label);
    for (const [value, text] of options) {
      const o = node("option", "", text);
      o.value = String(value);
      o.selected = String(value) === String(current);
      el.append(o);
    }
    el.addEventListener("change", () => { set(el.value); srvLoadActivity().catch(() => {}); });
    return el;
  };
  filter.append(
    select(tr("Server"), [["", tr("Alle Server")], ...srvUi.data.servers.map((s) => [s.id, s.name])], srvUi.filter.server, (v) => { srvUi.filter.server = v; }),
    select(tr("Art"), SRV_KINDS(), srvUi.filter.kind, (v) => { srvUi.filter.kind = v; }),
    select(tr("Zeitraum"), SRV_DAYS(), srvUi.filter.days, (v) => { srvUi.filter.days = Number(v); }),
  );
  wrap.append(filter);

  const items = srvUi.activity;
  if (!items) { wrap.append(node("p", "skills-status", tr("Wird geladen …"))); return; }
  if (!items.length) { wrap.append(node("p", "srv-note", tr("Keine Einträge im gewählten Zeitraum."))); return; }
  const list = node("ol", "srv-log");
  for (const item of items) {
    const row = node("li", `srv-log-row ${item.result || ""}`);
    const top = node("div", "srv-log-top");
    top.append(
      node("span", "srv-log-time", srvTime(item.ts)),
      node("span", `srv-kind ${item.kind}`, (SRV_KINDS().find(([k]) => k === item.kind) || ["", item.kind])[1]),
      node("b", "", item.server_name || tr("Hub")),
    );
    if (item.result && item.result !== "ok") top.append(node("span", `srv-result ${item.result}`, srvResult(item.result)));
    row.append(top, node("p", "srv-log-text", item.summary));
    const more = [item.command && `${tr("Aufruf")}: ${item.command}`, item.actor && `${tr("Von")}: ${item.actor}`, item.detail].filter(Boolean);
    if (more.length) row.append(node("p", "srv-log-more", more.join(" · ")));
    list.append(row);
  }
  wrap.append(list);
  wrap.append(node("p", "sched-note", tr("Das Protokoll wird 90 Tage aufbewahrt.")));
}

function srvResult(result) {
  return { denied: tr("Abgelehnt"), error: tr("Fehler"), pending: tr("Ausstehend"), offline: tr("Offline") }[result] || result;
}

// ------------------------------------------------------------- Server hinzufügen

// Kopiert das Skript; gibt zurück, ob es geklappt hat (der Knopf zeigt das selbst an, bei Misserfolg gibt es einen Hinweis).
async function srvCopy(text, input) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    try {
      input.focus();
      input.select();
      if (document.execCommand("copy")) return true;
    } catch { /* weiter zum Hinweis */ }
    toast(tr("Zum Kopieren Strg+C drücken."));
    return false;
  }
}

function srvDownload(script) {
  const blob = new Blob([script.script], { type: "text/x-shellscript" });
  const url = URL.createObjectURL(blob);
  const link = node("a");
  link.href = url;
  link.download = script.filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

async function srvCreateScript() {
  const form = srvUi.form;
  srvUi.busy = true;
  srvUi.status = "";
  renderServers();
  try {
    const result = await api("api/servers/install-script", {
      method: "POST",
      body: JSON.stringify({ hub: form.hub.trim(), name: form.uses === 1 ? form.name.trim() : "", hours: form.hours, max_uses: form.uses, changes: form.changes, auto_update: form.autoUpdate, signed_updates: form.signedOnly }),
    });
    srvUi.script = { ...result, uses: form.uses };
    await srvLoad(true);
  } catch (err) {
    srvUi.status = errorText(err, tr("Das Skript konnte nicht erstellt werden."));
  }
  srvUi.busy = false;
  renderServers();
}

function renderServerAdd(wrap) {
  const { hub, keys } = srvUi.data;
  const form = srvUi.form;
  srvHero(wrap, tr("Du bekommst ein Skript mit allem, was der Server braucht: Adresse, Schlüssel und Prüfsummen. Führe es auf dem Server als root aus. Danach erscheint der Server hier als „Ausstehend“, und du bestätigst ihn."));
  const card = node("section", "srv-add");
  if (!hub.agents.length) {
    card.append(node("p", "srv-reasons", tr("In diesem Add-on ist keine Programmdatei des Agenten enthalten. Bitte das Add-on neu bauen oder aktualisieren.")));
    wrap.append(card);
    return;
  }

  const fields = node("div", "srv-form");
  const field = (label, el, hint) => {
    const box = node("label", "srv-field");
    box.append(node("span", "sheet-label", label), el);
    if (hint) box.append(node("small", "srv-hint", hint));
    return box;
  };
  const address = node("input", "field");
  address.value = form.hub;
  address.placeholder = "ha.example.lan";
  address.autocomplete = "off";
  address.spellcheck = false;
  address.addEventListener("input", () => { form.hub = address.value; });
  const name = node("input", "field");
  name.value = form.uses === 1 ? form.name : "";
  name.disabled = form.uses !== 1;
  name.maxLength = 63;
  name.placeholder = tr("z. B. web01");
  name.autocomplete = "off";
  name.addEventListener("input", () => { form.name = name.value; });
  const hours = node("select", "field");
  for (const [value, text] of [[1, tr("1 Stunde")], [24, tr("24 Stunden")], [168, tr("7 Tage")], [336, tr("14 Tage")]]) {
    const o = node("option", "", text);
    o.value = String(value);
    o.selected = value === form.hours;
    hours.append(o);
  }
  hours.addEventListener("change", () => { form.hours = Number(hours.value); });
  const uses = node("input", "field");
  uses.type = "number";
  uses.min = "1";
  uses.max = "100";
  uses.value = String(form.uses);
  uses.addEventListener("change", () => {
    form.uses = Math.max(1, Math.min(100, Math.floor(Number(uses.value) || 1)));
    renderServers();
  });
  const changes = node("select", "field");
  for (const [value, text] of [[true, tr("Ja, nach meiner Freigabe im Chat")], [false, tr("Nein, nur lesen")]]) {
    const o = node("option", "", text);
    o.value = String(value);
    o.selected = value === form.changes;
    changes.append(o);
  }
  changes.addEventListener("change", () => { form.changes = changes.value === "true"; });
  const autoUpdate = node("select", "field");
  for (const [value, text] of [[true, tr("Ja, automatisch")], [false, tr("Nein, nur auf Knopfdruck")]]) {
    const o = node("option", "", text);
    o.value = String(value);
    o.selected = value === form.autoUpdate;
    autoUpdate.append(o);
  }
  autoUpdate.addEventListener("change", () => { form.autoUpdate = autoUpdate.value === "true"; });
  const signedOnly = node("select", "field");
  for (const [value, text] of [[true, tr("Ja, nur signierte Programme")], [false, tr("Nein, jedes Programm vom Hub")]]) {
    const o = node("option", "", text);
    o.value = String(value);
    o.selected = value === form.signedOnly;
    signedOnly.append(o);
  }
  signedOnly.addEventListener("change", () => { form.signedOnly = signedOnly.value === "true"; });
  fields.append(
    field(tr("Adresse des Hubs"), address, tr("So erreichen die Server diesen Home-Assistant-Rechner. Der Port {0} wird ergänzt.", hub.port)),
    field(tr("Name des Servers (optional)"), name, form.uses === 1 ? tr("Sonst gilt der Hostname.") : tr("Bei mehreren Servern gilt jeweils der Hostname.")),
    field(tr("Das Skript gilt"), hours, tr("Danach ist der Schlüssel im Skript ungültig.")),
    field(tr("Für wie viele Server"), uses, tr("Der Schlüssel wird nach so vielen Anmeldungen ungültig.")),
    field(tr("Darf die KI dort etwas ändern?"), changes, tr("Das legt nur die Starteinstellung auf dem Server fest. Danach entscheidet allein die Datei /etc/copilot-agent/policy auf dem Server.")),
    field(tr("Soll sich der Agent selbst aktualisieren?"), autoUpdate, tr("Neue Fassungen aus diesem Add-on spielt der Agent dann selbst ein, ohne neues Skript. Das Zertifikat erneuert er in jedem Fall von selbst.")),
  );
  if (hub.signed) {
    fields.append(field(tr("Aktualisierungen nur mit Signatur?"), signedOnly, tr("Dann nimmt der Agent nur Programme an, die vom Release signiert sind. Wer das Add-on kontrolliert, kann so keine anderen Programme auf den Server bringen.")));
  } else {
    card.append(node("p", "srv-note", tr("Die Agenten-Programme in diesem Add-on sind nicht signiert. Server nehmen Aktualisierungen deshalb ohne Signaturprüfung an. Wie du das änderst, steht in SECURITY.md.")));
  }
  card.append(fields);

  const make = node("button", "pill primary small", srvUi.busy ? tr("Wird erstellt …") : tr("Skript erstellen"));
  make.type = "button";
  make.disabled = srvUi.busy || !form.hub.trim();
  make.addEventListener("click", () => { srvCreateScript(); });
  address.addEventListener("input", () => { make.disabled = srvUi.busy || !address.value.trim(); });
  card.append(make);
  wrap.append(card);

  const keysHost = node("section", "srv-keys");
  srvUi.live = { keys: keysHost, state: null, tab: srvUi.overviewTab };
  if (srvUi.script) wrap.append(renderScriptResult(srvUi.script, hub));
  srvFillKeys(keysHost);
  wrap.append(keysHost);

  const finger = node("section", "srv-keys");
  finger.append(node("h3", "", tr("Sicherheit")), node("p", "srv-note", tr("Der Agent baut die Verbindung selbst auf und prüft den Hub über diesen Fingerabdruck. Wenn sich der Fingerabdruck ändert, ist die CA neu erzeugt worden und alle Server müssen neu angemeldet werden.")));
  finger.append(node("code", "srv-print", hub.fingerprint || "–"));
  wrap.append(finger);
}

function srvFillKeys(host) {
  const keys = srvUi.data?.keys || [];
  host.replaceChildren(node("h3", "", tr("Gültige Schlüssel")));
  const active = keys.filter((k) => k.active);
  if (!active.length) {
    host.append(node("p", "srv-note", tr("Zurzeit gibt es keinen gültigen Schlüssel. Für jedes neue Skript entsteht ein neuer.")));
    return;
  }
  for (const k of active) {
    const row = node("div", "srv-key");
    const text = node("div", "srv-key-text");
    const joined = (k.servers || []).map((x) => x.name);
    const line = tr("{0} von {1} genutzt · gültig bis {2} · erstellt von {3}", k.uses, k.max_uses, srvTime(k.expires_at), k.created_by || "–");
    text.append(node("b", "", k.label || tr("Installationsskript")), node("small", "", joined.length ? `${line} · ${tr("angemeldet")}: ${joined.join(", ")}` : line));
    if (!k.has_script) text.append(node("small", "srv-hint", tr("Das Skript ist nicht mehr abrufbar (das Add-on wurde neu gestartet). Widerrufe den Schlüssel und erstelle ein neues.")));
    const buttons = node("div", "srv-key-buttons");
    if (k.has_script) {
      const show = node("button", "pill ghost", tr("Skript anzeigen"));
      show.type = "button";
      show.addEventListener("click", () => srvShowScript(k.id));
      buttons.append(show);
    }
    const revoke = node("button", "pill ghost", tr("Widerrufen"));
    revoke.type = "button";
    revoke.addEventListener("click", () => srvAct(`api/servers/keys/${k.id}`, "DELETE", null, tr("Der Schlüssel ist widerrufen.")));
    buttons.append(revoke);
    row.append(text, buttons);
    host.append(row);
  }
}

// Ein früher erstelltes Skript noch einmal zeigen, solange sein Schlüssel gilt (der Hub hält es im Arbeitsspeicher).
async function srvShowScript(keyId) {
  try {
    const found = await api(`api/servers/keys/${encodeURIComponent(keyId)}/script`);
    srvUi.script = { ...found };
    srvUi.status = "";
  } catch (err) {
    srvUi.status = errorText(err, tr("Das Skript konnte nicht geladen werden."));
    await srvLoad(true).catch(() => {});
  }
  renderServers();
  $("servers").scrollTop = 0;
}

// Was ist aus dem Skript geworden? Wartet es noch, hat sich ein Server gemeldet, ist der Schlüssel verbraucht?
function srvFillScriptState(host) {
  const script = srvUi.script;
  host.replaceChildren();
  if (!script) return;
  const key = (srvUi.data?.keys || []).find((k) => k.id === script.key_id);
  const joined = (key?.servers || []);
  let text;
  if (!key) text = tr("Dieser Schlüssel ist nicht mehr bekannt.");
  else if (joined.length) {
    const names = joined.map((x) => x.name).join(", ");
    text = key.active ? tr("{0} von {1} Servern angemeldet: {2}. Das Skript gilt noch für weitere.", key.uses, key.max_uses, names) : tr("Angemeldet: {0}. Der Schlüssel ist verbraucht.", names);
  } else if (key.active) text = tr("Wartet darauf, dass der Server das Skript ausführt …");
  else text = tr("Der Schlüssel gilt nicht mehr (abgelaufen oder widerrufen).");
  const line = node("p", key && joined.length ? "srv-script-state done" : "srv-script-state", text);
  line.setAttribute("role", "status");
  host.append(line);
  if (joined.some((x) => x.state === "pending")) {
    const go = node("button", "pill primary small", tr("Zur Übersicht und bestätigen"));
    go.type = "button";
    go.addEventListener("click", () => { srvUi.tab = "overview"; srvUi.script = null; rememberDetail("overview"); renderServers(); });
    host.append(go);
  }
}

function renderScriptResult(script, hub) {
  const box = node("section", "srv-script");
  box.append(node("h3", "", tr("Dein Skript")));
  const stateHost = node("div", "srv-script-status");
  srvFillScriptState(stateHost);
  if (srvUi.live) srvUi.live.state = stateHost;
  box.append(stateHost);
  box.append(node("p", "srv-note", tr("Enthält einen geheimen Schlüssel für {0} Server, gültig bis {1}. Nicht weitergeben und nicht in Chats oder Tickets einfügen.", script.uses, srvTime(script.expires))));
  const area = node("textarea", "srv-code");
  area.readOnly = true;
  area.value = script.script;
  area.rows = 12;
  area.spellcheck = false;
  area.setAttribute("aria-label", tr("Installationsskript"));
  const buttons = node("div", "srv-script-buttons");
  // Nach dem Kopieren färbt sich der Knopf kurz grün und zeigt einen Haken („Kopiert“), wie beim Teilen-Link im Chat.
  const copy = node("button", "pill primary small srv-copy");
  copy.type = "button";
  const idle = node("span", "srv-copy-idle");
  idle.append(icon("copy"), node("span", "", tr("Kopieren")));
  const done = node("span", "srv-copy-done");
  done.setAttribute("aria-hidden", "true");
  done.append(icon("check"), node("span", "", tr("Kopiert")));
  const status = node("span", "sr-only");
  status.setAttribute("role", "status");
  copy.append(idle, done, status);
  let resetTimer = 0;
  copy.addEventListener("click", async () => {
    if (!(await srvCopy(script.script, area))) return;
    copy.classList.add("copied");
    status.textContent = tr("Skript kopiert.");
    clearTimeout(resetTimer);
    resetTimer = setTimeout(() => { copy.classList.remove("copied"); status.textContent = ""; }, 1800);
  });
  const download = node("button", "pill ghost small", tr("Herunterladen"));
  download.type = "button";
  download.prepend(icon("download"));
  download.addEventListener("click", () => srvDownload(script));
  buttons.append(copy, download);
  box.append(buttons, area);
  const how = node("p", "srv-note");
  how.append(tr("Auf dem Server als root ausführen:"), " ");
  how.append(node("code", "", `sudo bash ${script.filename}`));
  box.append(how, node("p", "srv-note", tr("Der Server muss {0} auf Port {1} erreichen (Firewall).", srvUi.form.hub.trim() || "–", hub.port)));
  return box;
}

// ------------------------------------------------------------- Automatische Updates (ab 0.68.0)
// Ein Fenster je Server: Schalter und Zeitplan, die Vorschau „Was wird beim nächsten Lauf installiert“ mit einem Kästchen je Paket,
// „Neu prüfen“, „Jetzt installieren“ und der Verlauf. Alles liegt im Hub; die KI im Chat kann hier nichts einstellen.

const SRV_AU_DAYS = () => [[7, tr("täglich")], [0, tr("Montag")], [1, tr("Dienstag")], [2, tr("Mittwoch")], [3, tr("Donnerstag")], [4, tr("Freitag")], [5, tr("Samstag")], [6, tr("Sonntag")]];
const SRV_AU_GRACE = [0, 1, 2, 3, 5, 7, 14];
const SRV_AU_PHASES = () => ({
  start: tr("Starte …"), check: tr("Prüfe die anstehenden Updates …"), prepare: tr("Bereite das Einspielen vor …"),
  install: tr("Installiere die Updates …"), verify: tr("Prüfe, ob alles weiterläuft …"),
});
const SRV_AU_STATUS = () => ({
  ok: [tr("Erledigt"), ""], partial: [tr("Teilweise"), "warn"], failed: [tr("Fehlgeschlagen"), "bad"], attention: [tr("Braucht Aufmerksamkeit"), "bad"],
  skipped: [tr("Übersprungen"), ""], running: [tr("Läuft"), ""],
});

const srvAu = { id: "", body: null, data: null, timer: 0, busy: false, error: "", armed: 0, open: {} };  // open: aufgeklappte Gruppen der Vorschau (überlebt das Neuzeichnen)

function srvAuWhen(iso) {
  // „2026-11-27T03:30“ ist die Ortszeit des Hubs: nicht in die Zeitzone des Browsers umrechnen
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}:\d{2})/.exec(iso || "");
  if (!m) return "";
  const day = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  let text = "";
  try { text = day.toLocaleDateString(kiLocale, { weekday: "short", day: "numeric", month: "short" }); } catch { text = `${m[3]}.${m[2]}.`; }
  return `${text}, ${m[4]}`;
}

async function srvAuOpen(s) {
  srvAu.id = s.id;
  srvAu.data = null;
  srvAu.open = {};
  srvAu.busy = false;
  srvAu.error = "";
  const closed = openSheet({
    title: tr("Automatische Updates"), sub: s.name, plain: true, wide: true,
    panel: (body) => { body.classList.add("srv-au"); srvAu.body = body; srvAuDraw(); srvAuLoad(); },
  });
  await closed;
  clearTimeout(srvAu.timer);
  clearTimeout(srvAu.armed);
  srvAu.body = null;
  srvAu.id = "";
  srvLoad(true).catch(() => {});
}

function srvAuPoll() {
  clearTimeout(srvAu.timer);
  if (srvAu.body && srvAu.data?.running) srvAu.timer = setTimeout(srvAuLoad, 2000);
}

async function srvAuLoad() {
  const id = srvAu.id;
  if (!id) return;
  try {
    const data = await api(`api/servers/${id}/autoupdate`);
    if (srvAu.id !== id) return;
    srvAu.data = data;
    srvAu.error = "";
  } catch (err) {
    if (srvAu.id !== id) return;
    srvAu.error = errorText(err, tr("Das hat nicht geklappt."));
  }
  srvAuDraw();
  srvAuPoll();
}

async function srvAuAct(path, method, body, done) {
  const id = srvAu.id;
  if (!id || srvAu.busy) return;
  srvAu.busy = true;
  srvAuDraw();
  try {
    const data = await api(`api/servers/${id}/autoupdate${path}`, { method, ...(body ? { body: JSON.stringify(body) } : {}) });
    if (done) toast(done);
    if (data && data.settings) { if (srvAu.id === id) srvAu.data = data; srvAu.error = ""; }
    else if (srvAu.id === id) { srvAu.busy = false; await srvAuLoad(); return; }
  } catch (err) {
    srvAu.error = errorText(err, tr("Das hat nicht geklappt."));
  }
  srvAu.busy = false;
  if (srvAu.id !== id) return;
  srvAuDraw();
  srvAuPoll();
}

// Was ein Klick auf das Kästchen eines Pakets bedeutet (an ↔ aus, „Dauerhaft“-Entscheidungen werden dabei zurückgenommen)
function srvAuDecision(item) {
  const on = item.status === "include";
  const once = item.override ? item.override.startsWith("once_") : true; // Vorgabe: nur beim nächsten Lauf
  let decision;
  if (on) decision = item.override && item.override.endsWith("include") ? "clear" : "exclude";
  else decision = item.status === "user_excluded" ? "clear" : "include";
  return { package: item.name, decision, once: decision === "clear" ? false : once };
}

function srvAuToggle(item) {
  srvAuAct("/package", "POST", srvAuDecision(item));
}

// „Alle auswählen“ einer Gruppe: sind schon alle dabei, nimmt das Kästchen alle heraus; sonst kommen die fehlenden dazu.
function srvAuToggleAll(items) {
  const allOn = items.every((i) => i.status === "include");
  const picked = allOn ? items : items.filter((i) => i.status !== "include");
  if (picked.length) srvAuAct("/packages", "POST", { packages: picked.map(srvAuDecision) });
}

function srvAuSwitch(checked, label, disabled, run) {
  const sw = node("button", "sched-switch");
  sw.type = "button";
  sw.setAttribute("role", "switch");
  sw.setAttribute("aria-checked", String(checked));
  sw.setAttribute("aria-label", label);
  sw.disabled = !!disabled;
  sw.append(node("span", "knob"));
  sw.addEventListener("click", run);
  return sw;
}

// Auswahlkästchen für „dabei oder nicht“ (Pakete, Server im Plan); Schalter bleiben für „an oder aus“.
function srvAuCheck(checked, label, disabled, run) {
  const box = node("input", "srv-check");
  box.type = "checkbox";
  box.checked = !!checked;
  box.disabled = !!disabled;
  box.setAttribute("aria-label", label);
  box.addEventListener("change", run);
  return box;
}

function srvAuSelect(label, options, value, onChange, disabled) {
  const wrap = node("label", "srv-au-field");
  wrap.append(node("span", "srv-au-label", label));
  const select = node("select", "field");
  for (const [val, text] of options) {
    const option = node("option", "", text);
    option.value = String(val);
    select.append(option);
  }
  select.value = String(value);
  select.disabled = !!disabled;
  select.addEventListener("change", () => onChange(select.value));
  wrap.append(select);
  return wrap;
}

function srvAuRow(item, d) {
  const row = node("li", `srv-au-item ${item.status}`);
  const locked = srvAu.busy || !!d.running || !d.can_change;
  const sw = srvAuCheck(item.status === "include", tr("{0} automatisch installieren", item.name), locked || !item.can_include, () => srvAuToggle(item));
  const main = node("div", "srv-au-main");
  const top = node("div", "srv-au-top");
  top.append(node("b", "srv-au-name", item.name));
  if (item.security) top.append(node("span", "srv-chip sec", tr("Sicherheit")));
  main.append(top, node("div", "srv-au-ver", `${item.installed || "?"} → ${item.candidate}`));
  for (const why of item.reasons || []) main.append(node("div", "srv-au-why" + (item.can_include ? "" : " hard"), why.text));
  if (item.override) {
    const decision = item.override.endsWith("exclude") ? "exclude" : "include";
    const scope = srvAuSelect(tr("Gilt"), [["once", tr("Nur diesmal")], ["always", tr("Dauerhaft")]], item.override.startsWith("once_") ? "once" : "always",
      (value) => srvAuAct("/package", "POST", { package: item.name, decision, once: value === "once" }), locked);
    scope.classList.add("srv-au-scope");
    main.append(scope);
  }
  row.append(sw, main);
  return row;
}

function srvAuGroup(title, note, items, d, open) {
  if (!items.length) return null;
  const box = node("details", "srv-au-group");
  box.open = title in srvAu.open ? srvAu.open[title] : open;
  box.addEventListener("toggle", () => { srvAu.open[title] = box.open; });
  const head = node("summary", "srv-au-ghead");
  head.append(node("span", "", title), node("span", "srv-count", String(items.length)));
  box.append(head);
  if (note) box.append(node("p", "srv-au-gnote", note));
  // Nur Pakete, die sich automatisch einspielen lassen (oder schon dabei sind), zählen für „Alle auswählen“
  const pickable = items.filter((i) => i.can_include || i.status === "include");
  if (pickable.length > 1) {
    const locked = srvAu.busy || !!d.running || !d.can_change;
    const on = pickable.filter((i) => i.status === "include").length;
    const label = node("label", "srv-au-all");
    const all = srvAuCheck(on === pickable.length, tr("Alle auswählen"), locked, () => srvAuToggleAll(pickable));
    all.indeterminate = on > 0 && on < pickable.length;
    label.append(all, node("span", "", tr("Alle auswählen")), node("span", "srv-hint", tr("{0} von {1} ausgewählt", on, pickable.length)));
    box.append(label);
  }
  const list = node("ul", "srv-au-list");
  for (const item of items) list.append(srvAuRow(item, d));
  box.append(list);
  return box;
}

// Fortschritt eines Laufs: die Schritte Prüfen → Vorbereiten → Installieren → Kontrollieren. Der Agent spielt alle Pakete in einem
// Zug ein und meldet dazwischen nichts, deshalb gibt es keine Prozentzahl je Paket: Beim Installieren läuft der Balken weiter,
// dazu stehen Schritt, Paketzahl und Laufzeit da.
const SRV_AU_STEPS = ["start", "check", "prepare", "install", "verify"];
const SRV_AU_STEP_PCT = { start: 4, check: 18, prepare: 38, install: 60, verify: 94 };

function srvAuElapsed(since) {
  const secs = Math.max(0, Math.round((Date.now() - Date.parse(since || "")) / 1000));
  if (!Number.isFinite(secs)) return "";
  return `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}`;
}

function srvAuProgress(running) {
  const phase = SRV_AU_PHASES()[running.phase] ? running.phase : "start";
  const check = running.kind === "check";  // nur „Neu prüfen“: kein Lauf mit Schritten
  const step = SRV_AU_STEPS.indexOf(phase) + 1;
  const box = node("section", "srv-au-progress");
  box.setAttribute("role", "status");
  const line = node("div", "srv-au-pline");
  line.append(node("b", "", SRV_AU_PHASES()[phase]));
  const elapsed = srvAuElapsed(running.since);
  if (elapsed) line.append(node("span", "srv-hint", elapsed));
  const bar = node("div", "srv-au-bar" + (check || phase === "install" ? " live" : ""));
  bar.setAttribute("role", "progressbar");
  bar.setAttribute("aria-valuemin", "0");
  bar.setAttribute("aria-valuemax", "100");
  bar.setAttribute("aria-label", tr("Fortschritt der Aktualisierung"));
  const fill = node("span", "srv-au-fill");
  if (check) {
    bar.classList.add("open");  // ohne Zahl: nur der laufende Streifen
  } else {
    const pct = SRV_AU_STEP_PCT[phase] || 4;
    bar.setAttribute("aria-valuenow", String(pct));
    fill.style.width = `${pct}%`;
  }
  bar.append(fill);
  box.append(line, bar);
  if (!check) {
    const bits = [tr("Schritt {0} von {1}", step, SRV_AU_STEPS.length)];
    if (running.total) bits.push(running.total === 1 ? tr("1 Paket") : tr("{0} Pakete", running.total));
    box.append(node("span", "srv-hint", bits.join(" · ")));
  }
  return box;
}

function srvAuOwnBox(d, locked) {
  const set = d.settings;
  const box = node("section", "srv-au-set");
  const head = node("div", "srv-au-switchrow");
  const label = node("div", "srv-au-switchtext");
  label.append(node("b", "", tr("Automatisch aktualisieren")),
    node("span", "srv-hint", set.mode === "all" ? tr("Systempakete und Sicherheitspatches werden zum geplanten Zeitpunkt eingespielt.") : tr("Sicherheitspatches werden zum geplanten Zeitpunkt eingespielt.")));
  head.append(label, srvAuSwitch(set.enabled, tr("Automatisch aktualisieren"), locked || (!set.enabled && (!d.can_change || d.denied_locally)),
    () => srvAuAct("", "PUT", { enabled: !set.enabled })));
  box.append(head);
  if (d.denied_locally) box.append(node("p", "srv-au-banner", tr("Auf dem Server ist die automatische Aktualisierung gesperrt (auto_update=deny in der lokalen Richtlinie). Das lässt sich nur dort ändern.")));
  else if (!d.can_change) box.append(node("p", "srv-au-banner", tr("Der Server erlaubt keine Änderungen (lokale Richtlinie ki_access=read). Ohne Erlaubnis dort kann ich nichts installieren.")));
  const grid = node("div", "srv-au-grid");
  grid.append(srvAuSelect(tr("Umfang"), [["security", tr("Nur Sicherheit")], ["all", tr("Alle Updates")]], set.mode, (v) => srvAuAct("", "PUT", { mode: v }), locked));
  grid.append(srvAuSelect(tr("Tag"), SRV_AU_DAYS(), set.weekday, (v) => srvAuAct("", "PUT", { weekday: Number(v) }), locked));
  const time = node("label", "srv-au-field");
  time.append(node("span", "srv-au-label", tr("Uhrzeit")));
  const input = node("input", "field");
  input.type = "time";
  input.value = set.at_time;
  input.disabled = locked;
  input.addEventListener("change", () => { if (/^\d\d:\d\d$/.test(input.value)) srvAuAct("", "PUT", { at_time: input.value }); });
  time.append(input);
  grid.append(time);
  grid.append(srvAuSelect(tr("Karenzzeit"), SRV_AU_GRACE.map((n) => [n, n ? tr("{0} Tage", n) : tr("keine")]), set.grace_days, (v) => srvAuAct("", "PUT", { grace_days: Number(v) }), locked));
  box.append(grid);
  box.append(node("p", "srv-hint", tr("Die Karenzzeit gilt nur für normale Updates: Sie müssen so lange verfügbar sein, bevor sie eingespielt werden. Sicherheitsupdates warten nie.")));
  if (set.enabled) {
    const next = node("div", "srv-au-next");
    next.append(node("span", "", d.skip_next ? tr("Nächster Lauf: {0} (wird übersprungen)", srvAuWhen(d.next_run)) : tr("Nächster Lauf: {0}", srvAuWhen(d.next_run))));
    const skip = node("button", "pill ghost small", d.skip_next ? tr("Wieder einplanen") : tr("Diesen Lauf überspringen"));
    skip.type = "button";
    skip.disabled = locked;
    skip.addEventListener("click", () => srvAuAct("/skip", "POST", { skip: !d.skip_next }));
    next.append(skip);
    box.append(next);
  } else {
    box.append(node("p", "srv-hint", tr("Ausgeschaltet: Es wird nichts automatisch installiert. Du kannst unten trotzdem prüfen und auf Abruf installieren.")));
  }
  const join = srvAuJoinRow(d, locked);
  if (join) box.append(join);
  return box;
}

function srvAuDraw() {
  const body = srvAu.body;
  if (!body) return;
  const top = body.scrollTop;
  const d = srvAu.data;
  body.replaceChildren();
  if (srvAu.error) body.append(node("p", "srv-au-banner bad", srvAu.error));
  if (!d) {
    if (!srvAu.error) body.append(node("p", "srv-note", tr("Wird geladen …")));
    return;
  }
  const locked = srvAu.busy || !!d.running;

  // 1. Läuft gerade etwas? Der Fortschritt steht ganz oben, damit man ihn nicht suchen muss
  if (d.running) body.append(srvAuProgress(d.running));

  // 2. Schalter und Zeitplan, oder der Hinweis auf den Updateplan, dem der Server folgt
  body.append(d.plan ? srvAuPlanBox(d, locked) : srvAuOwnBox(d, locked));

  // 3. Vorschau
  const pv = d.preview;
  const headRow = node("div", "srv-au-pvhead");
  const title = node("div", "srv-au-pvtitle");
  title.append(node("h4", "", tr("Beim nächsten Lauf")),
    node("span", "srv-hint", d.checked_at ? tr("Zuletzt geprüft: {0}", srvAgo(d.checked_at)) : tr("Noch nicht geprüft")));
  const recheck = node("button", "pill ghost small", tr("Neu prüfen"));
  recheck.type = "button";
  recheck.disabled = locked || !d.can_change;
  recheck.addEventListener("click", () => srvAuAct("/refresh", "POST", null));
  headRow.append(title, recheck);
  body.append(headRow);
  if (!pv) {
    body.append(node("p", "srv-note", tr("Tippe auf „Neu prüfen“. Ich lade die Paketlisten des Servers, prüfe jedes Paket und zeige dir, was ich einspielen würde und was nicht.")));
  } else {
    for (const why of pv.blocked || []) body.append(node("p", "srv-au-banner bad", tr("Wird nicht gestartet: {0}", why.text)));
    if (pv.reboot_required) body.append(node("p", "srv-au-banner", tr("Auf dem Server steht ein Neustart aus. Ich starte nie von selbst neu.")));
    if (pv.note) body.append(node("p", "srv-hint", pv.note));
    const by = (status) => pv.items.filter((i) => i.status === status);
    if (!pv.items.length) body.append(node("p", "srv-note", tr("Alles aktuell: Es steht nichts an.")));
    const parts = [
      srvAuGroup(tr("Wird installiert"), "", by("include"), d, true),
      srvAuGroup(tr("Zurückgehalten"), tr("Diese Pakete habe ich nicht für automatische Updates vorgesehen, damit nichts kaputtgeht. Mit dem Häkchen nimmst du sie dazu."), by("hold"), d, true),
      srvAuGroup(tr("Wartet (Karenzzeit)"), "", by("waiting"), d, false),
      srvAuGroup(tr("Normale Updates"), tr("Nicht im Umfang, weil nur Sicherheitsupdates eingestellt sind."), by("scope"), d, false),
      srvAuGroup(tr("Von dir ausgenommen"), "", by("user_excluded"), d, false),
    ];
    for (const part of parts) if (part) body.append(part);
    if (pv.more) body.append(node("p", "srv-hint", tr("Und {0} weitere, die hier nicht aufgeführt sind.", pv.more)));
    const count = by("include").length;
    const foot = node("div", "srv-au-foot");
    const go = node("button", "pill primary", tr("Jetzt installieren ({0})", count));
    go.type = "button";
    go.disabled = locked || !d.can_change || !count || d.denied_locally || (pv.blocked || []).length > 0;
    go.addEventListener("click", () => {
      if (!srvAu.armed) {
        go.textContent = tr("Wirklich jetzt installieren?");
        go.classList.add("danger");
        srvAu.armed = setTimeout(() => { srvAu.armed = 0; srvAuDraw(); }, 4000);
        return;
      }
      clearTimeout(srvAu.armed);
      srvAu.armed = 0;
      srvAuAct("/run", "POST", null, tr("Die Aktualisierung läuft. Du kannst das Fenster schließen."));
    });
    foot.append(go, node("span", "srv-hint", tr("Spielt genau die Pakete ein, die oben unter „Wird installiert“ stehen.")));
    body.append(foot);
  }

  // 4. Verlauf
  if (d.runs?.length) {
    const history = node("section", "srv-au-history");
    history.append(node("h4", "", tr("Verlauf")), node("p", "srv-hint", tr("Hier stehen die alten Versionen, falls du ein Paket zurücksetzen möchtest.")));
    const list = node("ul", "srv-au-runs");
    for (const run of d.runs) {
      const [text, tone] = (SRV_AU_STATUS()[run.status] || SRV_AU_STATUS().ok);
      const li = node("li", "srv-au-run");
      const line = node("div", "srv-au-runtop");
      line.append(node("span", `srv-chip ${tone}`, text), node("span", "srv-log-time", srvTime(run.finished_at || run.started_at)));
      if (run.trigger === "manual") line.append(node("span", "srv-kind", tr("auf Abruf")));
      if (run.reboot) line.append(node("span", "srv-chip warn", tr("Neustart erforderlich")));
      li.append(line, node("p", "srv-au-runtext", run.summary || ""));
      if (run.new_failed?.length) li.append(node("p", "srv-au-why hard", tr("Neu fehlgeschlagen: {0}", run.new_failed.join(", "))));
      if (run.installed?.length || run.detail) {
        const more = node("details", "srv-au-more");
        more.append(node("summary", "", run.installed?.length ? tr("{0} Pakete anzeigen", run.installed.length) : tr("Einzelheiten")));
        if (run.installed?.length) {
          const pkgs = node("ul", "srv-au-pkgs");
          for (const p of run.installed) pkgs.append(node("li", "", `${p.name}: ${p.from || "?"} → ${p.to}`));
          more.append(pkgs);
        }
        if (run.detail) more.append(node("pre", "srv-au-detail", run.detail));
        li.append(more);
      }
      list.append(li);
    }
    history.append(list);
    body.append(history);
  }
  body.scrollTop = top;
}
