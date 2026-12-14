import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection

from kern import rechte
from kern.models import Nutzer


def test_live_ohne_datenbank(client):
    assert client.get("/health/live").status_code == 200


def test_ready_mit_datenbank(client, db):
    assert client.get("/health/ready").status_code == 200


def test_admin_anlegen_gibt_startpasswort_aus(db, capsys):
    call_command("admin_anlegen", "leitung@example.org", "--name", "Florian Beispiel")
    out = capsys.readouterr().out
    assert "Startpasswort:" in out
    n = Nutzer.objects.get(email="leitung@example.org")
    assert n.ist_betreuung and n.is_superuser and n.vorname == "Florian"


def test_admin_anlegen_vorhandenes_konto_wird_betreuung(db, kollegin, capsys):
    assert not kollegin.ist_betreuung
    call_command("admin_anlegen", kollegin.email)
    kollegin.refresh_from_db()
    assert kollegin.ist_betreuung
    assert "war vorhanden" in capsys.readouterr().out


def test_admin_anlegen_vorhandenes_konto_passwort_und_aktiv(db, kollegin, capsys):
    kollegin.is_active = False
    kollegin.save()
    call_command("admin_anlegen", kollegin.email, "--passwort", "neues-passwort-123")
    kollegin.refresh_from_db()
    assert kollegin.is_active and kollegin.ist_betreuung and kollegin.is_superuser
    assert kollegin.check_password("neues-passwort-123")
    out = capsys.readouterr().out
    assert "Passwort neu gesetzt." in out and "wieder aktiviert." in out
    assert "neues-passwort-123" not in out


def test_admin_anlegen_vorhandenes_konto_behaelt_passwort(db, kollegin, capsys):
    call_command("admin_anlegen", kollegin.email)
    kollegin.refresh_from_db()
    assert kollegin.check_password("pw-1234567890")
    out = capsys.readouterr().out
    assert "Passwort bleibt unverändert" in out and "wieder aktiviert" not in out


def test_platform_migrate_bricht_bei_altem_schema_ab(db):
    with connection.cursor() as c:
        c.execute("CREATE TABLE kern_dokument (id int)")
    with pytest.raises(CommandError, match="alten Schulwissen-Version"):
        call_command("platform_migrate")


def test_neues_konto_ist_kollegium(db):
    assert not Nutzer.objects.create_user("x@example.org", "pw-1234567890").ist_betreuung


def test_startseite_verlangt_anmeldung(client, db):
    assert client.get("/").status_code == 302


def test_rechte_ist_betreuung(kollegin, betreuung):
    assert not rechte.ist_betreuung(kollegin)
    assert rechte.ist_betreuung(betreuung)
