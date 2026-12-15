"""Pausenhof-Gerüst: Anmeldung, Passwort, Kopf mit Personenmenü."""

from __future__ import annotations

import re

import pytest
from django.conf import settings as django_settings
from django.test import Client
from django.urls import reverse

from kern.kontext import oberflaeche
from kern.models import Einstellungen

JARGON = ("Eintrag", "Fassung", "Zugangsregel", "Dokumenttyp", "abgestimmt")


@pytest.fixture(autouse=True)
def ohne_plattform_oidc(settings):
    for name in ("OIDC_ISSUER", "OIDC_DISCOVERY_URL", "OIDC_CLIENT_ID", "OIDC_CLIENT_SECRET"):
        setattr(settings, name, "")


def _oidc_einrichten(settings):
    settings.OIDC_ISSUER = "https://cloud.example.org"
    settings.OIDC_CLIENT_ID = "schulwissen"
    settings.OIDC_CLIENT_SECRET = "geheim"


# --- Anmeldeseite -------------------------------------------------------------


def test_anmeldeseite_zeigt_nextcloud_nur_wenn_eingerichtet(client, db, settings):
    html = client.get(reverse("kern:anmelden")).content.decode()
    assert "Mit Nextcloud anmelden" not in html
    assert "/anmelden/nextcloud" not in html
    # Ohne Nextcloud ist die Passwort-Anmeldung gleich offen.
    assert re.search(r"<details[^>]*\bopen\b", html)
    assert 'name="username"' in html

    _oidc_einrichten(settings)
    html = client.get(reverse("kern:anmelden")).content.decode()
    assert "Mit Nextcloud anmelden" in html
    assert 'href="/anmelden/nextcloud"' in html
    # Mit Nextcloud ist „Mit Passwort anmelden“ eingeklappt.
    assert "Mit Passwort anmelden" in html
    assert not re.search(r"<details[^>]*\bopen\b", html)
    assert 'style="' not in html.split("<main", 1)[1]  # keine Inline-Styles


def test_anmeldeseite_zeigt_schulname(client, db):
    e = Einstellungen.laden()
    e.schulname = "GGS Niederkassel"
    e.save()
    assert "GGS Niederkassel" in client.get(reverse("kern:anmelden")).content.decode()


def test_anmeldeseite_nutzt_pausenhof_css(client, db):
    html = client.get(reverse("kern:anmelden")).content.decode()
    assert "pausenhof.css" in html


def test_kein_jargon_auf_anmeldeseite(client, db):
    html = client.get(reverse("kern:anmelden")).content.decode()
    for wort in JARGON:
        assert wort not in html


def test_startseite_ohne_anmeldung_fuehrt_zur_anmeldung(client, db):
    antwort = client.get("/")
    assert antwort.status_code == 302
    assert antwort.url.startswith(reverse("kern:anmelden"))
    assert "next=/" in antwort.url


def test_anmelden_mit_passwort(client, kollegin):
    antwort = client.post(
        reverse("kern:anmelden"), {"username": "anna@example.org", "password": "pw-1234567890"}
    )
    assert antwort.status_code == 302
    assert antwort.url == "/"
    assert client.get("/").status_code == 200


def test_anmelden_mit_falschem_passwort_freundliche_meldung(client, kollegin):
    antwort = client.post(
        reverse("kern:anmelden"), {"username": "anna@example.org", "password": "falsch"}
    )
    assert antwort.status_code == 200
    html = antwort.content.decode()
    assert "hinweis" in html
    # Nach einem Fehler bleibt der Passwortteil aufgeklappt.
    assert re.search(r"<details[^>]*\bopen\b", html)


def test_angemeldet_auf_anmeldeseite_geht_weiter(client_kollegin):
    antwort = client_kollegin.get(reverse("kern:anmelden"))
    assert antwort.status_code == 302


# --- Passwort vergessen / neu / ändern ---------------------------------------


