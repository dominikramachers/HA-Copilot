"""Legt die Version eines Releases fest und zieht alles nach, was an ihr hängt.

Pull Requests tragen keine Version. Änderungen sammeln sich unter ``## Unveröffentlicht`` in ``copilot/CHANGELOG.md`` und
in ``copilot/app/news-next.json`` (Neuerungen in einfacher Sprache). Wer veröffentlicht, wählt die Nummer:

    python tools/release.py 0.71.0          trägt die Version überall ein
    python tools/release.py 0.71.0 --check  zeigt nur, was passieren würde

Danach: ändern prüfen, committen, mergen, auf GitHub unter dem Tag ``v0.71.0`` veröffentlichen (der Tag muss zu
``version`` in ``copilot/config.yaml`` passen, sonst signiert der Workflow „Agent signieren“ nicht).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PENDING = "## Unveröffentlicht"


def key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def plan(version: str, root: Path = ROOT) -> dict[Path, str]:
    """Berechnet den neuen Inhalt der betroffenen Dateien, ohne zu schreiben. Wirft ``ValueError`` bei Problemen."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(f"„{version}“ ist keine Version (erwartet z. B. 0.71.0).")
    config = root / "copilot/config.yaml"
    config_text = config.read_text(encoding="utf-8")
    found = re.search(r'^version: "(\d+\.\d+\.\d+)"$', config_text, re.M)
    if not found:
        raise ValueError("copilot/config.yaml: Zeile version: \"x.y.z\" nicht gefunden.")
    old = found.group(1)
    if key(version) <= key(old):
        raise ValueError(f"Die neue Version {version} muss höher sein als die bisherige {old}.")

    changelog = root / "copilot/CHANGELOG.md"
    changelog_text = changelog.read_text(encoding="utf-8")
    if len(re.findall(rf"^{re.escape(PENDING)}$", changelog_text, re.M)) != 1:
        raise ValueError(f"copilot/CHANGELOG.md braucht genau einen Abschnitt „{PENDING}“.")

    docs = root / "copilot/DOCS.md"
    docs_text = docs.read_text(encoding="utf-8")
    if f"**Stand: {old}.**" not in docs_text:
        raise ValueError(f"copilot/DOCS.md: „**Stand: {old}.**“ nicht gefunden.")

    pending_file = root / "copilot/app/news-next.json"
    pending = json.loads(pending_file.read_text(encoding="utf-8"))
    if not pending:
        raise ValueError("copilot/app/news-next.json ist leer: Ohne Neuerungen für die Nutzer gibt es kein Fenster „Das ist neu“ und der Test schlägt fehl.")
    news_file = root / "copilot/app/news.json"
    news = json.loads(news_file.read_text(encoding="utf-8"))
    if any(entry["version"] == version for entry in news):
        raise ValueError(f"copilot/app/news.json hat schon einen Eintrag für {version}.")

    return {
        config: config_text.replace(f'version: "{old}"', f'version: "{version}"', 1),
        changelog: re.sub(rf"^{re.escape(PENDING)}$", f"## {version}", changelog_text, count=1, flags=re.M),
        docs: docs_text.replace(f"**Stand: {old}.**", f"**Stand: {version}.**", 1),
        news_file: json.dumps([{"version": version, "items": pending}, *news], ensure_ascii=False, indent=2) + "\n",
        pending_file: "[]\n",
    }


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("version")
    parser.add_argument("--check", action="store_true", help="nur prüfen, nichts schreiben")
    args = parser.parse_args(argv)
    try:
        files = plan(args.version, root)
    except ValueError as exc:
        print(f"Fehler: {exc}", file=sys.stderr)
        return 1
    for path, text in files.items():
        if not args.check:
            path.write_text(text, encoding="utf-8")
        print(("würde ändern: " if args.check else "geändert: ") + str(path.relative_to(root)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
