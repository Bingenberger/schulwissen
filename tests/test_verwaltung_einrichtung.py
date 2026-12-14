"""Verwaltung: Einrichtungs-Checkliste, Schule, Nextcloud, Anmeldung und Ordner (Task 13)."""

from __future__ import annotations

import re

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from kern.geheim import entschluesseln, verschluesseln
from kern.models import Einstellungen, OIDCIdentitaet
from nextcloud import client as nc
from nextcloud.models import NextcloudDatei, Suchordner
from verwaltung import checkliste

JARGON = ("Eintrag", "Fassung", "Zugangsregel", "Dokumenttyp", "abgestimmt")

PLATTFORM = (
    "NEXTCLOUD_URL", "NEXTCLOUD_NUTZER", "NEXTCLOUD_PASSWORT",
    "OIDC_ISSUER", "OIDC_DISCOVERY_URL", "OIDC_CLIENT_ID", "OIDC_CLIENT_SECRET",
)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
HTMX = {"HX-Request": "true"}
SVG = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'


@pytest.fixture(autouse=True)
def ohne_plattform(settings):
    """Standard: nichts von der Plattform gesetzt (einzelne Tests setzen Werte)."""
    for name in PLATTFORM:
        setattr(settings, name, "")


def _seiten() -> list[str]:
    return [
        reverse("verwaltung:start"),
        reverse("verwaltung:schule"),
        reverse("verwaltung:nextcloud"),
        reverse("verwaltung:anmeldung"),
        reverse("verwaltung:ordner"),
    ]


def _feld(html: str, name: str) -> str:
    """Das <input>/<select>-Tag eines Feldes."""
    treffer = re.search(rf'<input[^>]*name="{name}"[^>]*>', html)
    assert treffer, f"Feld {name} fehlt"
    return treffer.group(0)


# --- Zugang -----------------------------------------------------------------


def test_kollegium_kommt_nicht_in_verwaltung(client_kollegin, client):
    for url in [*_seiten(), reverse("verwaltung:ordner_baum")]:
        antwort = client_kollegin.get(url)
        assert antwort.status_code == 403, url
        html = antwort.content.decode()
        assert "nur für die Betreuung" in html
        assert "<main" in html  # freundliche Seite, kein nackter Text
    # Auch Änderungen kommen nicht durch.
    antwort = client_kollegin.post(reverse("verwaltung:schule"), {"schulname": "Gekapert"})
    assert antwort.status_code == 403
    assert Einstellungen.laden().schulname == ""
    antwort = client_kollegin.post(reverse("verwaltung:ueberspringen", args=["schule"]))
    assert antwort.status_code == 403
    assert Einstellungen.laden().uebersprungen == []
    # Ohne Anmeldung geht es zur Anmeldeseite.
    antwort = client.get(reverse("verwaltung:start"))
    assert antwort.status_code == 302
    assert antwort.url.startswith(reverse("kern:anmelden"))


def test_verwaltungslink_im_kopf(client_betreuung):
    html = client_betreuung.get(reverse("kern:konto")).content.decode()
    assert f'href="{reverse("verwaltung:start")}"' in html


# --- Checkliste -------------------------------------------------------------


def test_checkliste_frisch(client_betreuung, betreuung):
    schritte = checkliste.schritte(betreuung)
    assert [s.schluessel for s in schritte] == ["schule", "nextcloud", "anmeldung", "ordner"]
    assert not any(s.erledigt or s.uebersprungen for s in schritte)
    assert [s.url_name for s in schritte] == [
        "verwaltung:schule", "verwaltung:nextcloud", "verwaltung:anmeldung", "verwaltung:ordner",
    ]
    html = client_betreuung.get(reverse("verwaltung:start")).content.decode()
    assert "Fast geschafft!" in html
    assert "Noch 4 Schritte" in html
    assert "Alles eingerichtet" not in html
    for s in schritte:
        assert s.titel in html.replace("&amp;", "&")
        assert reverse(s.url_name) in html


