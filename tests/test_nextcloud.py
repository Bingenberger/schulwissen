"""Nextcloud: Zugriff, Suchordner, Indexierung und Hintergrundlauf."""

from __future__ import annotations

import importlib.util
from datetime import timedelta
from io import StringIO
from pathlib import Path

import httpx
import psycopg
import pytest
from django.core.management import call_command
from django.db import connection
from django.utils import timezone

from nextcloud import client, indexierung
from nextcloud.indexierung import lauf
from nextcloud.models import NextcloudDatei, Suchordner
from seiten import extraktion


def _kollegium(dav) -> None:
    dav.datei("Kollegium/Konzept.txt", "Unser Hausaufgabenkonzept für alle Klassen", "e1")
    dav.datei("Kollegium/Protokolle/Konferenz.md", "Beschluss zur Lesezeit", "e2")
    dav.datei("Kollegium/Logo.png", b"\x89PNG", "e3")
    dav.datei("Verwaltung/Geheim.txt", "Gehaltsliste", "e4")


def _faellig(ordner: Suchordner) -> None:
    Suchordner.objects.filter(pk=ordner.pk).update(sofort=True)


# --- Zugriff ---------------------------------------------------------------


def test_verbindung_pruefen_falsches_passwort(db, nc_zugang, monkeypatch):
    monkeypatch.setattr(client, "_transport", httpx.MockTransport(lambda r: httpx.Response(401)))
    meldung = client.verbindung_pruefen()
    assert meldung == "Benutzername oder App-Passwort stimmen nicht."


def test_verbindung_nicht_erreichbar(db, nc_zugang, monkeypatch):
    def weg(request):
        raise httpx.ConnectError("Verbindung abgelehnt", request=request)

    monkeypatch.setattr(client, "_transport", httpx.MockTransport(weg))
    meldung = client.verbindung_pruefen()
    assert meldung == "Die Nextcloud ist gerade nicht erreichbar. Versuch es später noch einmal."


def test_verbindung_in_ordnung(db, nc_zugang, fake_dav):
    _kollegium(fake_dav)
    assert client.verbindung_pruefen() is None


def test_verbindung_ohne_zugang(db):
    assert "noch nicht eingerichtet" in client.verbindung_pruefen()


def test_fehler_in_worten():
    assert client.fehler_in_worten(client.NextcloudFehler("x", 404)) == (
        "Diesen Ordner gibt es in der Nextcloud nicht (mehr)."
    )
    assert client.fehler_in_worten(client.NextcloudFehler("x", 401)) == (
        "Benutzername oder App-Passwort stimmen nicht."
    )


def test_auflisten_und_weblink(db, nc_zugang, fake_dav):
    _kollegium(fake_dav)
    eintraege = client.auflisten("Kollegium")
    assert [(e.name, e.ist_ordner) for e in eintraege] == [
        ("Protokolle", True), ("Konzept.txt", False), ("Logo.png", False),
    ]
    assert eintraege[1].pfad == "Kollegium/Konzept.txt"
    assert eintraege[1].etag == "e1"
    assert eintraege[1].geaendert.year == 2026
    assert client.weblink("Kollegium/Konzept.txt") == (
        "https://cloud.example.org/apps/files/?dir=/Kollegium&scrollto=Konzept.txt"
    )


# --- Indexierung -----------------------------------------------------------


def test_lauf_inventur_und_text(db, nc_zugang, fake_dav, suchordner):
    _kollegium(fake_dav)
    bericht = lauf()
    assert (bericht.ordner, bericht.dateien, bericht.fehler) == (1, 3, 0)

    pfade = set(NextcloudDatei.objects.values_list("pfad", flat=True))
    assert pfade == {"Kollegium/Konzept.txt", "Kollegium/Protokolle/Konferenz.md",
                     "Kollegium/Logo.png"}
    konzept = NextcloudDatei.objects.get(pfad="Kollegium/Konzept.txt")
    assert "Hausaufgabenkonzept" in konzept.suchtext
    assert konzept.etag == "e1" and konzept.geprueft_am is not None and konzept.fehler == ""
    assert NextcloudDatei.objects.filter(suchvektor="Hausaufgabenkonzepte").exists()
    logo = NextcloudDatei.objects.get(pfad="Kollegium/Logo.png")
    assert logo.suchtext == "" and "Dateinamen" in logo.fehler
    assert "Kollegium/Logo.png" not in fake_dav.abrufe  # nicht lesbar: kein Download

    suchordner.refresh_from_db()
    assert suchordner.dateizahl == 3
    assert suchordner.zuletzt_geprueft is not None and suchordner.fehler == ""


