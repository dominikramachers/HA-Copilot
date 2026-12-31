<p align="center">
  <img src="copilot/app/static/logo-full.png" alt="HA Copilot" width="140">
</p>

<h1 align="center">HA Copilot</h1>

<p align="center">
  <b>Dein eigener KI-Chat als Add-on für Home Assistant</b><br>
  Claude (optional auch ChatGPT) in der Seitenleiste: Smarthome bedienen und umbauen, Dateien und Bilder erzeugen, recherchieren, Server und GitHub im Blick.
</p>

<p align="center">
  <a href="https://github.com/dominikramachers/HA-Copilot/releases"><img src="https://img.shields.io/github/v/release/dominikramachers/HA-Copilot?style=flat-square&color=4c8df6" alt="Release"></a>
  <a href="https://github.com/dominikramachers/HA-Copilot/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/dominikramachers/HA-Copilot/ci.yml?branch=main&style=flat-square&label=Pr%C3%BCfung" alt="Prüfung"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-Add--on-41BDF5?style=flat-square&logo=homeassistant&logoColor=white" alt="Home Assistant Add-on">
  <img src="https://img.shields.io/badge/Sprache-DE%20%7C%20EN-4c8df6?style=flat-square" alt="Deutsch und Englisch">
  <a href="LICENSE"><img src="https://img.shields.io/github/license/dominikramachers/HA-Copilot?style=flat-square" alt="Lizenz MIT"></a>
</p>

<p align="center">
  <a href="#-einblicke">Einblicke</a> ·
  <a href="#-funktionen">Funktionen</a> ·
  <a href="#-installation">Installation</a> ·
  <a href="#-zugang-zu-claude">Zugang zu Claude</a> ·
  <a href="#-datenschutz-und-sicherheit">Sicherheit</a> ·
  <a href="#-dokumentation">Dokumentation</a> ·
  <a href="copilot/CHANGELOG.md">Changelog</a>
</p>

---

*In short: a self-hosted Claude chat UI for Home Assistant (Ingress panel, per-user chats, projects, attachments, optional public domain with Entra ID sign-in). The interface is available in German (default) and English (option `look.language`).*

> **Inoffizielles Projekt.** Nicht von Anthropic oder Nabu Casa. „Claude“ ist eine Marke von Anthropic.

## 🎯 Wozu

Die KI soll dort arbeiten, wo das Zuhause ist: mit den Geräten und Dashboards aus Home Assistant, mit deinen Dateien und Projekten, getrennt je Benutzer und auf deinem eigenen System. Was sich auswirkt, etwa im Smarthome oder beim Mergen eines Pull Requests, bestätigst du vorher.

## 📸 Einblicke

![HA Copilot in Home Assistant: Seitenleiste, Dashboard und Chat](docs/screenshots/ha-copilot-im-panel.png)

| Seitenleiste und Dashboard | Dunkel | Handy |
|---|---|---|
| ![Home Assistant mit Dashboard und HA Copilot in der Seitenleiste](docs/screenshots/ha-seitenleiste-dashboard.png) | ![HA Copilot in Home Assistant, dunkel](docs/screenshots/ha-copilot-im-panel-dunkel.png) | ![Chat auf dem Handy](docs/screenshots/chat-handy.png) |
| **Sprechen mit der KI** | **Deep Research** | **Chat teilen** |
| ![Sprachgespräch mit der leuchtenden Partikel-Kugel](docs/screenshots/sprachchat.png) | ![Deep-Research-Bericht mit Quellenliste und Hinweis zu entfernten Quellen](docs/screenshots/deep-research-bericht.png) | ![Fenster „Chat teilen“ mit Link](docs/screenshots/chat-teilen.png) |
| **Inkognito-Chat** | **Projektkontext mit Originalen** | **Gedächtnis mit Herkunft** |
| ![Inkognito-Chat](docs/screenshots/inkognito.png) | ![Projektkontext mit Original und KI-Notiz](docs/screenshots/projekt-wissen.png) | ![Gedächtnis mit Projektbereich und Herkunft der Einträge](docs/screenshots/gedaechtnis-projekt.png) |

*Die Bilder zeigen eine Test-Instanz von Home Assistant mit Demo-Geräten und Beispiel-Chats, keine echten Daten. Wie sie entstanden sind, steht in [docs/screenshots/README.md](docs/screenshots/README.md).*

