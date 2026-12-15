"""Zugriff auf die Nextcloud per WebDAV.

Die Nextcloud bleibt die Dateiablage. Ein technisches Konto (App-Passwort)
darf die freigegebenen Ordner lesen. Den Zugang liefert ``kern.konfig``:
Werte der Schulplattform gehen vor die Verwaltung.

**Welcher Link?** Bewusst *kein* öffentlicher Freigabe-Link, sondern die
Adresse der Datei in der Nextcloud-Oberfläche. Wer darauf klickt, muss sich
mit dem eigenen Konto anmelden und sieht nur, was er ohnehin sehen darf.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlparse
from xml.etree import ElementTree

import httpx
from django.conf import settings

from kern import konfig
from kern.konfig import NextcloudZugang

logger = logging.getLogger(__name__)

DAV = "{DAV:}"

NICHT_EINGERICHTET = "Die Nextcloud-Verbindung ist noch nicht eingerichtet."
NICHT_ERREICHBAR = "Die Nextcloud ist gerade nicht erreichbar. Versuch es später noch einmal."
FALSCHES_PASSWORT = "Benutzername oder App-Passwort stimmen nicht."
ORDNER_FEHLT = "Diesen Ordner gibt es in der Nextcloud nicht (mehr)."
KEIN_ZUGRIFF = "Auf diesen Ordner darf das Nextcloud-Konto nicht (mehr) zugreifen."
ZU_GROSS = "Die Datei ist zu groß, um ihren Text zu lesen."

#: Nur für Tests: ein ``httpx.MockTransport`` statt echter Netzwerkzugriffe.
_transport: httpx.BaseTransport | None = None

#: Dateiendungen, die im Browser ein passendes Zeichen bekommen.
ZEICHEN_JE_ENDUNG = {
    "pdf": "PDF",
    "doc": "DOC",
    "docx": "DOC",
    "odt": "ODT",
    "xls": "XLS",
    "xlsx": "XLS",
    "ods": "ODS",
    "ppt": "PPT",
    "pptx": "PPT",
    "odp": "ODP",
    "jpg": "BILD",
    "jpeg": "BILD",
    "png": "BILD",
    "gif": "BILD",
    "txt": "TXT",
    "md": "TXT",
    "zip": "ZIP",
}


class NextcloudFehler(Exception):
    """Die Nextcloud ließ sich nicht erreichen oder antwortete unerwartet.

    ``status`` ist der HTTP-Status, ``None`` bei Netzwerkfehlern oder eigenen Prüfungen.
    ``art`` unterscheidet eigene Fälle: ``"netz"`` (nicht erreichbar), ``"zu_gross"``.
    """

    def __init__(self, text: str = "", status: int | None = None, art: str = ""):
        super().__init__(text)
        self.status = status
        self.art = art

    @property
    def voruebergehend(self) -> bool:
        """Liegt es an der Nextcloud oder am Zugang statt an einer einzelnen Datei?"""
        if self.art == "netz":
            return True
        return self.status is not None and (self.status in (401, 429) or self.status >= 500)


@dataclass
class Eintrag:
    """Eine Datei oder ein Ordner in der Nextcloud."""

    name: str
    pfad: str
    ist_ordner: bool
    groesse: int = 0
    mimetype: str = ""
    etag: str = ""
    geaendert: datetime | None = None

    @property
    def endung(self) -> str:
        return self.name.rsplit(".", 1)[-1].lower() if "." in self.name else ""

    @property
    def zeichen(self) -> str:
        if self.ist_ordner:
            return "ORDNER"
        return ZEICHEN_JE_ENDUNG.get(self.endung, self.endung.upper() or "DATEI")


@dataclass
class Download:
    status: int
    etag: str = ""
    mimetype: str = ""
    groesse: int = 0


def fehler_in_worten(f: NextcloudFehler) -> str:
    """Was ein Fehler für die Betreuung oder das Kollegium bedeutet – in Alltagssprache."""
    if f.status == 401:
        return FALSCHES_PASSWORT
    if f.status == 404:
        return ORDNER_FEHLT
    if f.status in (403, 410):
        return KEIN_ZUGRIFF
    return str(f) or NICHT_ERREICHBAR


def _zugang() -> NextcloudZugang:
    zugang = konfig.nextcloud()
    if zugang is None:
        raise NextcloudFehler(NICHT_EINGERICHTET)
    return zugang


def _http(zugang: NextcloudZugang, zeitgrenze: float) -> httpx.Client:
    return httpx.Client(
        auth=(zugang.nutzer, zugang.passwort),
        timeout=zeitgrenze,
        follow_redirects=False,
        transport=_transport,
    )


def _dav_wurzel(zugang: NextcloudZugang) -> str:
    return urljoin(zugang.url + "/", f"remote.php/dav/files/{quote(zugang.nutzer, safe='')}/")


def pfad_saeubern(pfad: str) -> str:
    """Verhindert, dass jemand über ``..`` aus dem Wurzelordner herauskommt."""
    teile = [t for t in (pfad or "").split("/") if t and t not in (".", "..")]
    return "/".join(teile)


def weblink_basis() -> str:
    """Adresse der Nextcloud für Weblinks. Liest den Zugang – einmal je Anfrage genügt."""
    return _zugang().url


def weblink(pfad: str, basis: str | None = None) -> str:
    """Adresse der Datei in der Nextcloud-Oberfläche (Anmeldung mit eigenem Konto)."""
    basis = basis if basis is not None else weblink_basis()
    pfad = pfad.strip("/")
    ordner, name = pfad.rsplit("/", 1) if "/" in pfad else ("", pfad)
    return f"{basis}/apps/files/?dir=/{quote(ordner)}&scrollto={quote(name)}"


def weblinks(pfade) -> list[str]:
    """Weblinks für viele Dateien; der Zugang wird nur einmal gelesen."""
    basis = weblink_basis()
    return [weblink(p, basis) for p in pfade]


def _status_pruefen(status: int) -> None:
    if status == 401:
        raise NextcloudFehler(FALSCHES_PASSWORT, status=401)
    if status == 404:
        raise NextcloudFehler(ORDNER_FEHLT, status=404)
    if status in (403, 410):
        raise NextcloudFehler(KEIN_ZUGRIFF, status=status)


_PROPFIND = (
    '<?xml version="1.0"?>'
    '<d:propfind xmlns:d="DAV:"><d:prop>'
    "<d:displayname/><d:resourcetype/><d:getcontentlength/>"
    "<d:getcontenttype/><d:getetag/><d:getlastmodified/>"
    "</d:prop></d:propfind>"
)


def auflisten(pfad: str = "", zeitgrenze: float = 15.0) -> list[Eintrag]:
    """Listet einen Ordner der Nextcloud per WebDAV auf (eine Ebene)."""
    zugang = _zugang()
    pfad = pfad_saeubern(pfad)
    wurzel = _dav_wurzel(zugang)
    adresse = urljoin(wurzel, quote(pfad) + "/" if pfad else "")
    try:
        with _http(zugang, zeitgrenze) as http:
            antwort = http.request(
                "PROPFIND", adresse, content=_PROPFIND,
                headers={"Depth": "1", "Content-Type": "application/xml"},
            )
    except (httpx.HTTPError, httpx.InvalidURL) as fehler:
        logger.info("Nextcloud nicht erreichbar: %s", fehler)
        raise NextcloudFehler(NICHT_ERREICHBAR, art="netz") from fehler
    _status_pruefen(antwort.status_code)
    if antwort.status_code != 207:
        raise NextcloudFehler(
            f"Die Nextcloud hat unerwartet geantwortet (Fehler {antwort.status_code}). "
            "Versuch es später noch einmal.",
            status=antwort.status_code,
        )
    try:
        return _antwort_lesen(antwort.text, wurzel, pfad)
    except ElementTree.ParseError as fehler:
        raise NextcloudFehler(
            "Die Nextcloud hat eine unverständliche Antwort geschickt. Ist die Adresse richtig?"
        ) from fehler


def _zeit(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        return parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None


def eigenschaften(pfad: str, zeitgrenze: float = 10.0) -> Eintrag:
    """Größe und Art einer einzelnen Datei (PROPFIND mit Tiefe 0), ohne sie zu laden.

    Fehlt die Datei oder darf das Konto nicht darauf zugreifen, kommt ein
    ``NextcloudFehler`` mit ``status`` 403/404/410.
    """
    zugang = _zugang()
    pfad = pfad_saeubern(pfad)
    wurzel = _dav_wurzel(zugang)
    try:
        with _http(zugang, zeitgrenze) as http:
            antwort = http.request(
                "PROPFIND", wurzel + quote(pfad, safe="/"), content=_PROPFIND,
                headers={"Depth": "0", "Content-Type": "application/xml"},
            )
    except (httpx.HTTPError, httpx.InvalidURL) as fehler:
        logger.info("Nextcloud nicht erreichbar: %s", fehler)
        raise NextcloudFehler(NICHT_ERREICHBAR, art="netz") from fehler
    _status_pruefen(antwort.status_code)
    if antwort.status_code != 207:
        raise NextcloudFehler(
            f"Die Nextcloud hat unerwartet geantwortet (Fehler {antwort.status_code}). "
            "Versuch es später noch einmal.",
            status=antwort.status_code,
        )
    try:
        eintraege = _antwort_lesen(antwort.text, wurzel, pfad, selbst=True)
    except ElementTree.ParseError as fehler:
        raise NextcloudFehler(
            "Die Nextcloud hat eine unverständliche Antwort geschickt."
        ) from fehler
    if not eintraege:
        raise NextcloudFehler(ORDNER_FEHLT, status=404)
    return eintraege[0]


def _antwort_lesen(xml: str, wurzel: str, pfad: str, selbst: bool = False) -> list[Eintrag]:
    """``selbst``: nur den Eintrag zu ``pfad`` selbst liefern (Tiefe 0) statt seines Inhalts."""
    wurzelpfad = unquote(urlparse(wurzel).path)
    eigener_pfad = f"{wurzelpfad}{pfad}" if pfad else wurzelpfad

    eintraege: list[Eintrag] = []
    for knoten in ElementTree.fromstring(xml).findall(f"{DAV}response"):
        href = unquote(urlparse(knoten.findtext(f"{DAV}href") or "").path)
        if (href.rstrip("/") == eigener_pfad.rstrip("/")) != selbst:
            continue  # Der Ordner selbst steht auch in der Antwort (Tiefe 1) bzw. nur er (Tiefe 0).
        prop = knoten.find(f"{DAV}propstat/{DAV}prop")
        if prop is None or not href.startswith(wurzelpfad):
            continue
        relativ = href[len(wurzelpfad):].strip("/")
        laenge = prop.findtext(f"{DAV}getcontentlength") or "0"
        eintraege.append(
            Eintrag(
                name=prop.findtext(f"{DAV}displayname") or relativ.rsplit("/", 1)[-1],
                pfad=relativ,
                ist_ordner=prop.find(f"{DAV}resourcetype/{DAV}collection") is not None,
                groesse=int(laenge) if laenge.isdigit() else 0,
                mimetype=prop.findtext(f"{DAV}getcontenttype") or "",
                etag=(prop.findtext(f"{DAV}getetag") or "").strip('"'),
                geaendert=_zeit(prop.findtext(f"{DAV}getlastmodified")),
            )
        )
    # Ordner zuerst, dann alphabetisch – so wie man es aus dem Dateimanager kennt.
    return sorted(eintraege, key=lambda e: (not e.ist_ordner, e.name.lower()))


def brotkrumen(pfad: str) -> list[tuple[str, str]]:
    """``[(Name, Pfad), …]`` für den Weg zurück nach oben."""
    sauber = pfad_saeubern(pfad)
    weg = [("Nextcloud", "")]
    gesammelt: list[str] = []
    for teil in sauber.split("/") if sauber else []:
        gesammelt.append(teil)
        weg.append((teil, "/".join(gesammelt)))
    return weg


def herunterladen(pfad: str, ziel: Path, etag: str = "") -> Download:
    """Lädt eine Datei begrenzt und ohne Weiterleitungen per WebDAV nach ``ziel``.

    403/404/410 und 304 (bei ``etag``) kommen als ``Download.status`` zurück.
    """
    zugang = _zugang()
    adresse = _dav_wurzel(zugang) + quote(pfad_saeubern(pfad), safe="/")
    headers = {"If-None-Match": etag} if etag else {}
    grenze = settings.NEXTCLOUD_MAX_BYTES
    try:
        with _http(zugang, 30.0) as http, http.stream("GET", adresse, headers=headers) as antwort:
            if antwort.status_code in (304, 403, 404, 410):
                return Download(antwort.status_code)
            _status_pruefen(antwort.status_code)
            if antwort.status_code != 200:
                raise NextcloudFehler(
                    f"Die Nextcloud hat unerwartet geantwortet (Fehler {antwort.status_code}).",
                    status=antwort.status_code,
                )
            laenge = antwort.headers.get("Content-Length", "")
            if laenge.isdigit() and int(laenge) > grenze:
                raise NextcloudFehler(ZU_GROSS, art="zu_gross")
            groesse = 0
            with ziel.open("wb") as datei:
                for teil in antwort.iter_bytes():
                    groesse += len(teil)
                    if groesse > grenze:
                        raise NextcloudFehler(ZU_GROSS, art="zu_gross")
                    datei.write(teil)
            return Download(
                200,
                antwort.headers.get("ETag", "").strip('"')[:500],
                antwort.headers.get("Content-Type", "").split(";")[0][:120],
                groesse,
            )
    except (httpx.HTTPError, httpx.InvalidURL) as fehler:
        logger.info("Nextcloud nicht erreichbar: %s", fehler)
        raise NextcloudFehler(NICHT_ERREICHBAR, art="netz") from fehler


def verbindung_pruefen() -> str | None:
    """``None``, wenn die Nextcloud mit dem Zugang erreichbar ist, sonst eine Meldung."""
    try:
        auflisten("", zeitgrenze=10.0)
    except NextcloudFehler as f:
        if f.status == 404:
            return "Unter dieser Adresse gibt es keine Nextcloud mit diesem Benutzernamen."
        return fehler_in_worten(f)
    return None
