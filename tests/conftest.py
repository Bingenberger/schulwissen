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
        self.anfragen: list[tuple[str, str]] = []  # (Methode, Pfad), alle Anfragen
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

        self.anfragen.append((request.method, unquote(request.url.path)[len(self.PRAEFIX):]))
        if self.nicht_erreichbar:
            raise httpx.ConnectError("Verbindung abgelehnt", request=request)
        erwartet = "Basic " + base64.b64encode(f"{NC_NUTZER}:{NC_PASSWORT}".encode()).decode()
        if request.headers.get("Authorization") != erwartet:
            return httpx.Response(401)
        pfad = unquote(request.url.path)[len(self.PRAEFIX):].strip("/")
        if pfad in self.status:
            return httpx.Response(self.status[pfad])
        if request.method == "PROPFIND":
            if pfad in self.dateien:  # Eigenschaften einer einzelnen Datei
                xml = '<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">'
                xml += self._antwort(pfad, False) + "</d:multistatus>"
                return httpx.Response(207, text=xml)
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


# --- Anmeldung mit Nextcloud (Task 11) ----------------------------------------

OIDC_ISSUER = "https://cloud.example.org"


@pytest.fixture
def oidc_zugang(db, settings):
    """Eine eingerichtete Nextcloud-Anmeldung in den Einstellungen (nicht von der Plattform)."""
    from kern import konfig
    from kern.geheim import verschluesseln
    from kern.models import Einstellungen

    for name in ("OIDC_ISSUER", "OIDC_DISCOVERY_URL", "OIDC_CLIENT_ID", "OIDC_CLIENT_SECRET"):
        setattr(settings, name, "")
    e = Einstellungen.laden()
    e.oidc_issuer = OIDC_ISSUER
    e.oidc_client_id = "schulwissen"
    e.oidc_client_secret_geheim = verschluesseln("client-geheim-nur-fuer-tests")
    e.save()
    return konfig.oidc()


class _FakeAnbieter:
    """Steht für den authlib-Client: kein Netz, Antworten aus dem ``OidcFake``."""

    def __init__(self, fake: OidcFake, zugang):
        self.fake = fake
        self.zugang = zugang

    def _netz(self):
        import requests

        if not self.fake.erreichbar:
            raise requests.ConnectionError("Verbindung abgelehnt")

    def load_server_metadata(self):
        self._netz()
        basis = self.fake.issuer
        return {
            "issuer": basis,
            "authorization_endpoint": basis + "/apps/oidc/authorize",
            "token_endpoint": basis + "/apps/oidc/token",
            "jwks_uri": basis + "/apps/oidc/jwks",
            "userinfo_endpoint": basis + "/apps/oidc/userinfo",
            "id_token_signing_alg_values_supported": self.fake.algorithmen,
        }

    def authorize_redirect(self, request, redirect_uri=None, **kwargs):
        from urllib.parse import urlencode

        from django.http import HttpResponseRedirect

        self._netz()
        self.fake.starts.append({"redirect_uri": redirect_uri, **kwargs})
        self.fake.nonce = kwargs["nonce"]
        ziel = self.fake.issuer + "/apps/oidc/authorize?" + urlencode({"state": kwargs["state"]})
        return HttpResponseRedirect(ziel)

    def _gefiltert(self, claims: dict) -> dict:
        # Gruppen schickt die Nextcloud nur, wenn danach gefragt wurde.
        scope = (self.fake.starts[-1].get("scope") or "").split() if self.fake.starts else []
        if "groups" not in scope:
            claims = {k: v for k, v in claims.items() if k != "groups"}
        return claims

    def authorize_access_token(self, request, **kwargs):
        import base64
        import json

        self._netz()
        self.fake.token_optionen = kwargs
        claims = {"iss": self.fake.issuer, "nonce": self.fake.nonce, **self.fake.claims}
        kopf = base64.urlsafe_b64encode(json.dumps({"alg": self.fake.token_alg}).encode())
        id_token = kopf.decode().rstrip("=") + ".inhalt.signatur"
        return {"access_token": "zugang", "id_token": id_token, "userinfo": self._gefiltert(claims)}

    def userinfo(self, **kwargs):
        self._netz()
        return self._gefiltert({"sub": self.fake.claims.get("sub"), **self.fake.userinfo_claims})


