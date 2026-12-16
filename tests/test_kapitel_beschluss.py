"""Ein Beschluss für das ganze Konzept: Kapitelstände, Siegel, Anzeige."""

from __future__ import annotations

import datetime

import pytest
from django.urls import reverse

from seiten import beschluesse, dienste, kapitel
from seiten.models import Gremium

TAG = datetime.date(2026, 11, 2)


@pytest.fixture
def gremium(db):
    return Gremium.objects.get(name="Lehrerkonferenz")


def _aendern(seite, autor, text):
    dienste.speichern(
        seite, autor, titel=seite.titel, inhalt=text, schlagworte=[], bereich=seite.bereich,
        nur_betreuung=seite.nur_betreuung, basis_stand_id=seite.aktueller_stand_id,
    )  # fmt: skip
    seite.refresh_from_db()


def _beschluss(seite, nutzer, gremium):
    return beschluesse.eintragen(seite, nutzer, gremium=gremium, datum=TAG)


@pytest.fixture
def konzept(kollegin, bereich):
    h = dienste.anlegen(kollegin, "H", "<p>x</p>", bereich=bereich)
    a = kapitel.anlegen(h, kollegin, "A")
    b = kapitel.anlegen(h, kollegin, "B")
    return h, a, b


def test_beschluss_haelt_kapitel_fest(konzept, kollegin, gremium):
    h, a, b = konzept
    besch = _beschluss(h, kollegin, gremium)
    assert set(besch.kapitel) == {str(a.pk), str(b.pk)}
    assert besch.kapitel[str(a.pk)] == {"stand": a.aktueller_stand_id, "titel": "A"}
    assert besch.kapitel[str(b.pk)]["stand"] == b.aktueller_stand_id


def test_kein_beschluss_an_kapitel(konzept, kollegin, gremium, client_kollegin):
    h, a, _ = konzept
    with pytest.raises(ValueError):
        _beschluss(a, kollegin, gremium)
    antwort = client_kollegin.get(reverse("seiten:beschluss_eintragen", args=[a.pk]))
    assert antwort.status_code == 302
    assert antwort.url == reverse("seiten:beschluss_eintragen", args=[h.pk])


def test_siegel_geaendert_neu_geloescht(konzept, kollegin, gremium):
    h, a, b = konzept
    besch = _beschluss(h, kollegin, gremium)
    _aendern(a, kollegin, "<p>neu</p>")
    c = kapitel.anlegen(h, kollegin, "C")
    dienste.in_papierkorb(b, kollegin)
    siegel = beschluesse.konzept_siegel(besch)
    assert siegel.geaendert == [a]
    assert siegel.neu == [c]
    assert siegel.geloescht == [b]
    assert siegel.anzahl == 3
    assert beschluesse.seitdem_geaendert(besch)


def test_siegel_endgueltig_geloescht(konzept, kollegin, gremium):
    h, _, b = konzept
    besch = _beschluss(h, kollegin, gremium)
    dienste.in_papierkorb(b, kollegin)
    dienste.endgueltig_loeschen(b)
    assert beschluesse.konzept_siegel(besch).endgueltig_geloescht == ["B"]


def test_umordnen_ist_keine_aenderung(konzept, kollegin, gremium):
    h, _, b = konzept
    besch = _beschluss(h, kollegin, gremium)
    kapitel.verschieben(b, "hoch")
    assert beschluesse.konzept_siegel(besch).anzahl == 0
    assert not beschluesse.seitdem_geaendert(besch)


def test_alter_beschluss_ohne_kapitel(kollegin, bereich, gremium):
    h = dienste.anlegen(kollegin, "H", "<p>x</p>", bereich=bereich)
    besch = _beschluss(h, kollegin, gremium)
    a = kapitel.anlegen(h, kollegin, "A")
    assert beschluesse.konzept_siegel(besch).neu == [a]
    assert beschluesse.stand_fuer(h).seitdem_geaendert


def test_ansehen_hauptseite_zeigt_siegel(konzept, kollegin, gremium, client_kollegin):
    h, a, b = konzept
    _beschluss(h, kollegin, gremium)
    _aendern(a, kollegin, "<p>neu</p>")
    kapitel.anlegen(h, kollegin, "Cäsar")
    dienste.in_papierkorb(b, kollegin)
    html = client_kollegin.get(reverse("seiten:ansehen", args=[h.pk])).content.decode()
    assert "seit dem Beschluss geändert: <a" in html
    assert f'href="{reverse("seiten:ansehen", args=[a.pk])}">A</a>' in html
    assert "neu seit dem Beschluss: <a" in html and "Cäsar" in html
    assert "seit dem Beschluss gelöscht: B" in html


