"""Datum einer Seite: optional, Vorlagen können es mit heute vorbelegen."""

from __future__ import annotations

import datetime

from django.urls import reverse
from django.utils import timezone

from seiten import dienste
from seiten.models import Bereich, Seite, Vorlage


def test_protokoll_vorlage_belegt_datum_mit_heute_vor(client_kollegin):
    protokoll = Vorlage.objects.get(name="Protokoll")
    assert protokoll.mit_datum is True
    assert Vorlage.objects.get(name="Ablauf").mit_datum is False
    html = client_kollegin.get(reverse("seiten:neu"), {"vorlage": protokoll.pk}).content.decode()
    heute = timezone.localdate().isoformat()
    assert 'type="date"' in html
    assert f'value="{heute}"' in html


def test_ohne_vorlagen_datum_bleibt_leer(client_kollegin):
    ablauf = Vorlage.objects.get(name="Ablauf")
    html = client_kollegin.get(reverse("seiten:neu"), {"vorlage": ablauf.pk}).content.decode()
    assert 'name="datum"' in html
    assert f'value="{timezone.localdate().isoformat()}"' not in html


def test_datum_wird_gespeichert_und_angezeigt(client_kollegin):
    antwort = client_kollegin.post(
        reverse("seiten:neu"),
        {"titel": "Konferenz", "inhalt": "<p>x</p>", "datum": "2026-11-03"},
    )
    seite = Seite.objects.get(titel="Konferenz")
    assert seite.datum == datetime.date(2026, 11, 3)
    html = client_kollegin.get(antwort.url).content.decode()
    assert "Dienstag, 3.11.2026" in html


def test_datum_aendern_ohne_neuen_stand(client_kollegin, kollegin):
    seite = dienste.anlegen(kollegin, "Konferenz", "<p>x</p>")
    staende = seite.staende.count()
    client_kollegin.post(
        reverse("seiten:bearbeiten", args=[seite.pk]),
        {
            "titel": "Konferenz",
            "inhalt": "<p>x</p>",
            "datum": "2026-10-01",
            "basis_stand_id": seite.aktueller_stand_id,
        },
    )
    seite.refresh_from_db()
    assert seite.datum == datetime.date(2026, 10, 1)
    assert seite.staende.count() == staende
    # Bearbeiten zeigt das Datum wieder an
    html = client_kollegin.get(reverse("seiten:bearbeiten", args=[seite.pk])).content.decode()
    assert 'value="2026-10-01"' in html


def test_datum_leeren(client_kollegin, kollegin):
    seite = dienste.anlegen(kollegin, "K", "", datum=datetime.date(2026, 1, 2))
    client_kollegin.post(
        reverse("seiten:bearbeiten", args=[seite.pk]),
        {"titel": "K", "inhalt": "", "datum": "", "basis_stand_id": seite.aktueller_stand_id},
    )
    seite.refresh_from_db()
    assert seite.datum is None


def test_speichern_ohne_datum_angabe_laesst_datum_stehen(kollegin):
    seite = dienste.anlegen(kollegin, "K", "", datum=datetime.date(2026, 1, 2))
    dienste.speichern(
        seite, kollegin, titel="K2", inhalt="", schlagworte=[], bereich=None,
        nur_betreuung=False, basis_stand_id=seite.aktueller_stand_id,
    )  # fmt: skip
    seite.refresh_from_db()
    assert seite.datum == datetime.date(2026, 1, 2)


def test_bereich_sortiert_neueste_datierte_seiten_zuerst(client_kollegin, kollegin):
    bereich = Bereich.objects.get(name="Beschlüsse & Protokolle")
    dienste.anlegen(kollegin, "A ohne Datum", "", bereich=bereich)
    dienste.anlegen(kollegin, "Z alt", "", bereich=bereich, datum=datetime.date(2026, 1, 5))
    dienste.anlegen(kollegin, "M neu", "", bereich=bereich, datum=datetime.date(2026, 9, 1))
    html = client_kollegin.get(reverse("seiten:bereich", args=[bereich.pk])).content.decode()
    assert html.index("M neu") < html.index("Z alt") < html.index("A ohne Datum")
    assert "1.9.2026" in html


def test_vorlage_mit_datum_in_der_verwaltung(client_betreuung):
    ablauf = Vorlage.objects.get(name="Ablauf")
    url = reverse("verwaltung:vorlage", args=[ablauf.pk])
    assert "Datum mit heute vorbelegen" in client_betreuung.get(url).content.decode()
    daten = {"name": "Ablauf", "inhalt": "<p>x</p>", "mit_datum": "on"}
    antwort = client_betreuung.post(url, daten)
    assert antwort.status_code == 302
    ablauf.refresh_from_db()
    assert ablauf.mit_datum is True


def test_konflikt_behaelt_datum(client_kollegin, kollegin, betreuung):
    seite = dienste.anlegen(kollegin, "K", "<p>1</p>")
    alt = seite.aktueller_stand_id
    dienste.speichern(
        seite, betreuung, titel="K", inhalt="<p>2</p>", schlagworte=[], bereich=None,
        nur_betreuung=False, basis_stand_id=alt,
    )  # fmt: skip
    url = reverse("seiten:bearbeiten", args=[seite.pk])
    daten = {"titel": "K", "inhalt": "<p>3</p>", "datum": "2026-05-04", "basis_stand_id": alt}
    antwort = client_kollegin.post(url, daten)
    assert antwort.status_code == 409
    assert 'name="datum" value="2026-05-04"' in antwort.content.decode()
    seite.refresh_from_db()
    assert seite.datum is None
    client_kollegin.post(
        url, {**daten, "basis_stand_id": seite.aktueller_stand_id, "trotzdem": "1"}
    )
    seite.refresh_from_db()
    assert seite.datum == datetime.date(2026, 5, 4)


def test_arbeitsplan_seiten_behalten_datum(client_kollegin, arbeitsplan_an):
    from arbeitsplan.models import Planseite

    kapitel = Planseite.objects.filter(plan=arbeitsplan_an, art="kapitel").first().seite
    Seite.objects.filter(pk=kapitel.pk).update(datum=datetime.date(2026, 2, 2))
    url = reverse("arbeitsplan:kapitel_bearbeiten", args=["deutsch", "1"])
    html = client_kollegin.get(url).content.decode()
    assert 'name="datum"' not in html
    client_kollegin.post(
        url, {"inhalt": "<p>neu</p>", "basis_stand_id": kapitel.aktueller_stand_id}
    )
    kapitel.refresh_from_db()
    assert "neu" in kapitel.inhalt and kapitel.datum == datetime.date(2026, 2, 2)
