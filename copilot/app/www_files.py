"""Dateien im ``www``-Ordner von Home Assistant: dort liegen eigene Karten, ausgeliefert unter ``/local/``.

Der Konfigurationsordner enthält auch ``secrets.yaml`` und Anmeldedaten. Deshalb gilt hier ausnahmslos: Jeder Zugriff
beginnt beim ``www``-Ordner und öffnet Ebene für Ebene, ohne Verknüpfungen zu folgen. Versteckte Namen, ``..`` und Dateien
mit mehreren harten Verknüpfungen sind gesperrt. Die KI löscht nichts; gelöscht wird nur, wenn eine Person auf der Seite
„Haus“ das Anlegen einer Datei zurücknimmt.
"""
from __future__ import annotations

import os
import secrets
import stat
import urllib.parse
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

TEXT_ENDINGS = (".js", ".mjs", ".css", ".json", ".yaml", ".yml", ".txt", ".md", ".svg", ".html", ".htm")
MAX_BYTES = 600_000  # größte Datei, die gelesen oder geschrieben wird
MAX_DEPTH = 12
MAX_ENTRIES = 3000
MAX_SEARCH_BYTES = 20_000_000
MANAGED_FOLDER = "community"  # gehört HACS: Änderungen gingen beim nächsten Update verloren

_DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


class WwwError(Exception):
    """Meldung für die KI."""


class MissingFolder(WwwError):
    pass


def relative(path: object) -> str:
    """``/local/ordner/karte.js?v=2`` oder ``ordner/karte.js`` → geprüfter Pfad relativ zum ``www``-Ordner."""
    text = str(path or "").strip()
    if text.startswith("/local/"):
        text = urllib.parse.unquote(text[len("/local/"):].split("?")[0].split("#")[0])
    else:
        for prefix in ("/config/www/", "/homeassistant/www/", "www/"):
            if text.startswith(prefix):
                text = text[len(prefix):]
                break
    parts = text.split("/")
    if (
        not text or len(text) > 400 or len(parts) > MAX_DEPTH
        or any(not p or p.startswith(".") or "\\" in p or not p.isprintable() or len(p.encode("utf-8")) > 200 for p in parts)
    ):
        raise WwwError("Dieser Pfad ist nicht erlaubt. Erlaubt sind nur Dateien im www-Ordner, z. B. /local/ordner/karte.js (ohne .., versteckte Namen oder absolute Pfade).")
    return text


def is_text_name(rel: str) -> bool:
    return rel.lower().endswith(TEXT_ENDINGS)


def is_managed(rel: str) -> bool:
    return rel.split("/")[0].lower() == MANAGED_FOLDER


def decode(data: bytes) -> str:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise WwwError("Das ist keine Textdatei (UTF-8).") from None
    if "\x00" in text:
        raise WwwError("Das ist keine Textdatei (UTF-8).")
    return text


