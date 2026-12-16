"""Kapitel in Bereichslisten, Startseite und Suche (nur Hauptseiten, Kapitel mit Konzept)."""

from __future__ import annotations

import datetime

from django.urls import reverse

from seiten import beschluesse, dienste, kapitel
from seiten.bereichsliste import bereiche_mit_anzahl
from seiten.models import Beschluss, Gremium
from suche import dienste as suche

TAG = datetime.date(2026, 11, 2)


def _konzept(autor, bereich=None, titel="Hauptkonzept", kapitel_titel="Zora", **kw):
    h = dienste.anlegen(autor, titel, "<p>x</p>", bereich=bereich, **kw)
    k = kapitel.anlegen(h, autor, kapitel_titel)
    return h, k


def _text_setzen(seite, autor, text):
    dienste.speichern(
        seite, autor, titel=seite.titel, inhalt=text, schlagworte=[], bereich=seite.bereich,
        nur_betreuung=seite.nur_betreuung, basis_stand_id=seite.aktueller_stand_id,
    )  # fmt: skip


def test_bereich_zeigt_nur_hauptseite(client_kollegin, kollegin, bereich):
    _konzept(kollegin, bereich)
    html = client_kollegin.get(reverse("seiten:bereich", args=[bereich.pk])).content.decode()
    assert "Hauptkonzept" in html
    assert "Zora" not in html


def test_bereichsanzahl_zaehlt_nur_hauptseiten(kollegin, bereich):
    h, _ = _konzept(kollegin, bereich)
    kapitel.anlegen(h, kollegin, "Berta")
    kapitel.anlegen(h, kollegin, "Clara")
    zahlen = {e["bereich"].pk: e["anzahl"] for e in bereiche_mit_anzahl(kollegin)}
    assert zahlen[bereich.pk] == 1


def test_suche_findet_kapitel_mit_konzept(client_kollegin, kollegin):
    h, k = _konzept(kollegin)
    _text_setzen(k, kollegin, "<p>Lesepaten besuchen die Klassen</p>")
    treffer = [t for t in suche.suchen(kollegin, "Lesepaten") if t.titel == "Zora"]
    assert len(treffer) == 1
    assert treffer[0].konzept == "Hauptkonzept"
    html = client_kollegin.get(reverse("suche:ergebnisse"), {"q": "Lesepaten"}).content.decode()
    assert "Hauptkonzept ›" in html


def test_suche_unterkapitel_nennt_hauptseite(kollegin):
    h, k = _konzept(kollegin)
    u = kapitel.anlegen(k, kollegin, "Ulla")
    _text_setzen(u, kollegin, "<p>Lesepaten</p>")
    treffer = [t for t in suche.suchen(kollegin, "Lesepaten") if t.titel == "Ulla"]
    assert treffer[0].konzept == "Hauptkonzept"


def test_hauptseite_hat_kein_konzept(kollegin):
    dienste.anlegen(kollegin, "Lesepaten-Seite", "<p>Lesepaten</p>")
    assert [t.konzept for t in suche.suchen(kollegin, "Lesepaten")] == [""]


def test_vorschlaege_zeigen_konzept(client_kollegin, kollegin):
    h, k = _konzept(kollegin, kapitel_titel="Lesepaten")
    gruppen = suche.vorschlaege_gruppiert(kollegin, "Lesep")
    treffer = [t for g in gruppen for t in g.treffer if t.titel == "Lesepaten"]
    assert treffer[0].konzept == "Hauptkonzept"
    html = client_kollegin.get(reverse("suche:vorschlaege"), {"q": "Lesep"}).content.decode()
    assert "Hauptkonzept ›" in html


def test_startseite_kapitel_mit_konzept(client_kollegin, kollegin, bereich):
    h, k = _konzept(kollegin, bereich)
    _text_setzen(k, kollegin, "<p>neu</p>")
    html = client_kollegin.get(reverse("kern:startseite")).content.decode()
    assert f'<a href="{reverse("seiten:ansehen", args=[k.pk])}">Zora</a>' in html
    assert 'liste-ruhig__neben">Hauptkonzept</span>' in html


def test_betreuungskonzept_bleibt_verborgen(client_kollegin, kollegin, betreuung):
    h, k = _konzept(betreuung, nur_betreuung=True)
    _text_setzen(k, betreuung, "<p>Lesepaten</p>")
    assert k.nur_betreuung
    assert suche.suchen(kollegin, "Lesepaten") == []
    assert suche.vorschlaege_gruppiert(kollegin, "Lesep") == []
    html = client_kollegin.get(reverse("kern:startseite")).content.decode()
    assert "Zora" not in html
    assert "Hauptkonzept" not in html
    assert client_kollegin.get(reverse("seiten:ansehen", args=[k.pk])).status_code == 404


def test_startseite_abfragen(client_kollegin, kollegin, django_assert_max_num_queries):
    gremium = Gremium.objects.get_or_create(name="Konferenz")[0]
    for i in range(2):
        h = dienste.anlegen(kollegin, f"Konzept {i}", "<p>x</p>")
        kapitel.anlegen(h, kollegin, f"Kapitel {i}a")
        if i == 0:
            kapitel.anlegen(h, kollegin, "Kapitel 0b")
        beschluesse.eintragen(h, kollegin, gremium=gremium, datum=TAG)
    for i in range(3):
        s = dienste.anlegen(kollegin, f"Seite {i}", "<p>x</p>")
        beschluesse.eintragen(s, kollegin, gremium=gremium, datum=TAG)
    # Dieselbe Grenze wie tests/test_startseite.py::test_keine_n_plus_1.
    with django_assert_max_num_queries(20):
        assert client_kollegin.get(reverse("kern:startseite")).status_code == 200


def test_gebuendelte_aenderung_stimmt_mit_siegel_ueberein(kollegin):
    gremium = Gremium.objects.get_or_create(name="Konferenz")[0]
    faelle = {}
    for name in ("glatt", "geaendert", "neu", "geloescht", "endgueltig"):
        h = dienste.anlegen(kollegin, f"Konzept {name}", "<p>x</p>")
        k = kapitel.anlegen(h, kollegin, f"Kapitel {name}")
        u = kapitel.anlegen(k, kollegin, f"Unter {name}")
        faelle[name] = (h, k, u, beschluesse.eintragen(h, kollegin, gremium=gremium, datum=TAG))
    _text_setzen(faelle["geaendert"][2], kollegin, "<p>anders</p>")
    kapitel.anlegen(faelle["neu"][0], kollegin, "Dazu")
    dienste.in_papierkorb(faelle["geloescht"][1], kollegin)
    dienste.in_papierkorb(faelle["endgueltig"][2], kollegin)
    dienste.endgueltig_loeschen(faelle["endgueltig"][2])
    alle = list(
        beschluesse.mit_kapitelmarke(Beschluss.objects.all()).select_related("seite")
    )
    erwartet = {b.seite_id: beschluesse.seitdem_geaendert(b) for b in alle}
    assert beschluesse.geaendert_je_seite(alle) == erwartet
    assert erwartet[faelle["glatt"][0].pk] is False
    assert erwartet[faelle["geaendert"][0].pk] is True
    assert erwartet[faelle["neu"][0].pk] is True
    assert erwartet[faelle["geloescht"][0].pk] is True
    assert erwartet[faelle["endgueltig"][0].pk] is True