def test_lauf_ohne_unterordner(db, nc_zugang, fake_dav):
    _kollegium(fake_dav)
    Suchordner.objects.create(name="Kollegium", pfad="Kollegium", unterordner=False)
    lauf()
    assert not NextcloudDatei.objects.filter(pfad__contains="Protokolle").exists()
    assert NextcloudDatei.objects.count() == 2


def test_lauf_ueberspringt_unveraenderte_per_etag(db, nc_zugang, fake_dav, suchordner):
    _kollegium(fake_dav)
    lauf()
    fake_dav.abrufe.clear()

    _faellig(suchordner)
    bericht = lauf()
    assert bericht.ordner == 1 and bericht.dateien == 0
    assert fake_dav.abrufe == []

    fake_dav.datei("Kollegium/Konzept.txt", "Neues Leseförderkonzept", "e1b")
    _faellig(suchordner)
    lauf()
    assert fake_dav.abrufe == ["Kollegium/Konzept.txt"]
    konzept = NextcloudDatei.objects.get(pfad="Kollegium/Konzept.txt")
    assert "Leseförderkonzept" in konzept.suchtext and konzept.etag == "e1b"


def test_erzwingen_liest_alles_neu(db, nc_zugang, fake_dav, suchordner):
    _kollegium(fake_dav)
    lauf()
    fake_dav.abrufe.clear()
    lauf(erzwingen=True)
    assert sorted(fake_dav.abrufe) == ["Kollegium/Konzept.txt", "Kollegium/Protokolle/Konferenz.md"]


def test_ordner_nur_alle_15_minuten(db, nc_zugang, fake_dav, suchordner):
    _kollegium(fake_dav)
    lauf()
    assert lauf().ordner == 0
    Suchordner.objects.update(zuletzt_geprueft=timezone.now() - timedelta(minutes=16))
    assert lauf().ordner == 1


def test_geloeschte_datei_verschwindet_aus_suche(db, nc_zugang, fake_dav, suchordner):
    _kollegium(fake_dav)
    lauf()
    # In der Nextcloud gelöscht: fehlt in der Inventur
    del fake_dav.dateien["Kollegium/Konzept.txt"]
    _faellig(suchordner)
    lauf()
    assert not NextcloudDatei.objects.filter(pfad="Kollegium/Konzept.txt").exists()
    assert not NextcloudDatei.objects.filter(suchvektor="Hausaufgabenkonzept").exists()

    # Zwischen Inventur und Download gelöscht: 404 beim Abruf
    fake_dav.datei("Kollegium/Protokolle/Konferenz.md", "geändert", "e2b")
    fake_dav.status_get["Kollegium/Protokolle/Konferenz.md"] = 404
    _faellig(suchordner)
    bericht = lauf()
    assert bericht.fehler == 0
    assert not NextcloudDatei.objects.filter(pfad__endswith="Konferenz.md").exists()
    suchordner.refresh_from_db()
    assert suchordner.dateizahl == 1


def test_suchordner_verschwunden(db, nc_zugang, fake_dav, suchordner):
    _kollegium(fake_dav)
    lauf()
    fake_dav.status["Kollegium"] = 404
    _faellig(suchordner)
    lauf()
    suchordner.refresh_from_db()
    assert suchordner.fehler == "Diesen Ordner gibt es in der Nextcloud nicht (mehr)."
    assert suchordner.dateizahl == 0
    assert not NextcloudDatei.objects.exists()


def test_nicht_erreichbar_loescht_nichts(db, nc_zugang, fake_dav, suchordner):
    _kollegium(fake_dav)
    lauf()
    fake_dav.nicht_erreichbar = True
    _faellig(suchordner)
    bericht = lauf()
    assert bericht.fehler == 1
    suchordner.refresh_from_db()
    assert "nicht erreichbar" in suchordner.fehler
    assert NextcloudDatei.objects.count() == 3


