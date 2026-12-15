"""Vorschau von Anhängen und Nextcloud-Dateien: Art bestimmen, Text kürzen, sicher ausliefern.

Inline im Browser erscheinen nur PDF und Bilder aus ``INLINE`` – immer mit
``Content-Security-Policy: sandbox`` und ``nosniff``. Alles andere zeigt die
Vorschau nur als (escapten) Text oder bietet es zum Herunterladen an.
Nextcloud-Dateien holt Schulwissen nur aus freigegebenen Suchordnern.
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse
from django.utils.http import content_disposition_header

from nextcloud import client
from nextcloud.models import Suchordner
from nextcloud.zugriff import pfad_im_ordner

logger = logging.getLogger(__name__)

# Nur diese Arten dürfen im Browser direkt angezeigt werden; alles andere
# (auch HTML und SVG) wird immer zum Herunterladen ausgeliefert.
INLINE = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
}

DATEI_FEHLT = "Diese Datei gibt es in der Nextcloud nicht (mehr)."
KEIN_ZUGRIFF = "Auf diese Datei darf Schulwissen in der Nextcloud nicht (mehr) zugreifen."
ZU_GROSS = "Die Datei ist zu groß für die Vorschau. Öffne sie bitte in der Nextcloud."


def typ(name: str) -> str | None:
    """MIME-Typ, wenn die Datei inline gezeigt werden darf, sonst ``None``."""
    endung = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return INLINE.get(endung)


def art(name: str) -> str:
    """``"pdf"``, ``"bild"`` oder ``"text"`` – nach der Endung."""
    mime = typ(name)
    if mime == "application/pdf":
        return "pdf"
    return "bild" if mime else "text"


def text_kurz(text: str, grenze: int = 20000) -> tuple[str, bool]:
    """Text für die Vorschau und ob er gekürzt wurde."""
    text = text or ""
    if len(text) <= grenze:
        return text, False
    return text[:grenze], True


def sicher_ausliefern(antwort, name: str):
    """Kopfzeilen für eine ausgelieferte Datei: inline nur aus ``INLINE``, sonst Download."""
    inline = typ(name) is not None
    antwort["Content-Disposition"] = content_disposition_header(not inline, name)
    antwort["X-Content-Type-Options"] = "nosniff"
    if inline:
        # Im Browser geöffnet: ohne Skripte und ohne Zugriff auf unsere Seite.
        antwort["Content-Security-Policy"] = "sandbox"
    return antwort


# --- Nextcloud -----------------------------------------------------------------


def ordner_zum_pfad(pfad: str) -> Suchordner | None:
    """Der erste freigegebene Suchordner, in dem ``pfad`` liegt."""
    for ordner in Suchordner.objects.all():
        try:
            pfad_im_ordner(ordner, pfad)
        except PermissionDenied:
            continue
        return ordner
    return None


def nextcloud_pruefen(ordner, pfad: str) -> str:
    """Wirft ``Http404``, wenn ``pfad`` nicht (mehr) in ``ordner`` liegt; sonst der Pfad."""
    if ordner is None:
        raise Http404
    try:
        return pfad_im_ordner(ordner, pfad)
    except PermissionDenied:
        raise Http404 from None


def _weblink(pfad: str) -> str:
    try:
        return client.weblink(pfad)
    except client.NextcloudFehler:
        return ""


def _fehler_in_worten(f: client.NextcloudFehler) -> str:
    if f.art == "zu_gross":
        return ZU_GROSS
    if f.status in (404, 410):
        return DATEI_FEHLT
    if f.status == 403:
        return KEIN_ZUGRIFF
    if f.voruebergehend:
        return client.NICHT_ERREICHBAR
    return client.fehler_in_worten(f)  # z. B. „noch nicht eingerichtet“


def nextcloud_kontext(pfad: str, name: str, inhalt_url: str, suchtext: str) -> dict:
    """Kontext für ``_vorschau.html`` zu einer Nextcloud-Datei (Pfad bereits geprüft).

    PDF und Bilder werden vorab per PROPFIND geprüft (erreichbar, vorhanden, nicht
    zu groß), damit die Vorschau einen verständlichen Hinweis zeigen kann.
    """
    kontext = {
        "name": name,
        "art": art(name),
        "inhalt_url": inhalt_url,
        "text": "",
        "gekuerzt": False,
        "herunterladen_url": "",
        "nextcloud_url": _weblink(pfad),
        "fehler": "",
    }
    if kontext["art"] == "text":
        kontext["text"], kontext["gekuerzt"] = text_kurz(suchtext)
        return kontext
    try:
        eintrag = client.eigenschaften(pfad)
    except client.NextcloudFehler as f:
        kontext["fehler"] = _fehler_in_worten(f)
        return kontext
    if eintrag.ist_ordner:
        kontext["fehler"] = DATEI_FEHLT
    elif eintrag.groesse > settings.NEXTCLOUD_MAX_BYTES:
        kontext["fehler"] = ZU_GROSS
    return kontext


def nextcloud_ausliefern(pfad: str, name: str):
    """Holt die Datei per WebDAV in eine Temp-Datei und liefert sie aus.

    Die Temp-Datei verschwindet, sobald die Antwort gesendet (geschlossen) ist.
    Fehlt die Datei → 404; zu groß → 413; Nextcloud gestört → 502.
    """
    # Kein „with“: die Datei schließt (und löscht) erst FileResponse nach dem Senden.
    temp = tempfile.NamedTemporaryFile(prefix="sw-vorschau-")
    try:
        download = client.herunterladen(pfad, Path(temp.name))
    except client.NextcloudFehler as f:
        temp.close()
        if f.art == "zu_gross":
            return _kurz(ZU_GROSS, 413)
        logger.info("Nextcloud-Datei %s nicht abrufbar: %s", pfad, f)
        return _kurz(_fehler_in_worten(f), 502)
    except BaseException:
        temp.close()
        raise
    if download.status != 200:
        temp.close()
        raise Http404
    temp.seek(0)
    antwort = FileResponse(temp, content_type=typ(name) or "application/octet-stream")
    return sicher_ausliefern(antwort, name)


def _kurz(text: str, status: int) -> HttpResponse:
    antwort = HttpResponse(text, status=status, content_type="text/plain; charset=utf-8")
    antwort["X-Content-Type-Options"] = "nosniff"
    return antwort
