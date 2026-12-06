"""Adressen in Chat-Texten werden von selbst zu Links (Antworten der KI und eigene Nachrichten, ``markdown.js``)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

MARKDOWN_JS = Path(__file__).resolve().parents[1] / "app" / "static" / "markdown.js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js nicht installiert")

# Kleine DOM-Nachbildung: genug für den Renderer, der nur Knoten baut (nie innerHTML)
HARNESS = r"""
class Node {
  constructor(name) { this.nodeName = name.toUpperCase(); this.nodeType = 1; this.children = []; this.attrs = {}; this.className = ""; }
  append(...items) { for (const x of items) this.children.push(typeof x === "string" ? { nodeType: 3, data: x } : x); }
  replaceChildren(...items) { this.children = []; this.append(...items); }
  setAttribute(k, v) { this.attrs[k] = v; }
  set textContent(v) { this.children = [{ nodeType: 3, data: String(v) }]; }
  get textContent() { return this.children.map((c) => (c.nodeType === 3 ? c.data : c.textContent)).join(""); }
  set href(v) { this.attrs.href = v; } get href() { return this.attrs.href; }
  set target(v) { this.attrs.target = v; } get target() { return this.attrs.target; }
  set rel(v) { this.attrs.rel = v; } get rel() { return this.attrs.rel; }
  get classList() { const s = this; return { add: (c) => { s.className = (s.className + " " + c).trim(); }, contains: (c) => s.className.split(" ").includes(c) }; }
}
global.document = { createElement: (n) => new Node(n), createTextNode: (t) => ({ nodeType: 3, data: t }) };
global.window = {};
global.tr = (s) => s;
require(process.argv[1]);
// flach: Text als Text, Links als [[Adresse|Text]], Code und Fett mit Marken
function flat(n) {
  if (n.nodeType === 3) return n.data;
  if (n.nodeName === "A") return `[[${n.attrs.href}|${n.textContent}|${n.attrs.rel}]]`;
  if (n.nodeName === "CODE") return "`" + n.textContent + "`";
  if (n.nodeName === "STRONG") return "**" + n.children.map(flat).join("") + "**";
  return n.children.map(flat).join("");
}
"""


def run(text: str, mode: str = "md") -> str:
    call = {
        "md": "flat(window.renderMarkdown(INPUT))",
        "plain": "flat(window.renderMarkdown(INPUT, { plain: true }))",
        "own": "(() => { const el = new Node('div'); window.linkifyInto(el, INPUT); return flat(el); })()",
    }[mode]
    script = HARNESS + f"const INPUT = {json.dumps(text)};\nconsole.log(JSON.stringify({call}));"
    out = subprocess.run([shutil.which("node"), "-e", script, str(MARKDOWN_JS)], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def link(url, text=None):
    return f"[[{url}|{text or url}|noopener noreferrer]]"


def test_bare_url_in_text_and_list():
    assert run("Quelle: https://github.com/dominikramachers/HA-Zabbix-Notify") == "Quelle: " + link("https://github.com/dominikramachers/HA-Zabbix-Notify")
    assert run("Sources:\n\n- https://github.com/dominikramachers/HA-Zabbix-Notify") == "Sources:" + link("https://github.com/dominikramachers/HA-Zabbix-Notify")


def test_punctuation_after_url_is_not_part_of_it():
    assert run("Siehe https://a.de/x.") == "Siehe " + link("https://a.de/x") + "."
    assert run("Siehe https://a.de/x, dann") == "Siehe " + link("https://a.de/x") + ", dann"
    assert run("Geht es (https://a.de/x)?") == "Geht es (" + link("https://a.de/x") + ")?"
    assert run("Wirklich https://a.de/x?!") == "Wirklich " + link("https://a.de/x") + "?!"


def test_closing_bracket_belongs_to_url_only_if_it_opens_inside():
    assert run("https://de.wikipedia.org/wiki/Test_(Begriff)") == link("https://de.wikipedia.org/wiki/Test_(Begriff)")
    assert run("(siehe https://a.de/b)") == "(siehe " + link("https://a.de/b") + ")"


def test_query_and_port_and_local_names():
    assert run("http://homeassistant.local:8123/lovelace/0?x=1&y=2") == link("http://homeassistant.local:8123/lovelace/0?x=1&y=2")


def test_www_gets_https():
    assert run("auf www.doralab.eu steht es") == "auf " + link("https://www.doralab.eu", "www.doralab.eu") + " steht es"


def test_markdown_link_and_code_are_untouched():
    assert run("[Label](https://m.de) und `https://nicht.de`") == link("https://m.de", "Label") + " und `https://nicht.de`"


def test_bold_around_url():
    assert run("**https://a.de**") == "**" + link("https://a.de") + "**"


def test_only_http_and_https_become_links():
    for evil in ("javascript:alert(1)", "data:text/html,x", "ftp://a.de/x", "file:///etc/passwd"):
        assert "[[" not in run(f"Klick {evil} jetzt")
    assert "[[" not in run("[x](javascript:alert(1))")


def test_scheme_alone_is_no_link():
    assert run("nur https:// und www.") == "nur https:// und www."
    assert run("Ende https://.") == "Ende https://."


def test_own_message_keeps_text_as_typed_but_links_urls():
    text = "Schau mal: https://doralab.eu/x!\nZeile *zwei* mit `code`"
    assert run(text, "own") == "Schau mal: " + link("https://doralab.eu/x") + "!\nZeile *zwei* mit `code`"
    assert run("*kein* Markdown", "own") == "*kein* Markdown"


def test_own_list_message_links_too():
    assert run("- https://a.de\n- zweitens", "plain") == link("https://a.de") + "zweitens"


def test_link_text_is_never_html():
    out = run("https://a.de/<b>x</b>")
    assert out == link("https://a.de/") + "<b>x</b>"  # < beendet die Adresse; nichts wird als HTML gedeutet
