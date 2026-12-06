# HA Copilot: Hinweise für die Arbeit am Repository

Das Add-on liegt in `copilot/` (FastAPI, Vanilla-JS, SQLite). Tests: `cd copilot && python -m pytest -q`. Arbeit über Feature-Branch und Pull Request; gemergt und veröffentlicht wird vom Besitzer.

## Pull Requests sind nicht an Versionen gebunden
- **Kein Versionsbezug im Namen:** Weder Titel noch Branch-Name noch Tag eines Pull Requests nennen eine Version (also nicht „0.70.3: …“, nicht `…-0703`). Der Titel beschreibt, was sich ändert.
- **Neue Arbeit fließt in den nächsten Pull Request:** Vor jedem Push den Stand auf GitHub prüfen (offene PRs, Merge-Status, letzte Veröffentlichung). Ist ein Pull Request offen und noch nicht gemergt, kommt die neue Änderung auf seinen Branch und in seine Beschreibung. Ein neuer Pull Request nur, wenn keiner offen ist, und dann auf dem aktuellen `main`; bestehende PRs werden nie geschlossen. So gibt es keine Merge-Konflikte.
- **Die Versionspflege bleibt im Pull Request**, denn das Release liest `version:` aus `copilot/config.yaml`, und die Tests verlangen, dass der erste Eintrag in `news.json` zur Version in `config.yaml` passt. Gehört eine Änderung zu einem offenen, unveröffentlichten Pull Request, ergänzt sie dessen Abschnitt in `CHANGELOG.md` und dessen Eintrag in `news.json`, statt die Version noch einmal hochzuzählen. Erst wenn der Besitzer gemergt und veröffentlicht hat, zählt die nächste Änderung hoch.

## Jede Änderung ist ein Release
Für jede Änderung, die Nutzer bemerken, gehören zusammen und werden im selben Pull Request angepasst (liegt schon ein offener, unveröffentlichter Pull Request mit einer neuen Version vor, gilt dessen Version weiter, siehe oben):
1. `copilot/config.yaml` (`version`) hochzählen.
2. `copilot/CHANGELOG.md`: neuer Abschnitt `## <Version>` (ausführlich, darf technisch sein).
3. `copilot/DOCS.md`: `**Stand: <Version>.**`; passende Abschnitte und `docs/funktionen.md` nachziehen.
4. **`copilot/app/news.json`: Eintrag für dieselbe Version** (neueste zuerst), `de` und `en`, in einfacher Sprache aus Sicht der KI („Ich kann jetzt …“), ohne Technik, Titel höchstens 40 und Text höchstens 220 Zeichen. Daraus entsteht das Fenster „Das ist neu“, das jede Person nach einem Update einmal sieht. `tests/test_welcome.py` schlägt fehl, wenn der Eintrag fehlt oder Fachwörter enthält.
5. Neue Texte in `copilot/app/static/*.js` und im Server immer über `tr()` und mit englischer Übersetzung (`app/locales/en-ui.json` bzw. `en.json`); `tests/test_i18n.py` prüft das.