def test_passwort_vergessen_schickt_mail(client, kollegin, mailoutbox):
    seite = client.get(reverse("kern:passwort_vergessen")).content.decode()
    assert 'name="email"' in seite
    antwort = client.post(reverse("kern:passwort_vergessen"), {"email": "anna@example.org"})
    assert antwort.status_code == 302
    assert len(mailoutbox) == 1
    mail = mailoutbox[0]
    assert mail.to == ["anna@example.org"]
    assert "Anna" in mail.body
    link = re.search(r"https?://\S+/passwort-neu/\S+", mail.body).group(0)

    # Der Link führt zur Seite für das neue Passwort.
    pfad = link.split("://", 1)[1].split("/", 1)[1]
    seite = client.get("/" + pfad, follow=True)
    assert seite.status_code == 200
    ziel = seite.redirect_chain[-1][0] if seite.redirect_chain else "/" + pfad
    antwort = client.post(
        ziel, {"new_password1": "Sonnenblume-42", "new_password2": "Sonnenblume-42"}
    )
    assert antwort.status_code == 302
    kollegin.refresh_from_db()
    assert kollegin.check_password("Sonnenblume-42")
    fertig = client.get(antwort.url).content.decode()
    assert reverse("kern:anmelden") in fertig


def test_passwort_vergessen_unbekannte_adresse_verraet_nichts(client, db, mailoutbox):
    antwort = client.post(
        reverse("kern:passwort_vergessen"), {"email": "niemand@example.org"}, follow=True
    )
    assert antwort.status_code == 200
    assert len(mailoutbox) == 0
    assert "E-Mail" in antwort.content.decode()


def test_passwort_aendern(client_kollegin, kollegin):
    antwort = client_kollegin.post(
        reverse("kern:passwort_aendern"),
        {
            "old_password": "pw-1234567890",
            "new_password1": "Regenbogen-77",
            "new_password2": "Regenbogen-77",
        },
    )
    assert antwort.status_code == 302
    kollegin.refresh_from_db()
    assert kollegin.check_password("Regenbogen-77")


def test_passwort_aendern_verlangt_anmeldung(client, db):
    antwort = client.get(reverse("kern:passwort_aendern"))
    assert antwort.status_code == 302
    assert antwort.url.startswith(reverse("kern:anmelden"))


# --- Kopf, Personenmenü, Mein Konto -------------------------------------------


def test_konto_zeigt_name_mail_und_passwortlink(client_kollegin):
    html = client_kollegin.get(reverse("kern:konto")).content.decode()
    assert "Anna Kaiser" in html
    assert "anna@example.org" in html
    assert reverse("kern:passwort_aendern") in html


def test_konto_verlangt_anmeldung(client, db):
    antwort = client.get(reverse("kern:konto"))
    assert antwort.status_code == 302
    assert antwort.url.startswith(reverse("kern:anmelden"))


def test_kopf_mit_suchfeld_und_schulname(client_kollegin, db):
    e = Einstellungen.laden()
    e.schulname = "GGS Niederkassel"
    e.save()
    html = client_kollegin.get(reverse("kern:konto")).content.decode()
    assert "GGS Niederkassel" in html
    assert re.search(r'<form[^>]*action="/suche/"', html)
    assert 'name="q"' in html
    assert "htmx.min.js" in html and "alpine.min.js" in html


def test_verwaltungslink_nur_fuer_betreuung(client_kollegin, client_betreuung):
    kollegium = client_kollegin.get(reverse("kern:konto")).content.decode()
    betreuung = client_betreuung.get(reverse("kern:konto")).content.decode()
    assert 'href="/verwaltung/"' not in kollegium
    assert 'href="/verwaltung/"' in betreuung
    for html in (kollegium, betreuung):
        assert "Mein Konto" in html
        assert "Abmelden" in html


