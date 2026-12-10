"""Bewährte Vorgehensweise beim Ändern von Home Assistant (ab 0.69.5), fest eingebaut und ohne Zutun wirksam.

* ``NOTE``: kurze Grundregeln, die bei jeder Antwort mit Schreibrecht in der Systemanweisung stehen (also immer dann gelten,
  wenn etwas in Home Assistant angepasst werden soll).
* ``TOPICS`` und das Werkzeug ``ha_guide``: ausführliche Hinweise zu Dashboards, Karten, Automationen und Entitäten zum Nachlesen.

Die Texte sind eigene Erfahrungswerte aus der Arbeit an echten Installationen; sie stehen in keinem Konflikt zu den
Wünschen der Person: Deren Nachricht geht immer vor.
"""
from __future__ import annotations

NOTE = (
    "Wenn du in Home Assistant etwas änderst (Dashboards, Karten und Ressourcen, Automationen, Skripte, Szenen, Helfer, Registerdaten), gilt dieses Vorgehen; "
    "Einzelheiten mit ha_guide: "
    "1. Erst lesen, dann ändern: den aktuellen Stand der betroffenen Stelle ansehen (Konfiguration, Kartencode mit ha_resources oder, bei Dateien unter /local/, mit ha_files; Entitäten mit ha_search_entities) und auf dem Bestehenden aufbauen. "
    "2. Das Bestehende wiederverwenden: Wie sieht es an ähnlicher Stelle schon aus oder wird dort gelöst (eigene Karte, SVG, Bildfunktion, Vorlage)? Nutze genau diesen Weg, statt etwas Neues oder ein Standard-Symbol zu setzen. "
    "3. So wenig wie nötig ändern: nur die betroffene Karte, Zeile oder Ressource (bei Ressourcen edits statt des ganzen Codes), nie die ganze Konfiguration neu schreiben, wenn eine Stelle genügt. "
    "4. Eine Stelle bearbeiten, nicht daneben eine neue Fassung anlegen (keine Karten v1, v2, v3 …): Das Alte wird angepasst, und Reste räumst du erst weg, nachdem du geprüft hast, dass nichts sie mehr nutzt. "
    "5. Entitäten über entity_id ansprechen (nie device_id), vorhandene Namen und Bereiche übernehmen, Zustände nie raten. "
    "6. Nach jeder Änderung nachlesen und prüfen, ob das Ergebnis dem Wunsch entspricht (gespeicherter Stand, Zustand, Logbuch); erst dann ist der Punkt erledigt. "
    "7. Sag am Ende, was du geändert hast, wo die alte Fassung gesichert ist (ha_backups) und was die Person noch tun muss (z. B. Browser hart neu laden, Strg+Umschalt+R). "
    "8. Sicherheitsnetz: Sicherungen gibt es automatisch; Gelöschtes lässt sich damit zurückholen."
)