class WwwFolder:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    @contextmanager
    def _dir(self, parts: list[str], create: bool = False) -> Iterator[int]:
        """Deskriptor des Unterordners; jede Ebene wird einzeln und ohne Verknüpfungen geöffnet."""
        try:
            fd = os.open(self.root, _DIR_FLAGS)
        except OSError:
            raise WwwError("Es gibt keinen www-Ordner (oder er ist eine Verknüpfung). Die Person legt ihn im Konfigurationsordner von Home Assistant an und startet Home Assistant einmal neu.") from None
        try:
            for part in parts:
                try:
                    try:
                        child = os.open(part, _DIR_FLAGS, dir_fd=fd)
                    except FileNotFoundError:
                        if not create:
                            raise MissingFolder(f"Den Ordner „{part}“ gibt es nicht.") from None
                        os.mkdir(part, 0o755, dir_fd=fd)
                        child = os.open(part, _DIR_FLAGS, dir_fd=fd)
                except OSError:
                    raise WwwError(f"„{part}“ ist kein normaler Ordner (Verknüpfungen werden nicht verfolgt).") from None
                os.close(fd)
                fd = child
            yield fd
        finally:
            os.close(fd)

    @staticmethod
    def _read_at(fd: int, name: str) -> bytes | None:
        try:
            handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=fd)
        except FileNotFoundError:
            return None
        except OSError:
            raise WwwError(f"„{name}“ ist keine normale Datei (Verknüpfungen werden nicht verfolgt).") from None
        try:
            info = os.fstat(handle)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
                raise WwwError(f"„{name}“ ist keine normale Datei (Ordner und Verknüpfungen sind ausgeschlossen).")
            chunks, size = [], 0
            while size <= MAX_BYTES and (chunk := os.read(handle, 65536)):
                chunks.append(chunk)
                size += len(chunk)
        finally:
            os.close(handle)
        if size > MAX_BYTES:
            raise WwwError(f"Die Datei ist größer als {MAX_BYTES} Bytes.")
        return b"".join(chunks)

    def current(self, rel: str) -> bytes | None:
        """Inhalt der Datei, ``None``, wenn es sie (noch) nicht gibt."""
        *folders, name = rel.split("/")
        try:
            with self._dir(folders) as fd:
                return self._read_at(fd, name)
        except MissingFolder:
            return None

    def read(self, rel: str) -> str:
        data = self.current(rel)
        if data is None:
            raise WwwError("Diese Datei gibt es nicht (Dateien mit action=list ansehen).")
        return decode(data)

    def precompressed(self, rel: str) -> bool:
        """Liegt eine gepackte Fassung daneben? Home Assistant würde dann diese statt der geänderten Datei ausliefern."""
        *folders, name = rel.split("/")
        try:
            with self._dir(folders) as fd:
                for ending in (".gz", ".br"):
                    with suppress(FileNotFoundError):
                        os.stat(name + ending, dir_fd=fd, follow_symlinks=False)
                        return True
        except MissingFolder:
            pass
        return False

    def listing(self, folder: str = "") -> tuple[list[tuple[str, int]], bool]:
        """(Pfad, Bytes) aller Dateien unter ``folder``; der zweite Wert sagt, ob die Liste abgeschnitten ist."""
        found: list[tuple[str, int]] = []
        cut = False

        def walk(fd: int, prefix: str, depth: int) -> None:
            nonlocal cut
            with os.scandir(fd) as entries:
                items = sorted(entries, key=lambda e: (not prefix and e.name == MANAGED_FOLDER, e.name))
            for entry in items:
                if len(found) >= MAX_ENTRIES:
                    cut = True
                    return
                if entry.name.startswith(".") or not entry.name.isprintable():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if depth >= MAX_DEPTH:
                        continue
                    try:
                        child = os.open(entry.name, _DIR_FLAGS, dir_fd=fd)
                    except OSError:
                        continue
                    try:
                        walk(child, f"{prefix}{entry.name}/", depth + 1)
                    finally:
                        os.close(child)
                elif entry.is_file(follow_symlinks=False):
                    found.append((prefix + entry.name, entry.stat(follow_symlinks=False).st_size))

        parts = folder.split("/") if folder else []
        with self._dir(parts) as fd:
            walk(fd, f"{folder}/" if folder else "", len(parts))
        return found, cut

    def search(self, needle: str, folder: str = "") -> tuple[list[dict], bool]:
        needle_low = needle.lower()
        rows, cut = self.listing(folder)
        found: list[dict] = []
        scanned = 0
        for rel, size in rows:
            if not is_text_name(rel) or size > MAX_BYTES:
                continue
            scanned += size
            if scanned > MAX_SEARCH_BYTES or len(found) >= 25:
                return found, True
            try:
                text = self.read(rel)
            except (WwwError, OSError):
                continue
            low, hits, pos = text.lower(), [], 0
            while len(hits) < 3 and (pos := low.find(needle_low, pos)) >= 0:
                hits.append({"ab": pos, "auszug": text[max(0, pos - 40): pos + len(needle) + 60].replace("\n", " ")})
                pos += len(needle_low)
            if hits:
                found.append({"pfad": f"/local/{rel}", "treffer": low.count(needle_low), "stellen": hits})
        return found, cut

    def delete(self, rel: str, expected: bytes) -> None:
        """Eine Datei entfernen, aber nur, wenn sie noch genau ``expected`` enthält."""
        *folders, name = rel.split("/")
        with self._dir(folders) as fd:
            if self._read_at(fd, name) != expected:
                raise WwwError("Die Datei hat sich inzwischen geändert; es wurde nichts gelöscht.")
            os.unlink(name, dir_fd=fd)

    def write(self, rel: str, data: bytes, expected: bytes | None) -> None:
        """Datei ersetzen (``expected`` = bisheriger Inhalt) oder neu anlegen (``None``), in einem Zug."""
        if len(data) > MAX_BYTES:
            raise WwwError(f"Der Inhalt ist größer als {MAX_BYTES} Bytes.")
        *folders, name = rel.split("/")
        with self._dir(folders, create=expected is None) as fd:
            if self._read_at(fd, name) != expected:
                raise WwwError("Die Datei hat sich inzwischen geändert; es wurde nichts gespeichert. Lies sie neu und wiederhole die Änderung.")
            mode = 0o644 if expected is None else stat.S_IMODE(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode)
            temp = f".copilot-{secrets.token_hex(8)}.tmp"
            handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600, dir_fd=fd)
            try:
                with os.fdopen(handle, "wb") as out:
                    out.write(data)
                    out.flush()
                    os.fchmod(out.fileno(), mode)
                    os.fsync(out.fileno())
                os.replace(temp, name, src_dir_fd=fd, dst_dir_fd=fd)
            finally:
                with suppress(FileNotFoundError):
                    os.unlink(temp, dir_fd=fd)