def test_abmelden_ist_formular_mit_csrf(client_kollegin):
    html = client_kollegin.get(reverse("kern:konto")).content.decode()
    ziel = reverse("kern:abmelden")
    form = re.search(rf'<form[^>]*method="post"[^>]*action="{ziel}".*?</form>', html, re.S)
    assert form, "Abmelden muss ein POST-Formular sein"
    assert "csrfmiddlewaretoken" in form.group(0)


def test_abmelden_per_post(kollegin):
    client = Client(enforce_csrf_checks=True)
    client.force_login(kollegin)
    html = client.get(reverse("kern:konto")).content.decode()
    token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', html).group(1)
    antwort = client.post(reverse("kern:abmelden"), {"csrfmiddlewaretoken": token})
    assert antwort.status_code == 302
    assert antwort.url == reverse("kern:anmelden")
    assert client.get("/").status_code == 302


def test_kein_jargon_im_konto(client_betreuung):
    html = client_betreuung.get(reverse("kern:konto")).content.decode()
    for wort in JARGON:
        assert wort not in html


# --- Kontext und Gestaltung ---------------------------------------------------


def test_kontextprozessor(rf, kollegin, betreuung):
    anfrage = rf.get("/")
    anfrage.user = kollegin
    werte = oberflaeche(anfrage)
    assert werte["schule"] == Einstellungen.laden()
    assert werte["ist_betreuung"] is False
    assert werte["zusatz_kacheln"] == []
    anfrage.user = betreuung
    assert oberflaeche(anfrage)["ist_betreuung"] is True


def test_pausenhof_css_hat_farben_und_bausteine():
    css = (django_settings.BASIS / "dateien" / "pausenhof.css").read_text()
    for farbe in ("#fff8ef", "#3b2f2a", "#ff8a5b", "#ffe1d3", "#d9f2e4", "#dfe9ff", "#fff0b8"):
        assert farbe in css
    for baustein in (
        ".karte",
        ".knopf",
        ".knopf-zweit",
        ".siegel",
        ".farbpunkt",
        "--pfirsich",
        "--mint",
        "--himmel",
        "--vanille",
        ".suchfeld",
        ".schlagwort",
        ".hinweis",
        ".leer",
    ):
        assert baustein in css
    assert "14px" in css and "999px" in css


def test_nur_pausenhof_css_und_favicon_in_pausenfarbe():
    dateien = django_settings.BASIS / "dateien"
    assert "#ff8a5b" in (dateien / "favicon.svg").read_text()
    assert sorted(p.name for p in dateien.glob("*.css")) == ["pausenhof.css"]


# --- Zu große Dateien und Netzfehler (Abschlussprüfung) -----------------------


def _datei_eingaben(html: str) -> list[str]:
    return re.findall(r"<input[^>]*type=\"file\"[^>]*>", html)


def test_dateifelder_kennen_die_grenze(client_kollegin, kollegin, settings):
    from seiten.dienste import anlegen

    settings.ANHANG_MAX_BYTES = 3 * 1024 * 1024
    seite = anlegen(kollegin, "Ausflug", "<p>x</p>")
    for url in (
        reverse("seiten:neu") + "?vorlage=0",
        reverse("seiten:bearbeiten", args=[seite.pk]),
        reverse("seiten:ansehen", args=[seite.pk]),
    ):
        eingaben = _datei_eingaben(client_kollegin.get(url).content.decode())
        assert eingaben, url
        for e in eingaben:
            assert 'data-max-bytes="3145728"' in e, (url, e)


def test_logofeld_kennt_die_grenze(client_betreuung):
    from verwaltung.formulare import LOGO_MAX

    html = client_betreuung.get(reverse("verwaltung:schule")).content.decode()
    (eingabe,) = _datei_eingaben(html)
    assert f'data-max-bytes="{LOGO_MAX}"' in eingabe


