"""Nextcloud-Dateien schon beim Anlegen einer Seite wählen."""

from __future__ import annotations

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse

from seiten.dienste import anlegen
from seiten.models import Anhang, Seite


@pytest.fixture
def dateien(fake_dav):
    fake_dav.datei("Kollegium/Plan.pdf", "x", "e1")
    fake_dav.datei("Kollegium/Konzepte/Medien.docx", "y", "e2")
    fake_dav.datei("Personal/Gehalt.pdf", "z", "e4")
    return fake_dav


def test_seite_hat_kurzen_nextcloud_knopf(client_kollegin, kollegin):
    seite = anlegen(kollegin, "Mit Dateien", "<p>x</p>")
    html = client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk])).content.decode()
    assert "</svg>Aus der Nextcloud\n" in html
    assert "Datei aus der Nextcloud wählen" not in html


def dialog(client, ordner_id=0, **abfrage):
    return client.get(reverse("nextcloud:dialog", args=[ordner_id]), {"neu": "1", **abfrage})


def test_neue_seite_hat_nextcloud_knopf(client_kollegin):
    html = client_kollegin.get(reverse("seiten:neu"), {"vorlage": ""}).content.decode()
    assert "</svg>Aus der Nextcloud\n" in html
    assert "Datei aus der Nextcloud wählen" not in html  # kurz, wie es die Schule wünscht
    assert reverse("nextcloud:dialog", args=[0]) + "?neu=1" in html
    assert 'id="nc-auswahl"' in html


def test_dialog_ohne_seite_waehlt_nur_aus(client_kollegin, nc_zugang, suchordner, dateien):
    antwort = dialog(client_kollegin)
    assert antwort.status_code == 200
    assert "Kollegium" in antwort.text and "?neu=1" in antwort.text
    html = dialog(client_kollegin, suchordner.pk).content.decode()
    assert "Plan.pdf" in html and "Konzepte" in html
    assert "data-nc-waehlen" in html and 'data-pfad="Kollegium/Plan.pdf"' in html
    assert f'data-ordner="{suchordner.pk}"' in html
    assert "<form" not in html
    html = dialog(client_kollegin, suchordner.pk, pfad="Kollegium/Konzepte").content.decode()
    assert "Medien.docx" in html and "neu=1" in html


def test_dialog_ohne_seite_bleibt_im_ordner(client_kollegin, nc_zugang, suchordner, dateien):
    assert dialog(client_kollegin, suchordner.pk, pfad="Personal").status_code == 403


def test_dialog_ohne_ziel_gibt_404(client_kollegin, nc_zugang, suchordner):
    assert client_kollegin.get(reverse("nextcloud:dialog", args=[0])).status_code == 404


def test_anlegen_verknuepft_gewaehlte_dateien(client_kollegin, nc_zugang, suchordner, dateien):
    antwort = client_kollegin.post(
        reverse("seiten:neu"),
        {
            "titel": "Elternabend",
            "inhalt": "",
            "nextcloud": [f"{suchordner.pk}|Kollegium/Plan.pdf"] * 2,
        },
    )
    assert antwort.status_code == 302
    seite = Seite.objects.get(titel="Elternabend")
    anhaenge = list(seite.anhaenge.all())
    assert [(a.art, a.nextcloud_pfad, a.name) for a in anhaenge] == [
        ("nextcloud", "Kollegium/Plan.pdf", "Plan.pdf")
    ]


@pytest.mark.parametrize(
    "wert", ["{o}|Personal/Gehalt.pdf", "{o}|../x", "999|Kollegium/Plan.pdf", "kaputt"]
)
def test_unerlaubte_auswahl_legt_seite_trotzdem_an(
    client_kollegin, nc_zugang, suchordner, dateien, wert
):
    antwort = client_kollegin.post(
        reverse("seiten:neu"),
        {"titel": "Elternabend", "inhalt": "", "nextcloud": [wert.format(o=suchordner.pk)]},
    )
    assert antwort.status_code == 302
    seite = Seite.objects.get(titel="Elternabend")
    assert not Anhang.objects.filter(seite=seite).exists()
    texte = [str(m) for m in get_messages(antwort.wsgi_request)]
    assert any("nicht verknüpft" in t for t in texte)


def test_auswahl_bleibt_bei_fehler_im_formular(client_kollegin, nc_zugang, suchordner):
    antwort = client_kollegin.post(
        reverse("seiten:neu"),
        {"titel": "", "inhalt": "", "nextcloud": [f"{suchordner.pk}|Kollegium/Plan.pdf"]},
    )
    html = antwort.content.decode()
    assert antwort.status_code == 200
    assert f'name="nextcloud" value="{suchordner.pk}|Kollegium/Plan.pdf"' in html
    assert "Plan.pdf" in html


def test_auswahl_ist_begrenzt(client_kollegin, nc_zugang, suchordner, dateien):
    from seiten.views import NC_HOECHSTENS

    werte = [f"{suchordner.pk}|Kollegium/Plan.pdf"] + [
        f"{suchordner.pk}|Kollegium/x{i}.pdf" for i in range(NC_HOECHSTENS + 10)
    ]
    client_kollegin.post(reverse("seiten:neu"), {"titel": "Viel", "inhalt": "", "nextcloud": werte})
    seite = Seite.objects.get(titel="Viel")
    assert seite.anhaenge.count() <= NC_HOECHSTENS


def test_dialog_neu_braucht_anmeldung(client, nc_zugang, suchordner):
    antwort = client.get(reverse("nextcloud:dialog", args=[0]), {"neu": "1"})
    assert antwort.status_code == 302 and "anmelden" in antwort.url