def test_unterordner_weg_blendet_nur_dessen_dateien_aus(db, nc_zugang, fake_dav, suchordner):
    _kollegium(fake_dav)
    lauf()
    fake_dav.status["Kollegium/Protokolle"] = 403
    _faellig(suchordner)
    lauf()
    assert set(NextcloudDatei.objects.values_list("pfad", flat=True)) == {
        "Kollegium/Konzept.txt", "Kollegium/Logo.png",
    }
    suchordner.refresh_from_db()
    assert "1 Unterordner" in suchordner.fehler


def test_zu_grosse_datei_wird_nicht_geladen(db, nc_zugang, fake_dav, suchordner, settings):
    settings.NEXTCLOUD_MAX_BYTES = 10
    _kollegium(fake_dav)
    lauf()
    konzept = NextcloudDatei.objects.get(pfad="Kollegium/Konzept.txt")
    assert konzept.suchtext == "" and "zu groß" in konzept.fehler
    assert konzept.geprueft_am is not None  # erst bei neuem ETag wieder versuchen


def test_lauf_ohne_zugang_tut_nichts(db, suchordner):
    bericht = lauf()
    assert (bericht.ordner, bericht.dateien, bericht.fehler) == (0, 0, 0)
    suchordner.refresh_from_db()
    assert suchordner.zuletzt_geprueft is None


def test_sofort_ordner_zuerst_und_zurueckgesetzt(db, nc_zugang, fake_dav):
    _kollegium(fake_dav)
    fake_dav.datei("Fachschaft/Mathe.txt", "Rechenkonferenz", "f1")
    nie_geprueft = Suchordner.objects.create(name="Kollegium", pfad="Kollegium")
    eilig = Suchordner.objects.create(
        name="Fachschaft", pfad="Fachschaft", sofort=True,
        zuletzt_geprueft=timezone.now(),
    )
    bericht = lauf(dateibudget=1, ordnerbudget=1)
    assert bericht.ordner == 1 and bericht.dateien == 1
    eilig.refresh_from_db()
    nie_geprueft.refresh_from_db()
    assert eilig.sofort is False and eilig.dateizahl == 1
    assert nie_geprueft.zuletzt_geprueft is None
    assert fake_dav.abrufe == ["Fachschaft/Mathe.txt"]


# --- Hintergrund und Sperre -------------------------------------------------


@pytest.fixture
def fremde_sperre():
    """Hält die Indexierungssperre aus einer zweiten Datenbankverbindung."""
    s = connection.settings_dict
    with psycopg.connect(
        dbname=s["NAME"], user=s["USER"], password=s["PASSWORD"],
        host=s["HOST"], port=s["PORT"] or 5432, autocommit=True,
    ) as fremd:
        fremd.execute("SELECT pg_advisory_lock(%s)", [indexierung.SPERRE])
        yield
        fremd.execute("SELECT pg_advisory_unlock(%s)", [indexierung.SPERRE])


def _gesperrt_von_anderen() -> bool:
    with connection.cursor() as c:
        c.execute(
            "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND objid = %s",
            [indexierung.SPERRE],
        )
        return c.fetchone()[0] > 0


def test_hintergrund_einmal_mit_sperre(db, nc_zugang, fake_dav, suchordner):
    _kollegium(fake_dav)
    call_command("hintergrund", "--einmal")
    assert NextcloudDatei.objects.count() == 3
    assert not _gesperrt_von_anderen()  # Sperre wieder freigegeben


def test_hintergrund_ueberspringt_bei_fremder_sperre(
    db, nc_zugang, fake_dav, suchordner, fremde_sperre
):
    _kollegium(fake_dav)
    call_command("hintergrund", "--einmal")
    assert not NextcloudDatei.objects.exists()


def test_hintergrund_ohne_zugang(db, suchordner, monkeypatch):
    def nie(*a, **k):
        raise AssertionError("lauf() darf ohne Zugang nicht starten")

    monkeypatch.setattr(indexierung, "lauf", nie)
    call_command("hintergrund", "--einmal")


def test_hintergrund_faengt_fehler_ab(db, nc_zugang, suchordner, monkeypatch, caplog):
    def kaputt(*a, **k):
        raise RuntimeError("kaputt")

    monkeypatch.setattr(indexierung, "lauf", kaputt)
    call_command("hintergrund", "--einmal")
    assert "kaputt" in caplog.text


