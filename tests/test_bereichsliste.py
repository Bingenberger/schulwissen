"""Bereiche mit Seitenzahl und Farbe für Startseite, Bereiche und Bereich."""

from seiten.bereichsliste import FARBEN, bereiche_mit_anzahl
from seiten.dienste import anlegen
from seiten.models import Bereich


def test_anzahl_mit_unterbereichen_und_sichtbarkeit(kollegin, betreuung, bereich):
    unter = Bereich.objects.create(name="Lesen", eltern=bereich)
    anlegen(kollegin, "A", "", bereich=bereich)
    anlegen(kollegin, "B", "", bereich=unter)
    anlegen(betreuung, "Geheim", "", bereich=bereich, nur_betreuung=True)
    eintrag = next(e for e in bereiche_mit_anzahl(kollegin) if e["bereich"] == bereich)
    assert eintrag["anzahl"] == 2 and eintrag["unter"] == [unter]
    eintrag = next(e for e in bereiche_mit_anzahl(betreuung) if e["bereich"] == bereich)
    assert eintrag["anzahl"] == 3


def test_farben_reihum_nur_oberste_bereiche(kollegin, bereich):
    Bereich.objects.create(name="Lesen", eltern=bereich)
    liste = bereiche_mit_anzahl(kollegin)
    assert all(e["bereich"].eltern_id is None for e in liste)
    assert [e["farbe"] for e in liste] == [FARBEN[i % 4] for i in range(len(liste))]
    assert FARBEN == ("pfirsich", "mint", "himmel", "vanille")