def test_checkliste_erledigt_je_schritt(betreuung, nc_zugang, oidc_zugang):
    e = Einstellungen.laden()
    e.schulname = "GGS Niederkassel"
    e.save()
    erledigt = {s.schluessel: s.erledigt for s in checkliste.schritte(betreuung)}
    # Nextcloud: Zugang allein reicht nicht, erst ein erfolgreicher Test.
    assert erledigt == {"schule": True, "nextcloud": False, "anmeldung": False, "ordner": False}

    from django.utils import timezone

    e.nextcloud_geprueft_am = timezone.now()
    e.save()
    OIDCIdentitaet.objects.create(nutzer=betreuung, issuer=oidc_zugang.issuer, subject="nc-b")
    Suchordner.objects.create(name="Kollegium", pfad="Kollegium")
    assert all(s.erledigt for s in checkliste.schritte(betreuung))


def test_schritt_ueberspringen(client_betreuung, betreuung):
    url = reverse("verwaltung:ueberspringen", args=["nextcloud"])
    assert client_betreuung.get(url).status_code == 405
    antwort = client_betreuung.post(url)
    assert antwort.status_code == 302
    assert Einstellungen.laden().uebersprungen == ["nextcloud"]
    schritt = checkliste.schritte(betreuung)[1]
    assert schritt.uebersprungen and not schritt.erledigt

    html = client_betreuung.get(reverse("verwaltung:start")).content.decode()
    assert "Noch 3 Schritte" in html
    assert "übersprungen" in html

    # Zweimal überspringen bleibt einmal gemerkt.
    client_betreuung.post(url)
    assert Einstellungen.laden().uebersprungen == ["nextcloud"]

    for schluessel in ("schule", "anmeldung"):
        client_betreuung.post(reverse("verwaltung:ueberspringen", args=[schluessel]))
    html = client_betreuung.get(reverse("verwaltung:start")).content.decode()
    assert "Noch ein Schritt" in html

    client_betreuung.post(reverse("verwaltung:ueberspringen", args=["ordner"]))
    html = client_betreuung.get(reverse("verwaltung:start")).content.decode()
    assert "Alles eingerichtet" in html
    assert "Fast geschafft" not in html
    # Die Checkliste ist zugeklappt.
    assert re.search(r'<details class="checkliste"(?![^>]*\bopen\b)[^>]*>', html)

    assert client_betreuung.post(
        reverse("verwaltung:ueberspringen", args=["gibtsnicht"])
    ).status_code == 404
    with pytest.raises(ValueError):
        checkliste.ueberspringen("gibtsnicht")


# --- Schule -----------------------------------------------------------------


