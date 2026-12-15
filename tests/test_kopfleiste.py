"""Kopfleiste: Hauptbereiche, Menü am Handy (ohne JS), Lupe."""

import re

from django.contrib.auth.models import AnonymousUser
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from kern import zusatz
from kern.kontext import _hauptnavigation, oberflaeche


def _nav(html: str) -> str:
    return html.split('<nav class="kopf__nav"', 1)[1].split("</nav>", 1)[0]


def _titel(html: str) -> list[str]:
    return [t.strip() for t in re.findall(r">([^<>]+)</a>", _nav(html))]


def test_reihenfolge_ohne_dateien(client_kollegin):
    html = client_kollegin.get("/").content.decode()
    assert _titel(html) == ["Start", "Bereiche", "Beschlüsse"]


def test_dateien_nur_mit_suchordner(client_kollegin, suchordner):
    html = client_kollegin.get("/").content.decode()
    assert _titel(html) == ["Start", "Bereiche", "Beschlüsse", "Dateien"]
    assert f'href="{reverse("nextcloud:uebersicht")}"' in _nav(html)


def test_zusatz_nach_dateien(client_kollegin, suchordner, test_zusatz):
    zusatz.schalten("testfunktion", True)
    html = client_kollegin.get(reverse("seiten:bereiche")).content.decode()
    assert _titel(html) == ["Start", "Bereiche", "Beschlüsse", "Dateien", "Testseite"]
    assert 'href="/zusatz-test/"' in _nav(html)
    assert "kopf__zusatz" not in html  # die alte Ausgabe entfällt


def test_zusatz_aus_nicht_in_navigation(client_kollegin, test_zusatz):
    html = client_kollegin.get(reverse("seiten:bereiche")).content.decode()
    assert "Testseite" not in html


def test_aktiv_markiert(client_kollegin):
    html = client_kollegin.get(reverse("seiten:bereiche")).content.decode()
    nav = _nav(html)
    assert re.search(r'aria-current="page"[^>]*>\s*Bereiche\s*</a>', nav)
    assert nav.count('aria-current="page"') == 1


def test_aktiv_start_und_zusatz(client_kollegin, test_zusatz):
    nav = _nav(client_kollegin.get("/").content.decode())
    assert re.search(r'aria-current="page"[^>]*>\s*Start\s*</a>', nav)
    assert nav.count('aria-current="page"') == 1
    zusatz.schalten("testfunktion", True)
    # Die Testseite antwortet ohne Vorlage; darum die Kontextvariable prüfen.
    anfrage = client_kollegin.get("/zusatz-test/").wsgi_request
    eintraege = list(oberflaeche(anfrage)["hauptnavigation"])
    assert [e.titel for e in eintraege if e.aktiv] == ["Testseite"]


def test_menue_ohne_js(client_kollegin):
    html = client_kollegin.get("/").content.decode()
    assert '<details class="kopf__menue"' in html and "<summary" in html
    menue = html.split('<details class="kopf__menue"', 1)[1].split("</details>", 1)[0]
    assert ">Bereiche</a>" in menue and ">Beschlüsse</a>" in menue
    assert "x-show" not in menue and "x-cloak" not in menue
    assert 'class="kopf__lupe"' in html and reverse("suche:ergebnisse") in html


def test_startseite_ohne_kopfsuche_aber_mit_lupe(client_kollegin):
    html = client_kollegin.get("/").content.decode()
    assert "kopf__suche" not in html and 'class="kopf__lupe"' in html
    html = client_kollegin.get(reverse("seiten:bereiche")).content.decode()
    assert "kopf__suche" in html


def test_anmeldung_nur_marke(client, db):
    for name in ("kern:anmelden", "kern:passwort_vergessen"):
        html = client.get(reverse(name)).content.decode()
        assert "kopf__nav" not in html and "kopf__menue" not in html and "kopf__lupe" not in html
        assert 'class="marke' in html


def test_navigation_kostet_hoechstens_eine_abfrage(client_kollegin):
    with CaptureQueriesContext(connection) as abfragen:
        client_kollegin.get(reverse("seiten:bereiche"))
    ordner = [q for q in abfragen.captured_queries if "nextcloud_suchordner" in q["sql"]]
    assert len(ordner) == 1  # Navigation und Menü teilen sich eine Abfrage


def test_abgemeldet_leer(rf, db):
    anfrage = rf.get("/")
    anfrage.user = AnonymousUser()
    with CaptureQueriesContext(connection) as abfragen:
        assert list(oberflaeche(anfrage)["hauptnavigation"]) == []
    assert not [q for q in abfragen.captured_queries if "suchordner" in q["sql"]]


def test_zusatzeintrag_unter_wurzel_nie_aktiv(client_kollegin):
    """Ein Zusatzeintrag mit der URL „/“ würde sonst auf jeder Seite hervorgehoben."""
    anfrage = client_kollegin.get(reverse("seiten:bereiche")).wsgi_request
    eintraege = _hauptnavigation(anfrage, [("Wurzel", "kern:startseite")])
    assert eintraege[-1].titel == "Wurzel" and eintraege[-1].url == "/"
    assert not eintraege[-1].aktiv
    assert [e.titel for e in eintraege if e.aktiv] == ["Bereiche"]