## ✨ Funktionen

| | Bereich | Was geht |
|---|---|---|
| 🏠 | **Home Assistant** | Rechtestufen je Benutzer (nichts, lesen, ausführen, ändern), Dashboards, Automationen und eigene Karten bearbeiten, Rückfrage vor Änderungen, Sicherung alter Fassungen, Sperrliste für gefährliche Befehle |
| 💬 | **Chat** | Live-Antworten mit Markdown, Tabellen, Codeblöcken und HTML-Vorschau; Antworten laufen auf dem Server weiter; Nachrichten bearbeiten; Entwürfe je Chat |
| ✅ | **Freigaben** | Rückfragen auf jedem Gerät beantworten, Hinweis aufs Handy, „im Chat immer“ für Routineschritte |
| 🗂️ | **Projekte** | Anweisungen und Kontext je Projekt, Originaldateien bleiben erhalten, Wissen aus den anderen Chats |
| 🧠 | **Gedächtnis** | merkt sich Wesentliches, sucht in früheren Chats, Herkunft je Eintrag, „Rückgängig“, Aufräumen auf Knopfdruck |
| 📄 | **Dateien und Bilder** | Word, Excel, PowerPoint, PDF und Skripte erzeugen und bearbeiten; Grafiken als SVG, Fotos über OpenAI oder Google |
| 🧪 | **Code und Demo-Ansicht** | Berechnungen in einer abgeschotteten Sandbox, Oberflächen im Browser ausprobieren mit Bildschirmfotos |
| 🌐 | **Web und Recherche** | Websuche, Seiten lesen, optional Deep Research mit geprüfter Quellenliste |
| 🖥️ | **GitHub und Server** | Repositories lesen und mit Schreibrecht ändern; Linux-Server über einen eigenen Agenten ansehen und warten |
| ⏰ | **Geplante Aufgaben** | in der Bibliothek oder direkt aus dem Chat („prüf das heute Abend“), mit Benachrichtigung |
| 🎙️ | **Sprache** | Sprechen mit der KI (optional), Antwort wird vorgelesen |
| 🔗 | **Teilen und privat** | Chats teilen (intern oder per Link), Inkognito-Chat, Suche und Export |
| 🤖 | **Modelle** | Auto, Sonnet, Opus, Haiku; optional ChatGPT ([Einrichtung](docs/chatgpt.md)) mit gemeinsamem Monatslimit |
| 🎨 | **Anpassen** | Name, Logo, Texte, Farben und Theme von Home Assistant; Deutsch oder Englisch |

Alle Einzelheiten: [docs/funktionen.md](docs/funktionen.md).

## 🚀 Installation

1. In Home Assistant **Einstellungen → Add-ons** (ab 2026.2 „Apps“) → **Add-on-Store → ⋮ → Repositories** öffnen und diese Adresse hinzufügen:
   `https://github.com/dominikramachers/HA-Copilot`
2. **HA Copilot** installieren, auf dem Reiter Info **In der Seitenleiste anzeigen** einschalten.
3. In der Konfiguration deinen Benutzer eintragen (`ha_user` = dein HA-Benutzername) und die Zugangsdaten zu Claude hinterlegen (siehe unten). Bis dahin läuft das Add-on im Testmodus ohne KI.
4. Add-on starten, „HA Copilot“ erscheint in der Seitenleiste.

Die ausführliche Anleitung mit Bildern: [docs/installation.md](docs/installation.md). Benutzer und Rechte: [docs/benutzer.md](docs/benutzer.md). Alle Optionen: [docs/einstellungen.md](docs/einstellungen.md).

## 🔑 Zugang zu Claude

Du brauchst eigene Zugangsdaten. Sie werden nur in deiner Add-on-Konfiguration gespeichert und sind nicht Teil dieses Repositorys.

> **Wichtig zum Abo-Token.** Das Add-on kann sich mit einem Claude-Abo (Pro oder Max) über `claude setup-token` anmelden. Das ist **nur für deinen eigenen, persönlichen Gebrauch** gedacht. Nach den Nutzungsbedingungen von Anthropic darfst du Abo-Zugänge nicht für andere Personen über ein Programm bereitstellen und nicht weitergeben; Anthropic kann solche Tokens sperren oder die Nutzung einschränken. Trägst du mehrere Benutzer ein, aktivierst du den Zugang über eine Domain oder teilst den Chat mit anderen, ist der **API-Schlüssel** der richtige Weg. Ich bin kein Rechtsberater: Lies die aktuellen Bedingungen von Anthropic selbst und entscheide eigenverantwortlich. Das Add-on weist beim Start im Protokoll und in der Einrichtungsprüfung darauf hin, wenn ein Abo-Token mit mehreren Benutzern oder der Domain-Seite zusammentrifft.