def test_nextcloud_indexieren_befehl(db, nc_zugang, fake_dav, suchordner):
    _kollegium(fake_dav)
    aus = StringIO()
    call_command("nextcloud_indexieren", "--anzahl", "1", "--ordner-anzahl", "1", stdout=aus)
    assert aus.getvalue().strip() == "1 Ordner geprüft, 1 Dateien gelesen, 0 Fehler."
    assert len(fake_dav.abrufe) == 1

    call_command("nextcloud_indexieren", "--alle", stdout=StringIO())
    assert len(fake_dav.abrufe) == 3


def test_nextcloud_indexieren_bei_fremder_sperre(
    db, nc_zugang, fake_dav, suchordner, fremde_sperre
):
    _kollegium(fake_dav)
    aus = StringIO()
    call_command("nextcloud_indexieren", stdout=aus)
    assert "übersprungen" in aus.getvalue()
    assert not NextcloudDatei.objects.exists()


# --- Gunicorn ---------------------------------------------------------------


def _gunicorn_konfig():
    pfad = Path(__file__).resolve().parent.parent / "docker" / "gunicorn.conf.py"
    spec = importlib.util.spec_from_file_location("gunicorn_konfig_test", pfad)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


class _Server:
    class log:  # noqa: N801
        @staticmethod
        def info(*a, **k):
            pass


class _Prozess:
    def __init__(self, args, **kwargs):
        self.args = args
        self.beendet = False
        self.pid = 4711

    def poll(self):
        return 0 if self.beendet else None

    def terminate(self):
        self.beendet = True

    def wait(self, timeout=None):
        return 0


def test_gunicorn_konfig_respektiert_schalter(monkeypatch):
    gestartet = []
    monkeypatch.setenv("SW_HINTERGRUND", "false")
    konf = _gunicorn_konfig()
    monkeypatch.setattr(konf.subprocess, "Popen", lambda *a, **k: gestartet.append(a))
    konf.when_ready(_Server())
    assert gestartet == []
    konf.on_exit(_Server())  # ohne Unterprozess kein Fehler


def test_gunicorn_konfig_startet_und_beendet_hintergrund(monkeypatch):
    monkeypatch.delenv("SW_HINTERGRUND", raising=False)
    monkeypatch.delenv("SW_WORKER", raising=False)
    konf = _gunicorn_konfig()
    assert konf.workers == 2 and konf.timeout == 120 and konf.worker_tmp_dir == "/tmp"
    monkeypatch.setattr(konf.subprocess, "Popen", _Prozess)
    konf.when_ready(_Server())
    prozess = konf._hintergrund
    assert prozess.args[-2:] == ["manage.py", "hintergrund"]
    konf.on_exit(_Server())
    assert prozess.beendet


def test_gunicorn_ohne_steuersocket_im_schreibgeschuetzten_container():
    # Abnahme: Gunicorn 26 legt sonst $HOME/.gunicorn/gunicorn.ctl an; der App-Container
    # ist read_only, das ergab bei jedem Start „Control server error: Read-only file system“.
    from gunicorn.config import Config

    konf = _gunicorn_konfig()
    assert konf.control_socket_disable is True
    assert "control_socket_disable" in Config().settings


@pytest.mark.parametrize("status", [503, 401, 429])
def test_voruebergehender_fehler_beim_abruf_bleibt_offen(
    db, nc_zugang, fake_dav, suchordner, status
):
    _kollegium(fake_dav)
    fake_dav.status_get["Kollegium/Konzept.txt"] = status
    bericht = lauf()
    assert bericht.fehler == 1
    konzept = NextcloudDatei.objects.get(pfad="Kollegium/Konzept.txt")
    assert konzept.geprueft_am is None and konzept.fehler  # später neu versuchen
    assert konzept.suchtext == ""

    del fake_dav.status_get["Kollegium/Konzept.txt"]
    lauf()
    konzept.refresh_from_db()
    assert "Hausaufgabenkonzept" in konzept.suchtext and konzept.fehler == ""


def test_dateifehler_blockiert_die_reihe_nicht(db, nc_zugang, fake_dav, suchordner):
    _kollegium(fake_dav)
    fake_dav.status_get["Kollegium/Konzept.txt"] = 415
    bericht = lauf()
    assert bericht.fehler == 1 and bericht.dateien == 3
    konzept = NextcloudDatei.objects.get(pfad="Kollegium/Konzept.txt")
    assert "unerwartet" in konzept.fehler and konzept.geprueft_am is not None
    assert NextcloudDatei.objects.filter(geprueft_am__isnull=True).count() == 0