def test_ansehen_kapitel(konzept, kollegin, gremium, client_kollegin):
    h, a, _ = konzept
    _beschluss(h, kollegin, gremium)
    url = reverse("seiten:ansehen", args=[a.pk])
    html = client_kollegin.get(url).content.decode()
    assert "Beschlossen mit dem Konzept" in html
    assert "Lehrerkonferenz" in html and "2.11.2026" in html
    assert "Beschluss eintragen" not in html
    assert "seit dem Beschluss geändert" not in html
    _aendern(a, kollegin, "<p>neu</p>")
    html = client_kollegin.get(url).content.decode()
    assert "seit dem Beschluss geändert" in html
    assert "Beschluss eintragen" not in html


def test_ansehen_neues_kapitel(konzept, kollegin, gremium, client_kollegin):
    h, _, _ = konzept
    _beschluss(h, kollegin, gremium)
    c = kapitel.anlegen(h, kollegin, "C")
    html = client_kollegin.get(reverse("seiten:ansehen", args=[c.pk])).content.decode()
    assert "neu seit dem Beschluss" in html


def test_beschluesse_uebersicht_eine_zeile(konzept, kollegin, gremium):
    h, a, _ = konzept
    _beschluss(h, kollegin, gremium)
    zeilen = beschluesse.zeilen_fuer(kollegin)
    assert [z.titel for z in zeilen] == ["H"] and not zeilen[0].geaendert
    _aendern(a, kollegin, "<p>neu</p>")
    zeilen = beschluesse.zeilen_fuer(kollegin)
    assert len(zeilen) == 1 and zeilen[0].geaendert


def test_startseite_siegel_geaendert_durch_kapitel(
    konzept, kollegin, gremium, client_kollegin
):
    h, a, _ = konzept
    _beschluss(h, kollegin, gremium)
    start = reverse("kern:startseite")
    assert "siegel--geaendert" not in client_kollegin.get(start).content.decode()
    _aendern(a, kollegin, "<p>neu</p>")
    html = client_kollegin.get(start).content.decode()
    assert "siegel--geaendert" in html and "seit dem Beschluss geändert" in html


def test_seitenbeschluss_ohne_kapitel_unveraendert(kollegin, bereich, gremium):
    s = dienste.anlegen(kollegin, "S", "<p>x</p>", bereich=bereich)
    _beschluss(s, kollegin, gremium)
    stand = beschluesse.stand_fuer(s)
    assert stand.siegel is None and not stand.seitdem_geaendert
    _aendern(s, kollegin, "<p>y</p>")
    stand = beschluesse.stand_fuer(s)
    assert stand.siegel is None and stand.seitdem_geaendert


def test_hauptseite_nur_kapitel_geaendert_ohne_standlink(
    konzept, kollegin, gremium, client_kollegin
):
    h, a, _ = konzept
    besch = _beschluss(h, kollegin, gremium)
    _aendern(a, kollegin, "<p>neu</p>")
    html = client_kollegin.get(reverse("seiten:ansehen", args=[h.pk])).content.decode()
    zeile = html.split('class="siegelzeile"', 1)[1].split("</p>", 1)[0]
    assert "seit dem Beschluss geändert" in zeile
    assert "beschlossenen Stand ansehen" not in html
    assert reverse("seiten:stand", args=[h.pk, besch.stand_id]) not in html
    assert "seit dem Beschluss geändert: <a" in html


def test_hauptseite_selbst_geaendert_mit_standlink(konzept, kollegin, gremium, client_kollegin):
    h, _, _ = konzept
    besch = _beschluss(h, kollegin, gremium)
    _aendern(h, kollegin, "<p>neu</p>")
    html = client_kollegin.get(reverse("seiten:ansehen", args=[h.pk])).content.decode()
    ziel = reverse("seiten:stand", args=[h.pk, besch.stand_id])
    assert f'<a href="{ziel}">beschlossenen Stand ansehen</a>' in html