- **API-Schlüssel** (`chat.anthropic_api_key`, aus der [Claude-Konsole](https://platform.claude.com/)): der von Anthropic vorgesehene Weg für Programme, Abrechnung nach Verbrauch. Empfohlen, sobald mehr als eine Person das Add-on nutzt.
- **Abo-Token** (`chat.claude_oauth_token`, per `claude setup-token`): nur für deinen eigenen, persönlichen Gebrauch, siehe Hinweis oben.

## 🔒 Datenschutz und Sicherheit

- Chats liegen in einer SQLite-Datenbank im Add-on-Speicher (Teil der HA-Sicherung). Texte deiner Nachrichten und Anhänge gehen zur Beantwortung an Anthropic, bei einem Chat mit einem ChatGPT-Modell (nur wenn eingeschaltet) an OpenAI, nie an beide; nur bei Bildern von OpenAI oder Google (eigene Schlüssel nötig) gehen Bildwunsch und Referenzbild an den gewählten Anbieter; sonst an niemanden.
- Dateianhänge: In der Datenbank stehen Name, Art und Größe. Das Add-on legt außer bei Bildern eine Kopie für diesen Chat im Datenordner ab (14 Tage, mit dem Chat gelöscht).
- Die Domain-Anmeldung prüft die Identität serverseitig (OIDC mit PKCE, serverseitige Sitzungen, Schutz gegen Cross-Site-Anfragen). Das Add-on gibt den Port der Domain-Seite nicht nach außen frei; ein Tunnel (z. B. Cloudflare) ist deine Entscheidung.
- Das Add-on legt von sich aus keinen Zugang über das Internet an. Wer die Domain-Seite aktiviert, sollte vorher [docs/domain-zugang.md](docs/domain-zugang.md) und [copilot/DOCS.md](copilot/DOCS.md) lesen.

## 📚 Dokumentation

| Seite | Inhalt |
|---|---|
| [Installation](docs/installation.md) | Repository hinzufügen, installieren, Zugang zu Claude, erster Start, Einrichtungsprüfung, Updates |
| [Benutzer und Rechte](docs/benutzer.md) | Ersten und weitere Benutzer anlegen, Rechtestufen der KI, „alle HA-Benutzer“ |
| [Alle Einstellungen](docs/einstellungen.md) | Jede Option mit Standardwert und Bedeutung |
| [Funktionen](docs/funktionen.md) | Chat, Projekte, Suche, Home Assistant, GitHub, Gedächtnis, geplante Aufgaben, Dateien |
| [Domain-Zugang](docs/domain-zugang.md) | Entra-ID-Anmeldung, Cloudflare Tunnel, Anmeldung mit Home Assistant |
| [Betrieb](docs/betrieb.md) | Sicherung, Wiederherstellung, Umzug, Protokoll, Fehlerbehebung |
| [Ausführliche Referenz](copilot/DOCS.md) | Alles bis ins Einzelne (erscheint auch im Reiter „Dokumentation“ des Add-ons) |
| [Änderungen](copilot/CHANGELOG.md) | Was sich in welcher Version geändert hat |

## 🛠️ Entwicklung

```bash
cd copilot
pip install -r requirements.txt pytest pyyaml
python -m pytest -q
```

Die Tests laufen ohne Claude-Zugang (Test-Backend). Der Testmodus des Add-ons (ohne Claude-Zugang) verursacht ebenfalls keine Kosten. Die Seite [Alle Einstellungen](docs/einstellungen.md) wird mit `python tools/gen_options_doc.py` aus `config.yaml` erzeugt; ein Test prüft, dass sie aktuell ist und alle Links und Bilder der Dokumentation existieren.

## 📄 Lizenz

[MIT](LICENSE). Mitgelieferte Schriften: Roboto und Atkinson Hyperlegible Mono (jeweils SIL Open Font License 1.1, Lizenztexte unter `copilot/app/static/fonts/`).
