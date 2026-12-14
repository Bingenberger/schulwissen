"""Anmeldung mit Nextcloud (OIDC): keine stille Kontoübernahme, klare Meldungen."""

from __future__ import annotations

import re

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from kern import oidc
from kern.models import Einstellungen, Nutzer, OIDCIdentitaet
from tests.conftest import OIDC_ISSUER


def _meldungen(antwort) -> list[str]:
    return [str(m) for m in get_messages(antwort.wsgi_request)]


def _angemeldet(client) -> Nutzer | None:
    from django.contrib.auth import get_user

    nutzer = get_user(client)
    return nutzer if nutzer.is_authenticated else None


def _passwort_offen(client) -> bool:
    html = client.get(reverse("kern:anmelden")).content.decode()
    return bool(re.search(r"<details[^>]*\bopen\b", html))


# --- Adressen -----------------------------------------------------------------


def test_url_namen_und_redirect_uri(settings):
    assert reverse("kern:oidc_anmelden") == "/anmelden/nextcloud"
    assert reverse("kern:oidc_callback") == "/anmelden/nextcloud/callback"
    settings.OEFFENTLICHE_URL = "https://wiki.schule.example"
    assert oidc.redirect_uri() == "https://wiki.schule.example/anmelden/nextcloud/callback"


def test_anmeldeseite_verlinkt_nextcloud(client, oidc_zugang):
    html = client.get(reverse("kern:anmelden"), {"next": "/suche"}).content.decode()
    assert 'href="/anmelden/nextcloud?next=/suche"' in html or (
        'href="/anmelden/nextcloud?next=%2Fsuche"' in html
    )


def test_ohne_einrichtung_404(client, db, settings):
    for name in ("OIDC_ISSUER", "OIDC_CLIENT_ID", "OIDC_CLIENT_SECRET"):
        setattr(settings, name, "")
    assert client.get(reverse("kern:oidc_anmelden")).status_code == 404


# --- Erste Anmeldung ----------------------------------------------------------


def test_neue_person_wird_kollegium(client, db, oidc_fake):
    antwort = oidc_fake.durchlaufen(client)
    assert antwort.status_code == 302
    assert antwort.url == reverse("kern:startseite")

    nutzer = _angemeldet(client)
    assert nutzer is not None
    assert nutzer.email == "nina@example.org"
    assert nutzer.anzeigename == "Nina Neu"
    assert not nutzer.ist_betreuung
    assert not nutzer.is_staff and not nutzer.is_superuser
    assert not nutzer.has_usable_password()
    identitaet = OIDCIdentitaet.objects.get()
    assert (identitaet.nutzer, identitaet.issuer, identitaet.subject) == (
        nutzer, OIDC_ISSUER, "nc-nina"
    )
    # Ohne Gruppe nur die üblichen Scopes; Sicherheitsprüfungen wie bisher.
    start = oidc_fake.starts[0]
    assert start["redirect_uri"] == oidc.redirect_uri()
    assert start["state"] and start["nonce"]
    assert oidc_fake.token_optionen["claims_options"]["iss"] == {
        "essential": True, "value": OIDC_ISSUER
    }


def test_zweite_anmeldung_nutzt_dasselbe_konto(client, db, oidc_fake):
    oidc_fake.durchlaufen(client)
    client.logout()
    oidc_fake.claims["name"] = "Anders"
    oidc_fake.durchlaufen(client)
    assert Nutzer.objects.count() == 1
    assert _angemeldet(client).anzeigename == "Nina Neu"


def test_anzeigename_ersatzweise(client, db, oidc_fake):
    oidc_fake.claims = {"sub": "nc-x", "email": "x.y@example.org", "preferred_username": "xy"}
    oidc_fake.durchlaufen(client)
    assert _angemeldet(client).anzeigename == "xy"