def test_netzfehler_platz_auf_jeder_seite(client_kollegin, kollegin, settings):
    settings.ANHANG_MAX_BYTES = 25 * 1024 * 1024
    html = client_kollegin.get(reverse("kern:startseite")).content.decode()
    (platz,) = re.findall(r'<div[^>]*id="netzfehler"[^>]*>', html)
    assert 'role="alert"' in platz and "hidden" in platz
    assert 'data-max-mb="25"' in platz
    # Die Helfer laufen überall, wo HTMX laufen kann – genau einmal.
    assert html.count("oberflaeche.js") == 1
    neu = client_kollegin.get(reverse("seiten:neu") + "?vorlage=0").content.decode()
    assert neu.count("oberflaeche.js") == 1


def test_oberflaeche_js_faengt_fehler_ab():
    js = (django_settings.BASIS / "dateien" / "oberflaeche.js").read_text()
    for teil in (
        "htmx:responseError",
        "htmx:sendError",
        "data-max-bytes",
        "Das hat nicht geklappt. Bitte versuch es gleich noch einmal.",
        "Die Datei ist zu groß",
        "413",
        "403",
    ):
        assert teil in js, teil


def test_nginx_grenze_passt_zur_app():
    conf = (django_settings.BASIS / "deploy" / "nginx-schulwissen.conf").read_text()
    (grenze,) = re.findall(r"client_max_body_size (\d+)m;", conf)
    assert 25 < int(grenze) <= 35  # etwas über der Vorgabe von SW_ANHANG_MAX_MB (25)
    assert "SW_ANHANG_MAX_MB" in conf


def test_meldungen_in_du_form():
    """Keine unpersönlichen Infinitiv-Meldungen („Bitte … eintragen.“) im Code und in Vorlagen."""
    muster = re.compile(
        r"Bitte [^\"<“]*\b(eintragen|hochladen|wählen|verwenden|versuchen)\.|"
        r"[Ss]päter noch einmal versuchen|Bitte höchstens"
    )
    funde = []
    for ordner in (
        "kern", "seiten", "verwaltung", "nextcloud", "suche", "lehrplan", "arbeitsplan",
        "vorlagen",
    ):
        for datei in (django_settings.BASIS / ordner).rglob("*"):
            if datei.suffix in {".py", ".html"} and "migrations" not in datei.parts:
                for nr, zeile in enumerate(datei.read_text().splitlines(), 1):
                    if muster.search(zeile):
                        funde.append(f"{datei.relative_to(django_settings.BASIS)}:{nr}")
    assert funde == []


def test_auswahllisten_bleiben_im_formular():
    # Lange Seitentitel (etwa Unterrichtsvorhaben) im Feld „Protokoll“ dürfen das
    # Beschlussformular auf dem Handy nicht seitlich verbreitern.
    css = (django_settings.BASIS / "dateien" / "pausenhof.css").read_text()
    assert re.search(r"(^|[\s,}])select\s*\{[^}]*max-width:\s*100%", css)


@pytest.mark.parametrize("typ", ["number", "search", "url", "date"])
def test_eingabefelder_jeder_art_sind_gestaltet(typ):
    # Etwa „Zeitumfang (ca. Stunden)“ (Zahl) und die Kompetenzsuche im Vorhaben.
    css = (django_settings.BASIS / "dateien" / "pausenhof.css").read_text()
    regel = re.search(r"((?:\.feld [^{]+,\s*)*\.feld select)\s*\{", css)
    assert regel and f'.feld input[type="{typ}"]' in regel.group(1)


def test_basis_hat_vorschaudialog(client_kollegin):
    html = client_kollegin.get(reverse("kern:startseite")).content.decode()
    assert '<dialog id="vorschau" class="vorschau" aria-labelledby="vorschau-titel"' in html
    teil = html.split('<dialog id="vorschau"', 1)[1].split("</dialog>", 1)[0]
    assert 'data-vorschau-zu' in teil and "Schließen" in teil
    assert "data-vorschau-inhalt" in teil