class OidcFake:
    """Gefälschte Nextcloud-Anmeldung: Claims, Erreichbarkeit und Ablauf in der Hand des Tests."""

    def __init__(self):
        self.erreichbar = True
        self.issuer = OIDC_ISSUER
        self.claims: dict = {"sub": "nc-nina", "email": "Nina@Example.org", "name": "Nina Neu"}
        self.userinfo_claims: dict = {}
        self.algorithmen: list[str] = ["RS256"]
        self.token_alg = "RS256"
        self.nonce: str | None = None
        self.starts: list[dict] = []
        self.token_optionen: dict = {}

    def erzeugen(self, zugang):
        return _FakeAnbieter(self, zugang)

    def durchlaufen(self, client, start=None, methode="get", **start_daten):
        """Startet den Ablauf und ruft den Callback mit dem ausgegebenen ``state`` auf."""
        from urllib.parse import parse_qs, urlsplit

        from django.urls import reverse

        start = start or reverse("kern:oidc_anmelden")
        antwort = getattr(client, methode)(start, start_daten)
        if antwort.status_code != 302 or not antwort.url.startswith(self.issuer):
            return antwort
        state = parse_qs(urlsplit(antwort.url).query)["state"][0]
        return client.get(reverse("kern:oidc_callback"), {"state": state, "code": "abc"})


@pytest.fixture
def oidc_fake(oidc_zugang, monkeypatch) -> OidcFake:
    from kern import oidc

    fake = OidcFake()
    monkeypatch.setattr(oidc, "_anbieter_erzeugen", fake.erzeugen)
    return fake


@pytest.fixture
def test_zusatz(settings):
    """Eine registrierte Testfunktion (zunächst aus), nach dem Test wieder entfernt."""
    from kern import zusatz
    from suche.dienste import Treffer

    def quelle(nutzer, begriff, grenze):
        if "zauberwort" not in begriff.casefold():
            return []
        return [Treffer("seite", "Testtreffer", "", "/zusatz-test/", "Test", False)]

    settings.ROOT_URLCONF = "zusatz_urls"
    zusatz.registrieren(
        zusatz.Zusatzfunktion(
            "testfunktion",
            "Testfunktion",
            "Nur für Tests.",
            kachel=zusatz.Kachel("Testkachel", "zusatz_test", "mint", "s-info"),
            navigation=[("Testseite", "zusatz_test")],
            suchquelle=quelle,
        )
    )
    yield
    zusatz._abmelden("testfunktion")


# --- Erweiterungspunkt für Seiten (Arbeitspläne, Task 1) -----------------------

ERW_FARBEN: dict[int, str] = {}


@pytest.fixture
def test_erweiterung(db):
    """Eine registrierte Seitenerweiterung „test“ (an), nach dem Test wieder entfernt.

    Ihre Seiten tragen das Schlagwort „erw“, ihr Bereich heißt „Erw-Bereich“. Der
    Schnappschuss ist die Farbe aus ``ERW_FARBEN`` (nach ``seite.pk``).
    """
    import datetime

    from django.db.models import Q
    from django.utils import timezone
    from django.utils.html import format_html

    from seiten import erweiterung
    from seiten.models import Seite

    class TestErweiterung(erweiterung.Seitenerweiterung):
        schluessel = "test"

        def __init__(self):
            self.an = True
            self.bereich_ziel: str | None = "/erw/"
            self.farben = ERW_FARBEN

        def aktiv(self):
            return self.an

        def seiten(self):
            return Q(schlagworte__contains=["erw"])

        def bereiche(self):
            return Q(name="Erw-Bereich")

        def schnappschuss(self, seite):
            if seite.pk not in ERW_FARBEN:
                return None
            return {"farbe": ERW_FARBEN[seite.pk]}

        def zurueckholen(self, seite, daten):
            ERW_FARBEN[seite.pk] = daten["farbe"]

        def suchtext(self, seite):
            if seite.pk not in ERW_FARBEN:
                return ("", "")
            return ("farbtext " + ERW_FARBEN[seite.pk], "kompetenztext")

        def stand_html(self, stand):
            if "test" not in stand.zusatzdaten:
                return ""
            return format_html("<p>Farbe: {}</p>", stand.zusatzdaten["test"]["farbe"])

        def umleitung(self, seite, aktion):
            return f"/erw/{seite.pk}/" if "erw" in seite.schlagworte else None

        def bereich_umleitung(self, bereich):
            return self.bereich_ziel

        def loeschbar(self, seite):
            return seite.titel != "Fest"

        def verdeckte_beschluesse(self):
            return Q(seite__in=Seite.objects.filter(self.seiten()))

        def beschluss_zeilen(self, nutzer, gremium):
            if gremium is not None and gremium.name != "Schulkonferenz":
                return []
            return [
                erweiterung.BeschlussZeile(
                    "Erw-Gesamt", "/erw/", "Schulkonferenz", datetime.date(2026, 11, 5),
                    timezone.now(), False,
                )
            ]  # fmt: skip

    e = TestErweiterung()
    erweiterung.registrieren(e)
    yield e
    erweiterung._abmelden("test")
    ERW_FARBEN.clear()