def test_schulname_und_logo(client_betreuung, client, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    antwort = client_betreuung.post(
        reverse("verwaltung:schule"),
        {"schulname": "  GGS Niederkassel ", "logo": SimpleUploadedFile("x.png", PNG)},
    )
    assert antwort.status_code == 302
    e = Einstellungen.laden()
    assert e.schulname == "GGS Niederkassel"
    assert e.logo.name.endswith(".png")
    # Im Kopf zu sehen, auch auf der Anmeldeseite ohne Konto.
    html = client.get(reverse("kern:anmelden")).content.decode()
    assert "GGS Niederkassel" in html
    logo = client.get(reverse("kern:logo"))
    assert logo.status_code == 200
    assert logo["Content-Type"] == "image/png"
    assert b"".join(logo.streaming_content) == PNG
    start = client_betreuung.get(reverse("verwaltung:start")).content.decode()
    assert reverse("kern:logo") in start

    # Logo entfernen.
    client_betreuung.post(reverse("verwaltung:schule"), {"schulname": "GGS", "logo_weg": "on"})
    assert not Einstellungen.laden().logo
    assert client.get(reverse("kern:logo")).status_code == 404


@pytest.mark.parametrize(
    "name, inhalt, meldung",
    [
        ("logo.svg", SVG, "PNG, JPG oder WebP"),
        ("logo.png", b"kein bild", "PNG, JPG oder WebP"),
        ("gross.png", PNG + b"\x00" * (1024 * 1024), "höchstens 1 MB"),
    ],
)
def test_logo_nur_kleine_bilder(client_betreuung, settings, tmp_path, name, inhalt, meldung):
    settings.MEDIA_ROOT = tmp_path
    antwort = client_betreuung.post(
        reverse("verwaltung:schule"),
        {"schulname": "GGS", "logo": SimpleUploadedFile(name, inhalt)},
    )
    assert antwort.status_code == 200
    assert meldung in antwort.content.decode()
    e = Einstellungen.laden()
    assert not e.logo
    assert e.schulname == ""


def test_logo_ersetzen_loescht_altes_erst_danach(
    client_betreuung, settings, tmp_path, monkeypatch
):
    from django.core.files.storage import FileSystemStorage

    settings.MEDIA_ROOT = tmp_path
    client_betreuung.post(
        reverse("verwaltung:schule"),
        {"schulname": "GGS", "logo": SimpleUploadedFile("a.png", PNG)},
    )
    alt = Einstellungen.laden().logo
    alt_pfad = alt.path
    assert alt_pfad and (tmp_path / alt.name).exists()

    # Scheitert das Speichern des neuen Bildes, bleibt das alte erhalten.
    def kaputt(self, name, content):
        raise OSError("Platte voll")

    with monkeypatch.context() as m:
        m.setattr(FileSystemStorage, "_save", kaputt)
        with pytest.raises(OSError):
            client_betreuung.post(
                reverse("verwaltung:schule"),
                {"schulname": "GGS", "logo": SimpleUploadedFile("b.png", PNG)},
            )
    assert Einstellungen.laden().logo.name == alt.name
    assert (tmp_path / alt.name).exists()

    # Klappt es, verschwindet das alte Bild.
    client_betreuung.post(
        reverse("verwaltung:schule"),
        {"schulname": "GGS", "logo": SimpleUploadedFile("c.png", PNG)},
    )
    neu = Einstellungen.laden().logo
    assert neu.name != alt.name and (tmp_path / neu.name).exists()
    assert not (tmp_path / alt.name).exists()


# --- Nextcloud --------------------------------------------------------------


def _nextcloud_speichern(c, **werte):
    daten = {
        "nextcloud_url": "https://cloud.example.org/",
        "nextcloud_nutzer": "schulwissen",
        "nextcloud_passwort": "app-passwort",
    } | werte
    return c.post(reverse("verwaltung:nextcloud"), daten)


def _testen(c) -> str:
    return c.post(reverse("verwaltung:nextcloud_testen"), follow=True).content.decode()


def test_nextcloud_speichern_und_testen(client_betreuung, betreuung, fake_dav):
    antwort = _nextcloud_speichern(client_betreuung)
    assert antwort.status_code == 302
    e = Einstellungen.laden()
    assert e.nextcloud_url == "https://cloud.example.org"
    assert e.nextcloud_nutzer == "schulwissen"
    assert e.nextcloud_passwort_geheim and "app-passwort" not in e.nextcloud_passwort_geheim
    assert entschluesseln(e.nextcloud_passwort_geheim) == "app-passwort"
    assert e.nextcloud_geprueft_am is None

    html = _testen(client_betreuung)
    assert "hinweis--gut" in html
    assert Einstellungen.laden().nextcloud_geprueft_am is not None
    assert checkliste.schritte(betreuung)[1].erledigt
    assert client_betreuung.get(reverse("verwaltung:nextcloud_testen")).status_code == 405

    # Neue Adresse: der Test gilt nicht mehr.
    _nextcloud_speichern(
        client_betreuung, nextcloud_url="https://neu.example.org", nextcloud_passwort=""
    )
    assert Einstellungen.laden().nextcloud_geprueft_am is None


def test_nextcloud_ohne_zugang_testen(client_betreuung):
    html = _testen(client_betreuung)
    assert "hinweis--fehler" in html
    assert "Trag bitte zuerst" in html
    assert Einstellungen.laden().nextcloud_geprueft_am is None


def test_nextcloud_test_fehler_in_worten(client_betreuung, fake_dav):
    _nextcloud_speichern(client_betreuung, nextcloud_passwort="falsch")
    html = _testen(client_betreuung)
    assert "hinweis--fehler" in html
    assert nc.FALSCHES_PASSWORT in html
    assert Einstellungen.laden().nextcloud_geprueft_am is None

    _nextcloud_speichern(client_betreuung)
    fake_dav.nicht_erreichbar = True
    html = _testen(client_betreuung)
    assert nc.NICHT_ERREICHBAR in html
    assert Einstellungen.laden().nextcloud_geprueft_am is None


def test_nextcloud_adresse_muss_adresse_sein(client_betreuung):
    antwort = _nextcloud_speichern(client_betreuung, nextcloud_url="cloud.example.org")
    assert antwort.status_code == 200
    assert "https://" in antwort.content.decode()
    assert Einstellungen.laden().nextcloud_url == ""


def test_plattformwerte_gesperrt(client_betreuung, settings):
    settings.NEXTCLOUD_URL = "https://plattform.example.org"
    settings.NEXTCLOUD_PASSWORT = "plattform-geheim"
    settings.OIDC_CLIENT_ID = "plattform-client"

    html = client_betreuung.get(reverse("verwaltung:nextcloud")).content.decode()
    assert "disabled" in _feld(html, "nextcloud_url")
    assert "disabled" in _feld(html, "nextcloud_passwort")
    assert "disabled" not in _feld(html, "nextcloud_nutzer")
    assert "von der Schulplattform gesetzt" in html
    assert "plattform-geheim" not in html

    _nextcloud_speichern(
        client_betreuung, nextcloud_url="https://boese.example.org", nextcloud_passwort="neu"
    )
    e = Einstellungen.laden()
    assert e.nextcloud_url == ""
    assert e.nextcloud_passwort_geheim == ""
    assert e.nextcloud_nutzer == "schulwissen"

    html = client_betreuung.get(reverse("verwaltung:anmeldung")).content.decode()
    assert "disabled" in _feld(html, "client_id")
    assert "von der Schulplattform gesetzt" in html
    client_betreuung.post(
        reverse("verwaltung:anmeldung"),
        {"adresse": "https://cloud.example.org", "client_id": "boese", "client_secret": "x"},
    )
    assert Einstellungen.laden().oidc_client_id == ""


def test_plattform_issuer_sperrt_auch_discovery(client_betreuung, settings):
    settings.OIDC_ISSUER = "https://plattform.example.org"
    html = client_betreuung.get(reverse("verwaltung:anmeldung")).content.decode()
    assert "disabled" in _feld(html, "adresse")
    assert "disabled" in _feld(html, "discovery_url")
    assert 'value="https://plattform.example.org"' in _feld(html, "adresse")
    client_betreuung.post(
        reverse("verwaltung:anmeldung"),
        {"adresse": "https://boese.example.org", "discovery_url": "https://boese.example.org/d"},
    )
    e = Einstellungen.laden()
    assert (e.oidc_issuer, e.oidc_discovery_url) == ("", "")


def test_passwort_leer_heisst_unveraendert(client_betreuung, nc_zugang):
    vorher = Einstellungen.laden().nextcloud_passwort_geheim
    html = client_betreuung.get(reverse("verwaltung:nextcloud")).content.decode()
    assert "value=" not in _feld(html, "nextcloud_passwort")
    assert "app-passwort" not in html
    assert vorher not in html

    _nextcloud_speichern(client_betreuung, nextcloud_url=nc_zugang.url, nextcloud_passwort="")
    assert Einstellungen.laden().nextcloud_passwort_geheim == vorher

    # Für das Client-Geheimnis gilt dasselbe.
    e = Einstellungen.laden()
    e.oidc_client_secret_geheim = verschluesseln("client-geheim")
    e.save()
    token = e.oidc_client_secret_geheim
    html = client_betreuung.get(reverse("verwaltung:anmeldung")).content.decode()
    assert "client-geheim" not in html and token not in html
    client_betreuung.post(
        reverse("verwaltung:anmeldung"),
        {"adresse": "https://cloud.example.org", "client_id": "sw", "client_secret": ""},
    )
    assert Einstellungen.laden().oidc_client_secret_geheim == token


def test_geheimnis_nicht_lesbar_bittet_um_neues(client_betreuung, betreuung, nc_zugang):
    from django.test import override_settings

    # Mit einem anderen Schlüssel verschlüsselt, etwa vor einem Umzug der App.
    with override_settings(SECRET_KEY="ein-ganz-anderer-schluessel"):
        fremd = verschluesseln("app-passwort")
    e = Einstellungen.laden()
    e.nextcloud_passwort_geheim = fremd
    e.save()
    html = client_betreuung.get(reverse("verwaltung:nextcloud")).content.decode()
    assert "Trag das App-Passwort bitte neu ein" in html
    assert not checkliste.schritte(betreuung)[1].erledigt


# --- Anmeldung mit Nextcloud ------------------------------------------------


def test_anmeldung_leitet_issuer_ab(client_betreuung):
    html = client_betreuung.get(reverse("verwaltung:anmeldung")).content.decode()
    from kern import oidc

    assert f'value="{oidc.redirect_uri()}"' in html
    assert "readonly" in _feld(html, "redirect_uri")
    assert "OpenID Connect Provider" in html
    assert "Mein Konto mit Nextcloud verbinden und testen" in html

    antwort = client_betreuung.post(
        reverse("verwaltung:anmeldung"),
        {"adresse": "https://cloud.schule.de/", "client_id": "sw", "client_secret": "geheim"},
    )
    assert antwort.status_code == 302
    e = Einstellungen.laden()
    assert e.oidc_issuer == "https://cloud.schule.de"
    assert e.oidc_discovery_url == "https://cloud.schule.de/index.php/apps/oidc/openid-configuration"
    assert e.oidc_client_id == "sw"
    assert entschluesseln(e.oidc_client_secret_geheim) == "geheim"

    # Unter „Erweitert“ lässt sich beides abweichend eintragen.
    client_betreuung.post(
        reverse("verwaltung:anmeldung"),
        {
            "adresse": "https://cloud.schule.de",
            "issuer": "https://login.schule.de",
            "discovery_url": "https://login.schule.de/.well-known/openid-configuration",
            "client_id": "sw",
        },
    )
    e = Einstellungen.laden()
    assert e.oidc_issuer == "https://login.schule.de"
    assert e.oidc_discovery_url == "https://login.schule.de/.well-known/openid-configuration"

    html = client_betreuung.get(reverse("verwaltung:anmeldung")).content.decode()
    # Verbinden-Knopf führt zum Kern.
    assert f'action="{reverse("kern:oidc_verbinden")}"' in html


def test_anmeldung_gruppe_erst_nach_test(client_betreuung, oidc_zugang):
    html = client_betreuung.get(reverse("verwaltung:anmeldung")).content.decode()
    assert "disabled" in _feld(html, "gruppe")
    client_betreuung.post(
        reverse("verwaltung:anmeldung"),
        {"adresse": oidc_zugang.issuer, "client_id": "schulwissen", "gruppe": "Lehrkräfte"},
    )
    assert Einstellungen.laden().oidc_gruppe == ""

    e = Einstellungen.laden()
    e.oidc_gruppen_verfuegbar = True
    e.save()
    html = client_betreuung.get(reverse("verwaltung:anmeldung")).content.decode()
    assert "disabled" not in _feld(html, "gruppe")
    client_betreuung.post(
        reverse("verwaltung:anmeldung"),
        {"adresse": oidc_zugang.issuer, "client_id": "schulwissen", "gruppe": " Lehrkräfte "},
    )
    assert Einstellungen.laden().oidc_gruppe == "Lehrkräfte"


def test_anmeldung_aenderung_setzt_test_zurueck(client_betreuung, oidc_zugang):
    from django.utils import timezone

    e = Einstellungen.laden()
    e.oidc_geprueft_am = timezone.now()
    e.save()
    client_betreuung.post(
        reverse("verwaltung:anmeldung"),
        {"adresse": "https://andere.example.org", "client_id": "schulwissen"},
    )
    assert Einstellungen.laden().oidc_geprueft_am is None


@pytest.mark.parametrize(
    "aenderung",
    [
        {"adresse": "https://andere.example.org"},
        {"client_id": "anderer-client"},
        {"client_secret": "neues-geheimnis"},
    ],
)
def test_anmeldung_aenderung_vergisst_gruppen(client_betreuung, oidc_zugang, aenderung):
    e = Einstellungen.laden()
    e.oidc_gruppen_verfuegbar = True
    e.save()
    daten = {"adresse": oidc_zugang.issuer, "client_id": "schulwissen"} | aenderung
    client_betreuung.post(reverse("verwaltung:anmeldung"), daten)
    # Ob der neue Anbieter Gruppen mitschickt, ist wieder offen.
    assert Einstellungen.laden().oidc_gruppen_verfuegbar is None
    html = client_betreuung.get(reverse("verwaltung:anmeldung")).content.decode()
    assert "disabled" in _feld(html, "gruppe")


def test_anmeldung_ohne_aenderung_behaelt_gruppen(client_betreuung, oidc_zugang):
    from verwaltung.formulare import oidc_discovery

    e = Einstellungen.laden()
    e.oidc_discovery_url = oidc_discovery(oidc_zugang.issuer)  # wie nach dem ersten Speichern
    e.oidc_gruppen_verfuegbar = True
    e.save()
    client_betreuung.post(
        reverse("verwaltung:anmeldung"),
        {"adresse": oidc_zugang.issuer, "client_id": "schulwissen", "gruppe": "Lehrkräfte"},
    )
    e = Einstellungen.laden()
    assert e.oidc_gruppen_verfuegbar is True and e.oidc_gruppe == "Lehrkräfte"


def test_client_geheimnis_nicht_lesbar_in_checkliste(client_betreuung, betreuung, oidc_zugang):
    from django.test import override_settings

    with override_settings(SECRET_KEY="ein-ganz-anderer-schluessel"):
        fremd = verschluesseln("client-geheim")
    e = Einstellungen.laden()
    e.oidc_client_secret_geheim = fremd
    e.save()
    html = client_betreuung.get(reverse("verwaltung:start")).content.decode()
    assert "Trag das Client-Geheimnis bitte neu ein." in html


# --- Ordner -----------------------------------------------------------------


def test_ordner_hinzufuegen_und_sofort(client_betreuung, nc_zugang, fake_dav, monkeypatch):
    fake_dav.datei("Kollegium/Konzepte/Hausaufgaben.pdf", b"%PDF", "e1")
    fake_dav.datei("Kollegium/Liste.docx", b"x", "e2")
    fake_dav.datei("Privat/geheim.txt", b"x", "e3")

    # Baum: nur Ordner, eine Ebene.
    html = client_betreuung.get(reverse("verwaltung:ordner_baum"), headers=HTMX).content.decode()
    assert "Kollegium" in html and "Privat" in html
    html = client_betreuung.get(
        reverse("verwaltung:ordner_baum"), {"pfad": "Kollegium"}, headers=HTMX
    ).content.decode()
    assert "Konzepte" in html
    assert "Liste.docx" not in html
    assert "Dateien in freigegebenen Ordnern kann das ganze Kollegium finden." in (
        client_betreuung.get(reverse("verwaltung:ordner")).content.decode()
    )

    # Hinzufügen ohne Namen: Name aus dem letzten Teil des Pfads.
    antwort = client_betreuung.post(
        reverse("verwaltung:ordner"),
        {"pfad": "/Kollegium/Konzepte/", "name": "", "unterordner": "on"},
    )
    assert antwort.status_code == 302
    ordner = Suchordner.objects.get()
    assert (ordner.name, ordner.pfad, ordner.unterordner, ordner.sofort) == (
        "Konzepte", "Kollegium/Konzepte", True, True,
    )

    # Überschneidung: Fehlermeldung in Alltagssprache.
    antwort = client_betreuung.post(
        reverse("verwaltung:ordner"), {"pfad": "Kollegium", "name": "Alles", "unterordner": "on"}
    )
    assert antwort.status_code == 200
    assert "überschneidet sich mit „Konzepte“" in antwort.content.decode()
    # Einen Ordner, den es nicht gibt, kann man nicht hinzufügen.
    antwort = client_betreuung.post(
        reverse("verwaltung:ordner"), {"pfad": "Gibtsnicht", "name": "X"}
    )
    assert nc.ORDNER_FEHLT in antwort.content.decode()
    assert Suchordner.objects.count() == 1

    # Liste: Dateizahl, Fehler in Worten, Jetzt aktualisieren.
    from datetime import timedelta

    from django.utils import timezone

    Suchordner.objects.filter(pk=ordner.pk).update(
        sofort=False, dateizahl=17, fehler=nc.KEIN_ZUGRIFF,
        zuletzt_geprueft=timezone.now() - timedelta(hours=3),
    )
    html = client_betreuung.get(reverse("verwaltung:ordner")).content.decode()
    assert "17 Dateien" in html
    assert "vor 3 Stunden" in html
    assert nc.KEIN_ZUGRIFF in html

    url = reverse("verwaltung:ordner_aktualisieren", args=[ordner.pk])
    assert client_betreuung.get(url).status_code == 405
    html = client_betreuung.post(url, follow=True).content.decode()
    assert "Wird beim nächsten Durchlauf aktualisiert – meist innerhalb von 15 Minuten." in html
    assert Suchordner.objects.get().sofort is True

    # Entfernen löscht auch die gefundenen Dateien aus der Suche.
    NextcloudDatei.objects.create(
        ordner=ordner, pfad="Kollegium/Konzepte/Hausaufgaben.pdf", name="H"
    )
    url = reverse("verwaltung:ordner_entfernen", args=[ordner.pk])
    assert client_betreuung.get(url).status_code == 405
    assert client_betreuung.post(url).status_code == 302
    assert not Suchordner.objects.exists()
    assert not NextcloudDatei.objects.exists()
    assert client_betreuung.post(url).status_code == 404


def test_ordner_ohne_javascript(client_betreuung, nc_zugang, fake_dav):
    fake_dav.datei("Kollegium/Konzepte/a.pdf", b"%PDF", "e1")
    fake_dav.datei("Kollegium/Liste.docx", b"x", "e2")
    # Der Baum-Link ohne HTMX führt zur ganzen Seite mit dieser Ebene.
    antwort = client_betreuung.get(reverse("verwaltung:ordner_baum"), {"pfad": "Kollegium"})
    assert antwort.status_code == 302
    html = client_betreuung.get(antwort.url).content.decode()
    assert "Konzepte" in html
    assert "Eine Ebene nach oben" in html
    # „Auswählen“ ohne JavaScript füllt das Formular vor.
    html = client_betreuung.get(
        reverse("verwaltung:ordner"), {"wahl": "Kollegium/Konzepte"}
    ).content.decode()
    assert 'value="Kollegium/Konzepte"' in html
    assert 'value="Konzepte"' in html
    # Eine Datei ist kein Ordner.
    antwort = client_betreuung.post(
        reverse("verwaltung:ordner"), {"pfad": "Kollegium/Liste.docx", "name": "Liste"}
    )
    assert nc.ORDNER_FEHLT in antwort.content.decode()
    assert not Suchordner.objects.exists()


def test_ordnerbaum_fehler_in_worten(client_betreuung, nc_zugang, fake_dav):
    fake_dav.nicht_erreichbar = True
    html = client_betreuung.get(reverse("verwaltung:ordner_baum"), headers=HTMX).content.decode()
    assert nc.NICHT_ERREICHBAR in html
    assert "hinweis--fehler" in html


def test_ordner_ohne_nextcloud(client_betreuung):
    html = client_betreuung.get(reverse("verwaltung:ordner")).content.decode()
    assert "Richte zuerst die Verbindung zur Nextcloud ein" in html
    assert reverse("verwaltung:nextcloud") in html


# --- Sprache ----------------------------------------------------------------


def test_kein_jargon_in_verwaltung(client_betreuung, client_kollegin, nc_zugang, fake_dav):
    fake_dav.datei("Kollegium/a.txt", b"x", "e")
    Suchordner.objects.create(name="Kollegium", pfad="Kollegium", fehler=nc.ORDNER_FEHLT)
    antworten = [client_betreuung.get(url) for url in _seiten()]
    antworten.append(client_betreuung.get(reverse("verwaltung:ordner_baum"), headers=HTMX))
    antworten.append(client_kollegin.get(reverse("verwaltung:start")))
    for antwort in antworten:
        html = antwort.content.decode()
        for wort in JARGON:
            assert wort not in html, (antwort.request["PATH_INFO"], wort)
