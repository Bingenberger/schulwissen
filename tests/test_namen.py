"""Namen ändern: „Mein Konto“, Verwaltung → Personen und Namen aus der Nextcloud."""

from __future__ import annotations

import pytest
from django.urls import reverse

from kern.models import Nutzer


def _meldungen(antwort) -> list[str]:
    return [str(m) for m in antwort.context["messages"]]


def _angemeldet(client) -> Nutzer | None:
    pk = client.session.get("_auth_user_id")
    return Nutzer.objects.filter(pk=pk).first() if pk else None


# --- Mein Konto --------------------------------------------------------------


def test_konto_name_aendern(client_kollegin, kollegin):
    antwort = client_kollegin.post(reverse("kern:konto"), {"anzeigename": "  Neue Namensgeberin "})
    assert antwort.status_code == 302
    assert antwort.url == reverse("kern:konto")
    kollegin.refresh_from_db()
    assert kollegin.anzeigename == "Neue Namensgeberin"
    seite = client_kollegin.get(antwort.url)
    assert "Dein Name ist gespeichert." in _meldungen(seite)
    assert "Hallo Neue!" in client_kollegin.get(reverse("kern:startseite")).content.decode()


def test_konto_zeigt_feld_und_knopf(client_kollegin):
    html = client_kollegin.get(reverse("kern:konto")).content.decode()
    assert 'name="anzeigename"' in html
    assert 'value="Anna Kaiser"' in html
    assert "Speichern" in html


def test_konto_name_leer_abgelehnt(client_kollegin, kollegin):
    antwort = client_kollegin.post(reverse("kern:konto"), {"anzeigename": "   "})
    assert antwort.status_code == 200
    assert "Trag bitte einen Namen ein." in antwort.content.decode()
    kollegin.refresh_from_db()
    assert kollegin.anzeigename == "Anna Kaiser"


def test_konto_name_zu_lang(client_kollegin, kollegin):
    antwort = client_kollegin.post(reverse("kern:konto"), {"anzeigename": "x" * 121})
    assert antwort.status_code == 200
    assert "höchstens 120 Zeichen" in antwort.content.decode()
    kollegin.refresh_from_db()
    assert kollegin.anzeigename == "Anna Kaiser"
    client_kollegin.post(reverse("kern:konto"), {"anzeigename": "x" * 120})
    kollegin.refresh_from_db()
    assert kollegin.anzeigename == "x" * 120


def test_konto_aendert_nur_eigenen_namen(client_kollegin, kollegin, betreuung):
    client_kollegin.post(
        reverse("kern:konto"),
        {"anzeigename": "Nur Ich", "pk": betreuung.pk, "email": "boese@example.org",
         "ist_betreuung": "on"},
    )
    kollegin.refresh_from_db()
    betreuung.refresh_from_db()
    assert kollegin.anzeigename == "Nur Ich"
    assert kollegin.email == "anna@example.org"
    assert not kollegin.ist_betreuung
    assert betreuung.anzeigename == "Bernd Betreuer"


def test_konto_braucht_anmeldung(client, db):
    antwort = client.post(reverse("kern:konto"), {"anzeigename": "X"})
    assert antwort.status_code == 302
    assert reverse("kern:anmelden") in antwort.url


# --- Verwaltung --------------------------------------------------------------


def test_betreuung_aendert_namen(client_betreuung, kollegin):
    url = reverse("verwaltung:person_name", args=[kollegin.pk])
    seite = client_betreuung.get(url)
    assert seite.status_code == 200
    assert 'value="Anna Kaiser"' in seite.content.decode()
    antwort = client_betreuung.post(url, {"anzeigename": "Anna Kaiser-Meier"})
    assert antwort.status_code == 302
    assert antwort.url == reverse("verwaltung:personen")
    kollegin.refresh_from_db()
    assert kollegin.anzeigename == "Anna Kaiser-Meier"
    liste = client_betreuung.get(antwort.url)
    assert any("Anna Kaiser-Meier" in m for m in _meldungen(liste))


def test_betreuung_name_leer_abgelehnt(client_betreuung, kollegin):
    url = reverse("verwaltung:person_name", args=[kollegin.pk])
    antwort = client_betreuung.post(url, {"anzeigename": " "})
    assert antwort.status_code == 200
    kollegin.refresh_from_db()
    assert kollegin.anzeigename == "Anna Kaiser"