TOPICS: dict[str, str] = {
    "allgemein": """Allgemeine Arbeitsweise bei Änderungen
- Lies zuerst, was es gibt: Entitäten (ha_search_entities, ha_get_state), Konfiguration (ha_get_config, ha_get_dashboard), Kartencode (ha_resources). Rate nichts.
- Zerlege den Wunsch in Punkte (task_list) und prüfe jeden einzeln nach der Änderung.
- Kleine, gezielte Änderungen. Vorher überlegen, was sonst davon abhängt (Dashboards, Automationen, Skripte, Szenen verweisen auf Entitäten und Kartennamen).
- Umbenennen oder Löschen: erst suchen, wer die Sache benutzt (ha_get_dashboard, ha_list_configs/ha_get_config, ha_resources action=search), dann ändern, dann nachlesen.
- Bei Fehlern: Meldung lesen (Logbuch, Rückgabe des Werkzeugs), die Ursache beheben, nicht blind wiederholen. Scheitert etwas, sag es der Person und nenne den Stand.
- Alles, was nicht wie gewünscht klappt, wird offen als „nicht wie verlangt umgesetzt“ berichtet, nie durch eine Ersatzlösung versteckt.""",
    "dashboards": """Dashboards ändern
- ha_get_dashboard liest die Konfiguration. Ändere nur die betroffene Ansicht, Sektion oder Karte; behalte alles andere unverändert (ha_save_dashboard ersetzt die ganze Konfiguration: nimm die gelesene, ändere die Stelle, speichere dieselbe Struktur).
- Übernimm Stil und Muster der Nachbarkarten: gleiche Kartenart, Abstände, Farben, Schrift, Symbolart. Eine Karte, die wie ihre Nachbarn aussieht, ist besser als eine „schönere“ andere.
- Soll etwas aussehen wie an anderer Stelle („wie in Zuletzt verwendet“), finde heraus, wie es dort gemacht wird: Karten-Konfiguration ansehen, dann den Code der zugehörigen Ressource (ha_resources search/read). Oft gibt es dort eine Bildfunktion, eine Zuordnung oder ein Muster, das man wiederverwendet.
- Ein mdi-Symbol ist nur dann richtig, wenn die Person ein Symbol will. Verlangt sie ein „echtes Bild“, ein Foto oder „wie in …“, ist ein mdi-Symbol eine Abweichung und muss vorher angesagt werden.
- Zwei Karten, die gleich aussehen sollen, nutzen dieselbe Kartenart und dieselben Einstellungen; unterschiedlich ist nur, was fachlich verschieden ist.
- Nach dem Speichern: mit ha_get_dashboard nachlesen. Sagen, dass der Browser hart neu geladen werden muss, wenn sich Kartencode geändert hat.""",
    "ressourcen": """Eigener Kartencode (Dashboard-Ressourcen)
- Ressourcen sind Dateien oder eingebetteter Code (data-Adresse). ha_resources action=list zeigt sie ohne Code, search findet Text, read liest in Stücken (offset/length bis zum Ende, nichts raten, auch nicht bei langem Code).
- Eine Ressource mit der Adresse /local/… ist eine Datei im www-Ordner: ha_files action=read/search liest sie, action=update ändert sie. Danach die Zahl hinter ?v= in der Ressource erhöhen (ha_resources action=update url=…), sonst bleibt die alte Fassung im Browser.
- Ändern mit edits (old/new, jeweils genau einmal im Code) statt den ganzen Code neu zu schreiben; ganzen Code nur, wenn du ihn vollständig gelesen hast. Der Kartenname (customElements.define) bleibt gleich, damit Dashboards weiter funktionieren.
- Neue Fassung einer Karte = dieselbe Ressource ändern. Keine Reihe von v1, v2, v3 anlegen. Zu viele Fassungen machen den Stand unlesbar.
- Bilder und Grafiken in Karten sind meist SVG-Funktionen oder Zuordnungen im Code der Ressource. Funktion ausfindig machen und wiederverwenden (z. B. an window hängen), statt ein Bild nachzubauen.
- Aufräumen: Ressource erst löschen, wenn keine Karte (custom:<name>) sie mehr benutzt; ha_resources action=delete prüft das und verweigert sonst.
- Nach jeder Änderung: Browser hart neu laden (Strg+Umschalt+R), sonst sieht die Person den alten Stand.""",
    "automationen": """Automationen, Skripte und Szenen
- Erst ha_list_configs/ha_get_config: gibt es schon eine ähnliche? Dann ergänzen oder anpassen statt doppelt anlegen.
- Auslöser und Bedingungen mit eingebauten Möglichkeiten (Zustand, Zahl, Zeit, Anwesenheit) statt Vorlagen, wo es geht. Feste Werte (Temperaturen, Zeiten, Schwellen) in Helfer (input_number, input_datetime, input_boolean), wenn die Person sie ändern können soll.
- Entitäten über entity_id, nie device_id. Einen sprechenden Namen (alias) und eine Beschreibung setzen.
- mode bewusst wählen: single (Standard), restart (neueste Auslösung gewinnt, z. B. Licht per Bewegung), queued oder parallel nur mit Grund. Bei Zeitverzögerungen und wait_for_trigger nach Abbrüchen fragen, was passieren soll.
- Jeder Auslöser, jede Bedingung und jede Aktion wird der Beschreibung des Wunsches zugeordnet: Was nicht abgebildet ist, steht im Bericht.
- Nach dem Speichern nachlesen (ha_get_config), bei Bedarf mit ha_call_service auf einem sicheren Beispiel prüfen und im Logbuch nachsehen.""",
    "entitaeten": """Entitäten, Bereiche und Helfer
- Suche mit ha_search_entities; nutze Bereich und Typ als Filter. Prüfe den Zustand mit ha_get_state, bevor du etwas schaltest oder voraussetzt.
- Umbenennen von Entitäten: vorher alle Verwendungen suchen (Dashboards, Automationen, Skripte, Szenen, Vorlagen) und mit ändern; sonst brechen sie still.
- Helfer (input_boolean, input_number, input_select, input_datetime, timer, counter) für Werte, die die Person steuert; Vorlagen-Sensoren nur, wenn es keine eingebaute Möglichkeit gibt.
- Symbole der Entität (icon) und Bereiche gehören in die Registry (ha_ws config/entity_registry/update), nicht in jede Karte einzeln, außer die Karte soll bewusst abweichen.""",
}

TOPIC_LIST = ", ".join(TOPICS)


def guide(topic: str) -> str:
    """Text zu einem Thema; ohne gültiges Thema die Übersicht."""
    text = TOPICS.get((topic or "").strip().lower())
    if text:
        return text
    return "Themen: " + TOPIC_LIST + ". Rufe ha_guide mit topic=<Thema> auf.\n\n" + TOPICS["allgemein"]