def test_anzeigename_aus_email(client, db, oidc_fake):
    oidc_fake.claims = {"sub": "nc-x", "email": "x.y@example.org"}
    oidc_fake.durchlaufen(client)
    assert _angemeldet(client).anzeigename == "x.y"


def test_ohne_email_kein_konto(client, db, oidc_fake):
    oidc_fake.claims = {"sub": "nc-x", "name": "Ohne Mail"}
    antwort = oidc_fake.durchlaufen(client)
    assert antwort.url == reverse("kern:anmelden")
    assert any("keine E-Mail-Adresse" in m for m in _meldungen(antwort))
    assert _angemeldet(client) is None
    assert not Nutzer.objects.exists()


def test_userinfo_ergaenzt_claims(client, db, oidc_fake):
    oidc_fake.claims = {"sub": "nc-x"}
    oidc_fake.userinfo_claims = {"email": "aus.userinfo@example.org", "name": "Uwe Info"}
    oidc_fake.durchlaufen(client)
    assert _angemeldet(client).email == "aus.userinfo@example.org"


def test_gleiche_email_wird_nicht_uebernommen(client, kollegin, oidc_fake):
    oidc_fake.claims = {"sub": "nc-anna", "email": "ANNA@example.org", "name": "Anna K."}
    antwort = oidc_fake.durchlaufen(client)
    assert antwort.url == reverse("kern:anmelden")
    assert _meldungen(antwort) == [
        "Zu dieser E-Mail-Adresse gibt es schon ein Konto. Melde dich einmal mit Passwort "
        "an und verbinde es unter ‚Mein Konto‘ mit der Nextcloud."
    ]
    assert _angemeldet(client) is None
    assert not OIDCIdentitaet.objects.exists()
    assert Nutzer.objects.count() == 1
    assert _passwort_offen(client)


# --- Weiterleitung ------------------------------------------------------------


def test_next_wird_nach_anmeldung_genutzt(client, db, oidc_fake):
    antwort = oidc_fake.durchlaufen(client, next="/suche?q=ferien")
    assert antwort.url == "/suche?q=ferien"


def test_fremdes_next_fuehrt_zur_startseite(client, db, oidc_fake):
    antwort = oidc_fake.durchlaufen(client, next="https://evil.example")
    assert antwort.url == "/"
    assert _angemeldet(client) is not None


# --- Verbinden ----------------------------------------------------------------


def test_konto_zeigt_verbinden_knopf(client_kollegin, oidc_zugang):
    html = client_kollegin.get(reverse("kern:konto")).content.decode()
    assert "Mit Nextcloud verbinden" in html
    assert f'action="{reverse("kern:oidc_verbinden")}"' in html


def test_konto_ohne_einrichtung_kein_knopf(client_kollegin, settings):
    for name in ("OIDC_ISSUER", "OIDC_CLIENT_ID", "OIDC_CLIENT_SECRET"):
        setattr(settings, name, "")
    html = client_kollegin.get(reverse("kern:konto")).content.decode()
    assert "Mit Nextcloud verbinden" not in html


def test_verbinden_nur_per_post_und_angemeldet(client, client_kollegin, oidc_zugang):
    assert client_kollegin.get(reverse("kern:oidc_verbinden")).status_code == 405
    antwort = client.post(reverse("kern:oidc_verbinden"))
    assert antwort.url.startswith(reverse("kern:anmelden"))