def test_betreuung_name_unbekannte_person(client_betreuung):
    assert client_betreuung.get(reverse("verwaltung:person_name", args=[99999])).status_code == 404


def test_kollegium_darf_fremde_namen_nicht_aendern(client_kollegin, betreuung):
    url = reverse("verwaltung:person_name", args=[betreuung.pk])
    assert client_kollegin.get(url).status_code == 403
    assert client_kollegin.post(url, {"anzeigename": "Gehackt"}).status_code == 403
    betreuung.refresh_from_db()
    assert betreuung.anzeigename == "Bernd Betreuer"


def test_personenliste_hat_link_name_aendern(client_betreuung, kollegin):
    html = client_betreuung.get(reverse("verwaltung:personen")).content.decode()
    assert reverse("verwaltung:person_name", args=[kollegin.pk]) in html
    assert "Name ändern" in html


def test_navigation_markiert_personen_bei_name_aendern(client_betreuung, kollegin):
    html = client_betreuung.get(
        reverse("verwaltung:person_name", args=[kollegin.pk])
    ).content.decode()
    assert f'<a href="{reverse("verwaltung:personen")}" aria-current="page">Personen</a>' in html


# --- Nextcloud ---------------------------------------------------------------


def _anmelden(client, oidc_fake, claims) -> Nutzer:
    oidc_fake.claims = claims
    oidc_fake.durchlaufen(client)
    return _angemeldet(client)


def test_oidc_name_aus_vor_und_nachname(client, db, oidc_fake):
    nutzer = _anmelden(
        client, oidc_fake,
        {"sub": "nc-x", "email": "ak@example.org", "preferred_username": "anna.kaiser",
         "given_name": "Anna", "family_name": "Kaiser"},
    )
    assert nutzer.anzeigename == "Anna Kaiser"


def test_oidc_name_hat_vorrang(client, db, oidc_fake):
    nutzer = _anmelden(
        client, oidc_fake,
        {"sub": "nc-x", "email": "ak@example.org", "name": "Dr. Anna K.",
         "given_name": "Anna", "family_name": "Kaiser"},
    )
    assert nutzer.anzeigename == "Dr. Anna K."


@pytest.mark.parametrize(
    ("claims", "erwartet"),
    [
        ({"given_name": "Anna"}, "Anna"),
        ({"family_name": "Kaiser"}, "Kaiser"),
        ({"given_name": " ", "family_name": "Kaiser"}, "Kaiser"),
        ({"given_name": 5, "family_name": ["x"], "preferred_username": "ee"}, "ee"),
    ],
)
def test_oidc_nur_vorname(client, db, oidc_fake, claims, erwartet):
    nutzer = _anmelden(client, oidc_fake, {"sub": "nc-x", "email": "ak@example.org", **claims})
    assert nutzer.anzeigename == erwartet


def test_oidc_fallback_preferred_username(client, db, oidc_fake):
    nutzer = _anmelden(
        client, oidc_fake,
        {"sub": "nc-x", "email": "ak@example.org", "preferred_username": "anna.kaiser"},
    )
    assert nutzer.anzeigename == "anna.kaiser"


def test_oidc_name_hoechstens_120_zeichen(client, db, oidc_fake):
    nutzer = _anmelden(
        client, oidc_fake,
        {"sub": "nc-x", "email": "ak@example.org", "given_name": "v" * 100,
         "family_name": "n" * 100},
    )
    assert len(nutzer.anzeigename) == 120


def test_oidc_anmeldung_ueberschreibt_namen_nicht(client, db, oidc_fake):
    nutzer = _anmelden(client, oidc_fake, dict(oidc_fake.claims))
    nutzer.anzeigename = "Selbst gewählt"
    nutzer.save()
    client.logout()
    oidc_fake.claims = {**oidc_fake.claims, "name": "Anders", "given_name": "A", "family_name": "B"}
    oidc_fake.durchlaufen(client)
    assert Nutzer.objects.count() == 1
    assert _angemeldet(client).anzeigename == "Selbst gewählt"


def test_oidc_name_ohne_leerzeichen_am_ende(client, db, oidc_fake):
    nutzer = _anmelden(
        client, oidc_fake,
        {"sub": "nc-x", "email": "ak@example.org", "given_name": "v" * 119,
         "family_name": "Kaiser"},
    )
    assert nutzer.anzeigename == "v" * 119
