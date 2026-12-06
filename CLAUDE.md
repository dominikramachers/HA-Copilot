# HA Copilot: Hinweise für die Arbeit am Repository

Das Add-on liegt in `copilot/` (FastAPI, Vanilla-JS, SQLite). Tests: `cd copilot && python -m pytest -q`. Arbeit über Feature-Branch und Pull Request; gemergt und veröffentlicht wird vom Besitzer.

## Pull Requests tragen keine Version
Die Versionsnummer wählt der Besitzer beim Veröffentlichen. Ein Pull Request enthält deshalb **nirgends** eine Version: nicht im Titel, im Branch-Namen, im Tag, in der Beschreibung, im Commit, in `config.yaml`, im Changelog, in der Doku oder in Code-Kommentaren („ab 0.71.0“, „seit 0.70.3“ usw. gibt es nicht).
- **Neue Arbeit fließt in den offenen Pull Request:** Vor jedem Push den Stand auf GitHub prüfen (offene PRs, Merge-Status, letzte Veröffentlichung). Ist ein Pull Request offen und noch nicht gemergt, kommt die neue Änderung auf seinen Branch und in seine Beschreibung. Ein neuer Pull Request nur, wenn keiner offen ist, dann auf dem aktuellen `main`. Bestehende PRs werden nie geschlossen. So gibt es keine Merge-Konflikte.
- **Nicht anfassen:** `version` in `copilot/config.yaml` und `**Stand: …**` in `copilot/DOCS.md` bleiben auf der letzten Veröffentlichung.
- **Veröffentlichen (Besitzer):** Pull Request mergen, dann auf GitHub **Actions → Veröffentlichen → Run workflow** (Branch `main`; Version eintragen oder leer lassen und patch/minor/major wählen). Der Workflow `release.yml` trägt die Version über `tools/release.py` in `config.yaml`, `DOCS.md` (Stand), `CHANGELOG.md` und `news.json` ein, legt das Release `v<Version>` an und signiert den Agenten (`release-agent.yml`). Nichts davon gehört in einen Pull Request. Einmalig nötig ist das Secret `RELEASE_TOKEN` (SECURITY.md, „Veröffentlichen mit einem Klick“). Ein Release von Hand geht weiter: `python tools/release.py <Version>`, mergen, Tag `v<Version>` veröffentlichen (der Tag muss zu `version` in `config.yaml` passen).

## Jede sichtbare Änderung gehört in diese Dateien (ohne Version)
Für jede Änderung, die Nutzer bemerken, im selben Pull Request anpassen:
1. `copilot/CHANGELOG.md`: Abschnitt `## Unveröffentlicht` (ganz oben; gibt es ihn nicht, anlegen). Ausführlich, darf technisch sein; bei weiteren Änderungen den Abschnitt ergänzen.
2. `copilot/DOCS.md` (passende Abschnitte) und `docs/funktionen.md` nachziehen, ohne „ab x.y.z“.
3. **`copilot/app/news-next.json`: Eintrag zur Änderung** (Liste von Einträgen, neueste zuerst), `de` und `en`, in einfacher Sprache aus Sicht der KI („Ich kann jetzt …“), ohne Technik, Titel höchstens 40 und Text höchstens 220 Zeichen. Daraus macht das Release-Skript den Eintrag in `app/news.json` und damit das Fenster „Das ist neu“, das jede Person nach einem Update einmal sieht. `tests/test_welcome.py` prüft Länge und Fachwörter. `news.json` selbst bleibt im Pull Request unberührt.
4. Neue Texte in `copilot/app/static/*.js` und im Server immer über `tr()` und mit englischer Übersetzung (`app/locales/en-ui.json` bzw. `en.json`); `tests/test_i18n.py` prüft das.