def test_verbinden_verknuepft_eigenes_konto(client_betreuung, betreuung, oidc_fake):
    oidc_fake.claims = {"sub": "nc-bernd", "email": "anders@example.org", "groups": ["Kollegium"]}
    antwort = oidc_fake.durchlaufen(
        client_betreuung, start=reverse("kern:oidc_verbinden"), methode="post"
    )
    assert antwort.url == reverse("kern:konto")
    assert "Dein Konto ist jetzt mit der Nextcloud verbunden." in _meldungen(antwort)
    assert oidc_fake.starts[0].get("prompt") == "login"

    identitaet = OIDCIdentitaet.objects.get()
    assert identitaet.nutzer == betreuung
    assert identitaet.subject == "nc-bernd"
    assert Nutzer.objects.count() == 1
    betreuung.refresh_from_db()
    assert betreuung.email == "bernd@example.org"

    e = Einstellungen.laden()
    assert e.oidc_geprueft_am is not None
    assert e.oidc_gruppen_verfuegbar is True

    html = client_betreuung.get(reverse("kern:konto")).content.decode()
    assert "Mit Nextcloud verbinden" not in html
    assert "<dd>verbunden</dd>" in html

    # Später: Anmeldung über die Nextcloud landet im verbundenen Konto.
    client_betreuung.logout()
    oidc_fake.durchlaufen(client_betreuung)
    assert _angemeldet(client_betreuung) == betreuung


def test_verbinden_betreuung_ohne_gruppen_claim(client_betreuung, oidc_fake):
    oidc_fake.claims = {"sub": "nc-bernd"}
    oidc_fake.durchlaufen(client_betreuung, start=reverse("kern:oidc_verbinden"), methode="post")
    e = Einstellungen.laden()
    assert e.oidc_geprueft_am is not None
    assert e.oidc_gruppen_verfuegbar is False


def test_verbinden_kollegium_aendert_pruefung_nicht(client_kollegin, oidc_fake):
    oidc_fake.claims = {"sub": "nc-anna"}
    oidc_fake.durchlaufen(client_kollegin, start=reverse("kern:oidc_verbinden"), methode="post")
    assert OIDCIdentitaet.objects.get().subject == "nc-anna"
    assert Einstellungen.laden().oidc_geprueft_am is None


def test_verbinden_fremde_identitaet_abgewiesen(client_kollegin, betreuung, oidc_fake):
    OIDCIdentitaet.objects.create(nutzer=betreuung, issuer=OIDC_ISSUER, subject="nc-x")
    oidc_fake.claims = {"sub": "nc-x"}
    antwort = oidc_fake.durchlaufen(
        client_kollegin, start=reverse("kern:oidc_verbinden"), methode="post"
    )
    assert antwort.url == reverse("kern:konto")
    assert any("schon mit einem anderen Konto" in m for m in _meldungen(antwort))
    assert OIDCIdentitaet.objects.get().nutzer == betreuung


# --- Gruppe -------------------------------------------------------------------


@pytest.fixture
def mit_gruppe(oidc_zugang):
    e = Einstellungen.laden()
    e.oidc_gruppe = "Kollegium"
    e.save()


def test_gruppe_erforderlich(client, db, oidc_fake, mit_gruppe):
    oidc_fake.claims["groups"] = ["Eltern"]
    antwort = oidc_fake.durchlaufen(client)
    assert antwort.url == reverse("kern:anmelden")
    assert _meldungen(antwort) == [
        "Dein Nextcloud-Konto gehört nicht zur Gruppe ‚Kollegium‘. Wende dich an die Betreuung."
    ]
    assert _angemeldet(client) is None
    assert not Nutzer.objects.exists()
    assert "groups" in oidc_fake.starts[0]["scope"].split()
    assert _passwort_offen(client)

    oidc_fake.claims["groups"] = ["Eltern", "Kollegium"]
    oidc_fake.durchlaufen(client)
    assert _angemeldet(client) is not None


def test_ohne_gruppe_kein_groups_scope(client, db, oidc_fake):
    oidc_fake.durchlaufen(client)
    assert oidc_fake.starts[0]["scope"] == "openid email profile"


def test_fehlender_gruppenclaim_klare_meldung(client, db, oidc_fake, mit_gruppe):
    antwort = oidc_fake.durchlaufen(client)
    assert antwort.url == reverse("kern:anmelden")
    assert _meldungen(antwort) == [
        "Die Nextcloud meldet keine Gruppen. Die Betreuung muss die Gruppenbeschränkung prüfen."
    ]
    assert _angemeldet(client) is None


