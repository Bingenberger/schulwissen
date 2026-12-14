"""Dateidialog: Nextcloud-Dateien aus freigegebenen Ordnern an Seiten hängen."""

from __future__ import annotations

import pytest
from django.core.exceptions import PermissionDenied
from django.urls import reverse

from nextcloud.zugriff import pfad_im_ordner
from seiten import dienste
from seiten.models import Anhang


@pytest.fixture
def seite(kollegin):
    return dienste.anlegen(kollegin, "Elternabend", "<p>Text</p>")


def dialog(client, seite, ordner_id=0, **abfrage):
    return client.get(
        reverse("nextcloud:dialog", args=[ordner_id]), {"seite": seite.pk, **abfrage}
    )


@pytest.fixture
def dateien(fake_dav):
    fake_dav.datei("Kollegium/Plan.pdf", "x", "e1")
    fake_dav.datei("Kollegium/Konzepte/Medien.docx", "y", "e2")
    fake_dav.datei("Kollegium2/Geheim.pdf", "z", "e3")
    fake_dav.datei("Personal/Gehalt.pdf", "z", "e4")
    return fake_dav


def test_dialog_zeigt_nur_freigegebene_ordner(
    client_kollegin, seite, nc_zugang, suchordner, dateien
):
    antwort = dialog(client_kollegin, seite)
    assert "Kollegium" in antwort.text
    assert "Personal" not in antwort.text
    antwort = dialog(client_kollegin, seite, suchordner.pk)
    assert "Plan.pdf" in antwort.text and "Konzepte" in antwort.text
    assert "Gehalt" not in antwort.text and "Geheim" not in antwort.text
    antwort = dialog(client_kollegin, seite, suchordner.pk, pfad="Kollegium/Konzepte")
    assert "Medien.docx" in antwort.text


@pytest.mark.parametrize(
    "pfad",
    [
        "../Personal", "/Personal", "Kollegium/../../Personal",
        "Kollegium2", "Personal", "Kollegium\\x",
    ],
)
def test_ausbruch_aus_ordner_verboten(
    client_kollegin, seite, nc_zugang, suchordner, dateien, pfad
):
    assert dialog(client_kollegin, seite, suchordner.pk, pfad=pfad).status_code == 403
    antwort = client_kollegin.post(
        reverse("seiten:anhang_verknuepfen", args=[seite.pk]),
        {"ordner_id": suchordner.pk, "pfad": pfad},
    )
    assert antwort.status_code == 403
    assert not Anhang.objects.exists()


def test_unterordner_aus_wenn_abgeschaltet(
    client_kollegin, seite, nc_zugang, suchordner, dateien
):
    suchordner.unterordner = False
    suchordner.save()
    antwort = dialog(client_kollegin, seite, suchordner.pk)
    assert "Plan.pdf" in antwort.text and "Konzepte" not in antwort.text
    unter = dialog(client_kollegin, seite, suchordner.pk, pfad="Kollegium/Konzepte")
    assert unter.status_code == 403
    antwort = client_kollegin.post(
        reverse("seiten:anhang_verknuepfen", args=[seite.pk]),
        {"ordner_id": suchordner.pk, "pfad": "Kollegium/Konzepte/Medien.docx"},
    )
    assert antwort.status_code == 403


def test_pfad_vergleich_nach_teilen(suchordner):
    assert pfad_im_ordner(suchordner, "Kollegium//Plan.pdf") == "Kollegium/Plan.pdf"
    with pytest.raises(PermissionDenied):
        pfad_im_ordner(suchordner, "Kollegium2/Geheim.pdf")
    with pytest.raises(PermissionDenied):
        pfad_im_ordner(suchordner, "Kollegium/a\x00b")


def test_verknuepfen_erzeugt_anhang_mit_weblink(client_kollegin, seite, nc_zugang, suchordner):
    url = reverse("seiten:anhang_verknuepfen", args=[seite.pk])
    daten = {"ordner_id": suchordner.pk, "pfad": "Kollegium/Konzepte/Medien.docx"}
    antwort = client_kollegin.post(url, daten, HTTP_HX_REQUEST="true")
    assert antwort.status_code == 200
    anhang = Anhang.objects.get()
    assert (anhang.art, anhang.name, anhang.groesse, anhang.suchtext) == (
        "nextcloud", "Medien.docx", 0, "",
    )
    assert anhang.nextcloud_pfad == "Kollegium/Konzepte/Medien.docx"
    assert (
        'href="https://cloud.example.org/apps/files/'
        '?dir=/Kollegium/Konzepte&amp;scrollto=Medien.docx"'
    ) in antwort.text
    assert 'target="_blank"' in antwort.text and "aus der Nextcloud" in antwort.text
    client_kollegin.post(url, daten, HTTP_HX_REQUEST="true")
    assert Anhang.objects.count() == 1


def test_dialog_ohne_ordner_freundlicher_hinweis(client_kollegin, seite):
    antwort = dialog(client_kollegin, seite)
    assert "Die Betreuung hat noch keine Nextcloud-Ordner freigegeben." in antwort.text


