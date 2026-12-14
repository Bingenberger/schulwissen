"""Gemeinsame Fixtures."""

from __future__ import annotations

import pytest
from django.test import Client

from kern.models import Nutzer


@pytest.fixture
def kollegin(db) -> Nutzer:
    return Nutzer.objects.create_user(
        "anna@example.org", "pw-1234567890", anzeigename="Anna Kaiser", kuerzel="KAI"
    )


@pytest.fixture
def betreuung(db) -> Nutzer:
    return Nutzer.objects.create_user(
        "bernd@example.org", "pw-1234567890", anzeigename="Bernd Betreuer", ist_betreuung=True
    )


def _eingeloggt(nutzer: Nutzer) -> Client:
    client = Client()
    client.force_login(nutzer)
    return client


@pytest.fixture
def client_kollegin(kollegin) -> Client:
    return _eingeloggt(kollegin)


@pytest.fixture
def client_betreuung(betreuung) -> Client:
    return _eingeloggt(betreuung)


# --- Nextcloud (Task 8) ------------------------------------------------------

NC_NUTZER = "schulwissen"
NC_PASSWORT = "app-passwort"


@pytest.fixture
def nc_zugang(db, settings):
    """Ein gesetzter Nextcloud-Zugang in den Einstellungen (nicht von der Plattform)."""
    from kern import konfig
    from kern.geheim import verschluesseln
    from kern.models import Einstellungen

    for name in ("NEXTCLOUD_URL", "NEXTCLOUD_NUTZER", "NEXTCLOUD_PASSWORT"):
        setattr(settings, name, "")
    e = Einstellungen.laden()
    e.nextcloud_url = "https://cloud.example.org"
    e.nextcloud_nutzer = NC_NUTZER
    e.nextcloud_passwort_geheim = verschluesseln(NC_PASSWORT)
    e.save()
    return konfig.nextcloud()


def _eltern(pfad: str) -> str:
    return pfad.rsplit("/", 1)[0] if "/" in pfad else ""


class FakeDav:
    """Gefälschtes WebDAV der Nextcloud: Dateien mit Inhalt und ETag, Ordner ergeben sich."""

    PRAEFIX = f"/remote.php/dav/files/{NC_NUTZER}/"

    def __init__(self):
        self.dateien: dict[str, tuple[bytes, str]] = {}
        self.status: dict[str, int] = {}  # feste Antwort für PROPFIND und GET
        self.status_get: dict[str, int] = {}  # nur für GET
        self.abrufe: list[str] = []
        self.nicht_erreichbar = False

    def datei(self, pfad: str, inhalt: bytes | str, etag: str) -> None:
        if isinstance(inhalt, str):
            inhalt = inhalt.encode()
        self.dateien[pfad] = (inhalt, etag)

    def _ordner(self) -> set[str]:
        ordner = {""}
        for pfad in self.dateien:
            teile = pfad.split("/")[:-1]
            for i in range(1, len(teile) + 1):
                ordner.add("/".join(teile[:i]))
        return ordner

    def _antwort(self, pfad: str, ist_ordner: bool) -> str:
        from urllib.parse import quote

        href = self.PRAEFIX + quote(pfad) + ("/" if ist_ordner and pfad else "")
        if ist_ordner:
            prop = "<d:resourcetype><d:collection/></d:resourcetype>"
        else:
            inhalt, etag = self.dateien[pfad]
            prop = (
                "<d:resourcetype/>"
                f"<d:getcontentlength>{len(inhalt)}</d:getcontentlength>"
                "<d:getcontenttype>application/octet-stream</d:getcontenttype>"
                f'<d:getetag>"{etag}"</d:getetag>'
                "<d:getlastmodified>Mon, 07 Dec 2026 10:00:00 GMT</d:getlastmodified>"
            )
        return (
            f"<d:response><d:href>{href}</d:href><d:propstat><d:prop>{prop}</d:prop>"
            "<d:status>HTTP/1.1 200 OK</d:status></d:propstat></d:response>"
        )

    def __call__(self, request):
        import base64
        from urllib.parse import unquote

        import httpx

        if self.nicht_erreichbar:
            raise httpx.ConnectError("Verbindung abgelehnt", request=request)
        erwartet = "Basic " + base64.b64encode(f"{NC_NUTZER}:{NC_PASSWORT}".encode()).decode()
        if request.headers.get("Authorization") != erwartet:
            return httpx.Response(401)
        pfad = unquote(request.url.path)[len(self.PRAEFIX):].strip("/")
        if pfad in self.status:
            return httpx.Response(self.status[pfad])
        if request.method == "PROPFIND":
            ordner = self._ordner()
            if pfad not in ordner:
                return httpx.Response(404)
            teile = [self._antwort(pfad, True)]
            for o in sorted(ordner):
                if o and _eltern(o) == pfad:
                    teile.append(self._antwort(o, True))
            for d in sorted(self.dateien):
                if _eltern(d) == pfad:
                    teile.append(self._antwort(d, False))
            xml = '<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">' + "".join(teile)
            return httpx.Response(207, text=xml + "</d:multistatus>")
        if request.method == "GET":
            if pfad in self.status_get:
                return httpx.Response(self.status_get[pfad])
            if pfad not in self.dateien:
                return httpx.Response(404)
            self.abrufe.append(pfad)
            inhalt, etag = self.dateien[pfad]
            return httpx.Response(200, content=inhalt, headers={"ETag": f'"{etag}"'})
        return httpx.Response(405)


@pytest.fixture
def fake_dav(monkeypatch) -> FakeDav:
    import httpx

    from nextcloud import client

    dav = FakeDav()
    monkeypatch.setattr(client, "_transport", httpx.MockTransport(dav))
    return dav


@pytest.fixture
def suchordner(db):
    from nextcloud.models import Suchordner

    return Suchordner.objects.create(name="Kollegium", pfad="Kollegium")