# --- Fehlerfälle --------------------------------------------------------------


def test_nextcloud_down_fuehrt_zur_passwortanmeldung(client, db, monkeypatch, oidc_zugang):
    import requests

    def abgelehnt(*args, **kwargs):
        raise requests.ConnectionError("Verbindung abgelehnt")

    # Der echte authlib-Client, nur das Netz fehlt.
    monkeypatch.setattr(requests.Session, "request", abgelehnt)
    antwort = client.get(reverse("kern:oidc_anmelden"))
    assert antwort.status_code == 302
    assert antwort.url == reverse("kern:anmelden")
    assert any("nicht erreichbar" in m for m in _meldungen(antwort))
    html = client.get(antwort.url).content.decode()
    assert re.search(r"<details[^>]*\bopen\b", html)
    assert 'name="username"' in html


def test_nextcloud_down_im_callback(client, db, oidc_fake):
    antwort = client.get(reverse("kern:oidc_anmelden"))
    state = oidc_fake.starts[0]["state"]
    oidc_fake.erreichbar = False
    antwort = client.get(reverse("kern:oidc_callback"), {"state": state, "code": "abc"})
    assert antwort.url == reverse("kern:anmelden")
    assert any("nicht erreichbar" in m for m in _meldungen(antwort))
    assert _angemeldet(client) is None


def test_ungueltiger_state(client, db, oidc_fake):
    client.get(reverse("kern:oidc_anmelden"))
    antwort = client.get(reverse("kern:oidc_callback"), {"state": "falsch", "code": "abc"})
    assert antwort.url == reverse("kern:anmelden")
    assert any("abgelaufen" in m for m in _meldungen(antwort))
    assert _angemeldet(client) is None
    assert _passwort_offen(client)


def test_abgelaufener_vorgang(client, db, oidc_fake):
    client.get(reverse("kern:oidc_anmelden"))
    state = oidc_fake.starts[0]["state"]
    sitzung = client.session
    sitzung["oidc_vorgang"]["zeit"] -= 601
    sitzung.save()
    antwort = client.get(reverse("kern:oidc_callback"), {"state": state, "code": "abc"})
    assert any("abgelaufen" in m for m in _meldungen(antwort))
    assert _angemeldet(client) is None


def test_falsche_nonce_abgewiesen(client, db, oidc_fake):
    oidc_fake.claims["nonce"] = "fremd"
    antwort = oidc_fake.durchlaufen(client)
    assert antwort.url == reverse("kern:anmelden")
    assert _angemeldet(client) is None
    assert not Nutzer.objects.exists()


def test_falscher_issuer_abgewiesen(client, db, oidc_fake):
    oidc_fake.claims["iss"] = "https://boese.example"
    oidc_fake.durchlaufen(client)
    assert _angemeldet(client) is None


def test_discovery_mit_fremdem_issuer(client, db, oidc_fake):
    oidc_fake.issuer = "https://boese.example"
    antwort = client.get(reverse("kern:oidc_anmelden"))
    assert antwort.url == reverse("kern:anmelden")
    assert oidc_fake.starts == []


def test_deaktiviertes_konto_abgewiesen(client, kollegin, oidc_fake):
    OIDCIdentitaet.objects.create(nutzer=kollegin, issuer=OIDC_ISSUER, subject="nc-anna")
    kollegin.is_active = False
    kollegin.save()
    oidc_fake.claims = {"sub": "nc-anna", "email": "anna@example.org"}
    antwort = oidc_fake.durchlaufen(client)
    assert antwort.url == reverse("kern:anmelden")
    assert _meldungen(antwort) == [
        "Dieses Konto ist ausgeschaltet. Wende dich bitte an die Betreuung."
    ]
    assert _angemeldet(client) is None
    assert _passwort_offen(client)
