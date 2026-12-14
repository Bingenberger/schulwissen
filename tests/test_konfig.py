"""Einstellungen, verschlüsselte Geheimnisse und wirksame Konfiguration."""

from __future__ import annotations

import pytest

from kern import konfig
from kern.geheim import entschluesseln, verschluesseln
from kern.models import Einstellungen


@pytest.fixture(autouse=True)
def umgebung_leer(settings):
    for name in (
        "NEXTCLOUD_URL", "NEXTCLOUD_NUTZER", "NEXTCLOUD_PASSWORT",
        "OIDC_ISSUER", "OIDC_DISCOVERY_URL", "OIDC_CLIENT_ID", "OIDC_CLIENT_SECRET",
    ):
        setattr(settings, name, "")


def test_geheimnis_rundreise(settings):
    assert entschluesseln(verschluesseln("abc")) == "abc"


def test_geheimnis_nach_schluesselwechsel(settings):
    t = verschluesseln("abc")
    settings.SECRET_KEY = "anders"
    assert entschluesseln(t) is None


def test_leeres_oder_ungueltiges_token():
    assert entschluesseln("") is None
    assert entschluesseln("kein-token") is None


def test_laden_legt_singleton_an(db):
    e = Einstellungen.laden()
    assert e.pk == 1
    assert Einstellungen.laden().pk == 1
    assert Einstellungen.objects.count() == 1
    assert e.zusatzfunktionen == [] and e.uebersprungen == []


def test_nextcloud_aus_verwaltung(db):
    e = Einstellungen.laden()
    e.nextcloud_url = "https://cloud.schule"
    e.nextcloud_nutzer = "wiki"
    e.nextcloud_passwort_geheim = verschluesseln("geheim")
    e.save()
    z = konfig.nextcloud()
    assert (z.url, z.nutzer, z.passwort) == ("https://cloud.schule", "wiki", "geheim")
    assert konfig.von_plattform() == set()


def test_umgebung_hat_vorrang_und_sperrt(db, settings):
    e = Einstellungen.laden()
    e.nextcloud_url = "https://cloud.db"
    e.nextcloud_nutzer = "wiki"
    e.nextcloud_passwort_geheim = verschluesseln("geheim")
    e.save()
    settings.NEXTCLOUD_URL = "https://cloud.plattform"
    assert konfig.nextcloud().url == "https://cloud.plattform"
    assert konfig.nextcloud().nutzer == "wiki"  # feldweise
    assert "nextcloud_url" in konfig.von_plattform()
    assert "nextcloud_nutzer" not in konfig.von_plattform()


def test_passwort_aus_umgebung(db, settings):
    settings.NEXTCLOUD_URL = "https://c"
    settings.NEXTCLOUD_NUTZER = "n"
    settings.NEXTCLOUD_PASSWORT = "p"
    assert konfig.nextcloud().passwort == "p"
    erwartet = {"nextcloud_url", "nextcloud_nutzer", "nextcloud_passwort_geheim"}
    assert erwartet <= konfig.von_plattform()


def test_unvollstaendig_ist_none(db):
    assert konfig.oidc() is None
    assert konfig.nextcloud() is None


def test_oidc_discovery_standard(db):
    e = Einstellungen.laden()
    e.oidc_issuer = "https://cloud.schule/index.php/apps/oidc"
    e.oidc_client_id = "id"
    e.oidc_client_secret_geheim = verschluesseln("s")
    e.oidc_gruppe = "kollegium"
    e.save()
    z = konfig.oidc()
    assert z.discovery_url == "https://cloud.schule/index.php/apps/oidc/.well-known/openid-configuration"
    assert (z.client_id, z.client_secret, z.gruppe) == ("id", "s", "kollegium")


def test_oidc_plattform_discovery(db, settings):
    settings.OIDC_ISSUER = "https://idp"
    settings.OIDC_DISCOVERY_URL = "https://idp/.well-known/openid-configuration"
    settings.OIDC_CLIENT_ID = "id"
    settings.OIDC_CLIENT_SECRET = "s"
    z = konfig.oidc()
    assert z.discovery_url == "https://idp/.well-known/openid-configuration"
    erwartet = {"oidc_issuer", "oidc_discovery_url", "oidc_client_id", "oidc_client_secret_geheim"}
    assert erwartet <= konfig.von_plattform()