class _Abgeschossen(BaseException):
    """Wie ein harter Abbruch (Speichergrenze, SIGKILL): kein except greift mehr."""


def test_harter_abbruch_beim_auslesen_blockiert_die_reihe_nicht(
    db, nc_zugang, fake_dav, suchordner, monkeypatch
):
    # Abnahme Schulplattform: Eine Datei, deren Auslesen den Prozess abschießt, stand
    # sonst bei jedem Lauf wieder vorn, und keine Datei dahinter kam je dran.
    _kollegium(fake_dav)
    echt = extraktion.text_holen

    def stirbt_an_konzept(pfad, name=""):
        if name == "Konzept.txt":
            raise _Abgeschossen
        return echt(pfad, name)

    monkeypatch.setattr(extraktion, "text_holen", stirbt_an_konzept)
    with pytest.raises(_Abgeschossen):
        while True:  # so lange, bis Konzept.txt drankommt
            lauf(dateibudget=1)
    konzept = NextcloudDatei.objects.get(pfad="Kollegium/Konzept.txt")
    assert konzept.geprueft_am is not None and konzept.fehler == indexierung.ABGEBROCHEN

    lauf()  # die übrigen Dateien kommen dran, Konzept.txt nicht noch einmal
    assert NextcloudDatei.objects.filter(geprueft_am__isnull=True).count() == 0
    konferenz = NextcloudDatei.objects.get(pfad="Kollegium/Protokolle/Konferenz.md")
    assert "Lesezeit" in konferenz.suchtext

    # Ändert sich die Datei in der Nextcloud (neues ETag), wird sie neu gelesen.
    monkeypatch.setattr(extraktion, "text_holen", echt)
    fake_dav.datei("Kollegium/Konzept.txt", "Unser neues Hausaufgabenkonzept", "e1b")
    _faellig(suchordner)
    lauf()
    konzept.refresh_from_db()
    assert "Hausaufgabenkonzept" in konzept.suchtext and konzept.fehler == ""


def test_falsches_passwort_im_ordnerlauf_laesst_dateien_offen(
    db, nc_zugang, fake_dav, suchordner, monkeypatch
):
    _kollegium(fake_dav)
    lauf(dateibudget=1)  # zwei Dateien bleiben offen
    assert NextcloudDatei.objects.filter(geprueft_am__isnull=True).count() == 2
    monkeypatch.setattr(client, "_transport", httpx.MockTransport(lambda r: httpx.Response(401)))
    _faellig(suchordner)
    bericht = lauf()
    assert (bericht.ordner, bericht.dateien, bericht.fehler) == (1, 0, 1)
    assert NextcloudDatei.objects.filter(geprueft_am__isnull=True).count() == 2
    suchordner.refresh_from_db()
    assert suchordner.fehler == "Benutzername oder App-Passwort stimmen nicht."
    assert suchordner.dateizahl == 3  # nichts gelöscht


def test_kaputte_adresse_gibt_alltagsmeldung(db, nc_zugang, fake_dav):
    from kern.models import Einstellungen

    e = Einstellungen.laden()
    e.nextcloud_url = "https://host:abc"
    e.save()
    assert client.verbindung_pruefen() == (
        "Die Nextcloud ist gerade nicht erreichbar. Versuch es später noch einmal."
    )


def test_hintergrund_endet_ohne_eltern_und_bei_sigterm(db, monkeypatch):
    import signal

    from nextcloud.management.commands import hintergrund

    eltern = iter([4711, 4711, 4711, 1])  # Start, zwei Durchgänge, dann verwaist
    monkeypatch.setattr(hintergrund.os, "getppid", lambda: next(eltern))
    monkeypatch.setattr(hintergrund.os, "nice", lambda n: (_ for _ in ()).throw(OSError()))
    monkeypatch.setattr(hintergrund.time, "sleep", lambda s: None)
    handler = {}
    monkeypatch.setattr(hintergrund.signal, "signal", lambda sig, fn: handler.setdefault(sig, fn))
    durchgaenge = []
    monkeypatch.setattr(
        hintergrund.Command, "durchgang", lambda self, letzter: durchgaenge.append(letzter)
    )
    call_command("hintergrund")
    assert len(durchgaenge) == 2
    with pytest.raises(SystemExit):
        handler[signal.SIGTERM](signal.SIGTERM, None)