def test_dialog_nextcloud_nicht_erreichbar(
    client_kollegin, seite, nc_zugang, suchordner, fake_dav
):
    from nextcloud.client import NICHT_ERREICHBAR

    fake_dav.datei("Kollegium/Plan.pdf", "x", "e1")
    fake_dav.nicht_erreichbar = True
    antwort = dialog(client_kollegin, seite, suchordner.pk)
    assert antwort.status_code == 200
    assert 'role="alert"' in antwort.text
    assert NICHT_ERREICHBAR in antwort.text
    assert "Plan.pdf" not in antwort.text and "Anhängen" not in antwort.text


def test_dialog_und_verknuepfen_ohne_bearbeitungsrecht(
    client_kollegin, seite, nc_zugang, suchordner, dateien, monkeypatch
):
    for modul in ("nextcloud.views", "seiten.views", "seiten.anhaenge"):
        monkeypatch.setattr(f"{modul}.darf_bearbeiten", lambda *a, **k: False)
    assert dialog(client_kollegin, seite, suchordner.pk).status_code == 403
    antwort = client_kollegin.post(
        reverse("seiten:anhang_verknuepfen", args=[seite.pk]),
        {"ordner_id": suchordner.pk, "pfad": "Kollegium/Plan.pdf"},
    )
    assert antwort.status_code == 403
    assert not Anhang.objects.exists()


def test_unbekannter_ordner_404(client_kollegin, seite, nc_zugang, suchordner, dateien):
    assert dialog(client_kollegin, seite, 9999).status_code == 404
    antwort = client_kollegin.post(
        reverse("seiten:anhang_verknuepfen", args=[seite.pk]),
        {"ordner_id": 9999, "pfad": "Kollegium/Plan.pdf"},
    )
    assert antwort.status_code == 404


def test_pfad_aus_anderem_ordner_abgelehnt(client_kollegin, seite, nc_zugang, suchordner, dateien):
    from nextcloud.models import Suchordner

    Suchordner.objects.create(name="Konzepte", pfad="Konzepte")
    antwort = client_kollegin.post(
        reverse("seiten:anhang_verknuepfen", args=[seite.pk]),
        {"ordner_id": suchordner.pk, "pfad": "Konzepte/Medien.docx"},
    )
    assert antwort.status_code == 403
    assert not Anhang.objects.exists()


SCHLECHT = [
    "Kollegium/%2e%2e/Personal/Gehalt.pdf",
    "Kollegium/%2E%2E",
    "Kollegium/./../Personal/Gehalt.pdf",
    "//Personal/Gehalt.pdf",
    "Kollegium2/Geheim.pdf",
    "Kollegium2",
    "Kollegium\\..\\Personal",
]


@pytest.mark.parametrize("pfad", SCHLECHT)
def test_traversal_ueber_endpunkte(client_kollegin, seite, nc_zugang, suchordner, dateien, pfad):
    from urllib.parse import unquote

    url = reverse("nextcloud:dialog", args=[suchordner.pk])
    # roh in die Abfrage, damit %2e%2e unverändert beim Server ankommt
    antwort = client_kollegin.get(f"{url}?seite={seite.pk}&pfad={pfad}")
    assert antwort.status_code == 403
    antwort = client_kollegin.post(
        reverse("seiten:anhang_verknuepfen", args=[seite.pk]),
        {"ordner_id": suchordner.pk, "pfad": unquote(pfad)},
    )
    assert antwort.status_code == 403
    assert not Anhang.objects.exists()


@pytest.mark.parametrize(
    "pfad", ["Kollegium/Plan.pdf/", "Kollegium/./Plan.pdf", "Kollegium//Plan.pdf"]
)
def test_harmlose_schreibweisen_werden_normalisiert(
    client_kollegin, seite, nc_zugang, suchordner, dateien, pfad
):
    antwort = client_kollegin.post(
        reverse("seiten:anhang_verknuepfen", args=[seite.pk]),
        {"ordner_id": suchordner.pk, "pfad": pfad},
    )
    assert antwort.status_code == 302 or antwort.status_code == 200
    assert Anhang.objects.get().nextcloud_pfad == "Kollegium/Plan.pdf"


def test_ohne_unterordner_kein_hineinlisten_und_kein_verknuepfen(
    client_kollegin, seite, nc_zugang, suchordner, dateien
):
    suchordner.unterordner = False
    suchordner.save()
    url = reverse("nextcloud:dialog", args=[suchordner.pk])
    antwort = client_kollegin.get(f"{url}?seite={seite.pk}&pfad=Kollegium/Konzepte/")
    assert antwort.status_code == 403
    assert "Medien.docx" not in antwort.text
    antwort = client_kollegin.post(
        reverse("seiten:anhang_verknuepfen", args=[seite.pk]),
        {"ordner_id": suchordner.pk, "pfad": "Kollegium/Konzepte/Medien.docx"},
    )
    assert antwort.status_code == 403
    assert not Anhang.objects.exists()


def test_dialog_braucht_anmeldung_und_bearbeitungsrecht(
    client, client_kollegin, betreuung, nc_zugang, suchordner
):
    geheim = dienste.anlegen(betreuung, "Intern", "<p>x</p>", nur_betreuung=True)
    offen = dienste.anlegen(betreuung, "Offen", "<p>x</p>")
    assert dialog(client, offen).status_code == 302
    assert dialog(client_kollegin, geheim).status_code == 404
    assert client_kollegin.get(reverse("nextcloud:dialog", args=[0])).status_code == 404
    offen.geloescht_am = offen.erstellt
    offen.save()
    assert dialog(client_kollegin, offen).status_code == 404