def test_oidc_discovery_nicht_von_plattform_wenn_issuer_aus_db(db, settings):
    settings.OIDC_CLIENT_ID = "id"
    settings.OIDC_CLIENT_SECRET = "s"
    e = Einstellungen.laden()
    e.oidc_issuer = "https://db-idp/"
    e.save()
    assert "oidc_discovery_url" not in konfig.von_plattform()
    assert konfig.oidc().discovery_url == "https://db-idp/.well-known/openid-configuration"


def test_kaputtes_geheimnis_meldet_sich(db, settings):
    e = Einstellungen.laden()
    e.nextcloud_url = "https://cloud.schule"
    e.nextcloud_nutzer = "wiki"
    e.nextcloud_passwort_geheim = verschluesseln("geheim")
    e.oidc_client_secret_geheim = verschluesseln("s")
    e.save()
    assert konfig.nextcloud() is not None
    assert konfig.geheimnis_fehlt() == set()
    settings.SECRET_KEY = "anders"
    assert konfig.nextcloud() is None
    assert konfig.geheimnis_fehlt() == {"nextcloud_passwort_geheim", "oidc_client_secret_geheim"}


def test_geheimnis_aus_umgebung_ersetzt_kaputtes(db, settings):
    e = Einstellungen.laden()
    e.nextcloud_passwort_geheim = verschluesseln("alt")
    e.save()
    settings.SECRET_KEY = "anders"
    settings.NEXTCLOUD_PASSWORT = "neu"
    assert "nextcloud_passwort_geheim" not in konfig.geheimnis_fehlt()


def test_plattform_issuer_ignoriert_alte_discovery_aus_db(db, settings):
    e = Einstellungen.laden()
    e.oidc_discovery_url = "https://alt.example/.well-known/openid-configuration"
    e.save()
    settings.OIDC_ISSUER = "https://idp"
    settings.OIDC_CLIENT_ID = "id"
    settings.OIDC_CLIENT_SECRET = "s"
    assert konfig.oidc().discovery_url == "https://idp/.well-known/openid-configuration"


def test_leere_oder_leerzeichen_setting_gilt_als_ungesetzt(db, settings):
    e = Einstellungen.laden()
    e.nextcloud_url = "https://cloud.db"
    e.nextcloud_nutzer = "wiki"
    e.nextcloud_passwort_geheim = verschluesseln("geheim")
    e.save()
    settings.NEXTCLOUD_URL = "   "
    settings.NEXTCLOUD_NUTZER = ""
    assert konfig.nextcloud().url == "https://cloud.db"
    assert konfig.von_plattform() == set()


# --- Secretdateien (Abschlussprüfung) -----------------------------------------


def test_leere_secretdatei_gilt_als_nicht_gesetzt(monkeypatch, tmp_path):
    from schulwissen import umgebung

    leer = tmp_path / "leer"
    leer.write_text("  \n")
    voll = tmp_path / "voll"
    voll.write_text("geheim\n")
    monkeypatch.delenv("SW_PROBE", raising=False)
    monkeypatch.setenv("SW_PROBE_FILE", str(leer))
    # Mit Vorgabe: die Vorgabe gilt, oder eine gesetzte Variable.
    assert umgebung.text("SW_PROBE", "vorgabe") == "vorgabe"
    monkeypatch.setenv("SW_PROBE", "aus-variable")
    assert umgebung.text("SW_PROBE", "vorgabe") == "aus-variable"
    # Pflichtwert ohne Ersatz: klarer Fehler, der die leere Datei nennt.
    monkeypatch.delenv("SW_PROBE")
    with pytest.raises(umgebung.EinstellungFehlt, match="SW_PROBE.*leer"):
        umgebung.text("SW_PROBE")
    # Eine gefüllte Datei hat Vorrang.
    monkeypatch.setenv("SW_PROBE_FILE", str(voll))
    monkeypatch.setenv("SW_PROBE", "aus-variable")
    assert umgebung.text("SW_PROBE", "vorgabe") == "geheim"
