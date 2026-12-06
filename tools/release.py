"""Legt die Version eines Releases fest und zieht alles nach, was an ihr hängt.

Pull Requests tragen keine Version. Änderungen sammeln sich unter ``## Unveröffentlicht`` in ``copilot/CHANGELOG.md`` und
in ``copilot/app/news-next.json`` (Neuerungen in einfacher Sprache). Beim Veröffentlichen wird die Nummer gewählt:

    python tools/release.py 0.71.0              trägt die Version überall ein
    python tools/release.py --bump minor        dasselbe mit der nächsten Nummer (patch, minor oder major)
    python tools/release.py 0.71.0 --check      zeigt nur, was passieren würde
    python tools/release.py --bump patch --print-version   gibt nur die nächste Nummer aus

Im Normalfall ruft das der GitHub-Workflow „Veröffentlichen“ (``.github/workflows/release.yml``) auf; mit ``--fallback-news``
ersetzt er eine leere ``news-next.json`` durch einen allgemeinen Eintrag. Von Hand: danach committen, mergen und unter dem Tag
``v0.71.0`` veröffentlichen (der Tag muss zu ``version`` in ``copilot/config.yaml`` passen, sonst signiert „Agent signieren“ nicht).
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


FALLBACK_NEWS = [{
    "de": {"title": "Kleine Verbesserungen", "text": "Ich habe im Hintergrund ein paar Kleinigkeiten verbessert."},
    "en": {"title": "Small improvements", "text": "I made a few small improvements behind the scenes."},
}]


def current_version(root: Path = ROOT) -> str:
    found = re.search(r'^version: "(\d+\.\d+\.\d+)"$', (root / "copilot/config.yaml").read_text(encoding="utf-8"), re.M)
    if not found:
        raise ValueError("copilot/config.yaml: Zeile version: \"x.y.z\" nicht gefunden.")
    return found.group(1)


def bumped(old: str, kind: str) -> str:
    """Nächste Nummer: ``patch`` (0.70.2 → 0.70.3), ``minor`` (→ 0.71.0) oder ``major`` (→ 1.0.0)."""
    major, minor, patch = key(old)
    if kind == "patch":
        return f"{major}.{minor}.{patch + 1}"
    if kind == "minor":
        return f"{major}.{minor + 1}.0"
    if kind == "major":
        return f"{major + 1}.0.0"
    raise ValueError(f"Unbekannte Stufe „{kind}“ (patch, minor oder major).")


def plan(version: str, root: Path = ROOT, fallback_news: bool = False) -> dict[Path, str]:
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
    if not pending and fallback_news:
        pending = FALLBACK_NEWS
    if not pending:
        raise ValueError("copilot/app/news-next.json ist leer: Ohne Neuerungen für die Nutzer gibt es kein Fenster „Das ist neu“ und der Test schlägt fehl (mit --fallback-news kommt ein allgemeiner Eintrag).")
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
    parser.add_argument("version", nargs="?", help="z. B. 0.71.0")
    parser.add_argument("--bump", choices=["patch", "minor", "major"], help="statt der Version: die nächste Nummer")
    parser.add_argument("--check", action="store_true", help="nur prüfen, nichts schreiben")
    parser.add_argument("--print-version", action="store_true", help="nur die gewählte Version ausgeben")
    parser.add_argument("--fallback-news", action="store_true", help="bei leerer news-next.json einen allgemeinen Eintrag verwenden")
    args = parser.parse_args(argv)
    try:
        if bool(args.version) == bool(args.bump):
            raise ValueError("Entweder eine Version (z. B. 0.71.0) oder --bump angeben.")
        version = args.version or bumped(current_version(root), args.bump)
        if args.print_version:
            print(version)
            return 0
        files = plan(version, root, args.fallback_news)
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
