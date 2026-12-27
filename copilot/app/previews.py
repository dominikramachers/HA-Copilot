"""Vorschau für HTML aus Antworten: eine feste, abgeschottete Rahmenseite.

Die Seite ist für alle gleich und enthält keinen fremden Text. Das HTML-Dokument bekommt sie erst im Browser per ``postMessage``
von der Oberfläche und schreibt es in sich selbst. Der Server nimmt es dafür weder an noch gibt er es als Seite zurück. Es gelten
strenge Regeln (``FRAME_HEADERS``), auch für das hineingeschriebene Dokument: eigene Herkunft ohne Zugriff auf die Chat-Oberfläche,
kein Laden von außen, keine Formulare. Skripte und Stile im Dokument selbst laufen.
"""
from __future__ import annotations

FRAME_HEADERS = {
    "Content-Security-Policy": (
        "sandbox allow-scripts; default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
        "img-src data:; font-src data:; media-src data:; frame-ancestors 'self'; base-uri 'none'; form-action 'none'"
    ),
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}

# WebRTC ist kein „Netzwerk“ im Sinne der Content-Security-Policy: Skripte könnten darüber trotzdem Pakete verschicken. Die Seite
# nimmt sich die Schnittstellen weg, bevor das Dokument hineinkommt (``document.open`` behält das Fenster und damit die Sperre).
# Das ist eine Hürde, keine Garantie (ein verschachtelter Rahmen hat wieder eigene Schnittstellen); die eigentliche Grenze bleibt,
# dass die Vorschau nichts enthält außer dem Dokument selbst.
PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Vorschau</title></head><body><script>
(function () {
  ["RTCPeerConnection", "webkitRTCPeerConnection", "RTCIceTransport", "RTCDtlsTransport", "RTCIceGatherer", "WebTransport"].forEach(function (name) {
    try { Object.defineProperty(window, name, {value: undefined, configurable: false, writable: false}); } catch (e) {}
  });
  function show(event) {
    if (event.source !== window.parent || !event.data || event.data.type !== "render" || typeof event.data.html !== "string") return;
    window.removeEventListener("message", show);
    document.open();
    document.write(event.data.html.replace(/^\\uFEFF/, ""));  // ein BOM vor dem Doctype würde die Darstellung ändern
    document.close();
  }
  window.addEventListener("message", show);
  window.parent.postMessage({type: "preview-ready"}, "*");
})();
</script></body></html>
"""