# --- Arbeitspläne (Task 3) ------------------------------------------------------


@pytest.fixture
def arbeitsplan_an(db, kollegin):
    """Zusatzfunktion „Arbeitspläne“ an und der Arbeitsplan Deutsch angelegt."""
    from arbeitsplan.dienste import plan_anlegen
    from kern import zusatz

    zusatz.schalten("arbeitsplaene", True)
    plan, _ = plan_anlegen("deutsch", kollegin)
    return plan


@pytest.fixture
def gremium(db):
    """Das Gremium „Lehrerkonferenz“ (von der Migration der Seiten angelegt)."""
    from seiten.models import Gremium

    return Gremium.objects.get_or_create(name="Lehrerkonferenz")[0]


# --- Startseite und Bereiche (Neugestaltung, Task 3) ---------------------------


@pytest.fixture
def bereich(db):
    """Der Bereich „Konzepte“ (von der Migration der Seiten angelegt)."""
    from seiten.models import Bereich

    return Bereich.objects.get(name="Konzepte", eltern=None)


@pytest.fixture
def zweiter_bereich(db):
    """Der Bereich „Abläufe“ (von der Migration der Seiten angelegt)."""
    from seiten.models import Bereich

    return Bereich.objects.get(name="Abläufe", eltern=None)


@pytest.fixture
def seite_in_bereich(kollegin, bereich):
    from seiten.dienste import anlegen

    return anlegen(kollegin, "Hausaufgabenkonzept", "<p>x</p>", bereich=bereich)


@pytest.fixture
def beschluss(kollegin, gremium):
    import datetime

    from seiten import beschluesse
    from seiten.dienste import anlegen

    seite = anlegen(kollegin, "Handyregel auf dem Hof", "<p>x</p>")
    return beschluesse.eintragen(seite, kollegin, gremium=gremium, datum=datetime.date(2026, 12, 3))


@pytest.fixture
def beschluss_nur_betreuung(betreuung, gremium):
    import datetime

    from seiten import beschluesse
    from seiten.dienste import anlegen

    seite = anlegen(betreuung, "Interner Ganztagsbeschluss", "<p>x</p>", nur_betreuung=True)
    return beschluesse.eintragen(
        seite, betreuung, gremium=gremium, datum=datetime.date(2026, 12, 4)
    )


@pytest.fixture
def protokoll_mit_datum(kollegin):
    """Ein datiertes Protokoll im Bereich „Beschlüsse & Protokolle“."""
    import datetime

    from seiten.dienste import anlegen
    from seiten.models import Bereich

    bereich = Bereich.objects.get(name="Beschlüsse & Protokolle", eltern=None)
    return anlegen(
        kollegin, "Lehrerkonferenz 4", "<p>x</p>", bereich=bereich,
        datum=datetime.date(2026, 12, 3),
    )  # fmt: skip
