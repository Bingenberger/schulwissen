import re

import pytest
from django.urls import reverse

from arbeitsplan.dienste import plan_anlegen, verschieben, vorhaben_anlegen
from arbeitsplan.models import Planseite
from arbeitsplan.uebersicht import (
    fehlende_kompetenzen,
    gruppen_schluessel,
    jahrgang_kurz,
    jahrgang_ueberschrift,
    uebersicht,
)
from seiten import dienste as seiten_dienste
from seiten.models import Stand


def _vorhaben(plan, nutzer, titel, jahrgaenge, **mehr):
    return vorhaben_anlegen(plan, nutzer, {"titel": titel, "jahrgaenge": jahrgaenge, **mehr})


def _titel(zeilen) -> list[str]:
    return [z.seite.titel for z in zeilen]


@pytest.mark.parametrize(
    "jg,kurz,ueber",
    [
        ({1, 2}, "SEP (1/2)", "Schuleingangsphase (1/2)"),
        ({3, 4}, "3/4", "Jahrgang 3/4"),
        ({4}, "Jg. 4", "Jahrgang 4"),
        ({1, 2, 3, 4}, "1–4", "Jahrgang 1–4"),
        ({2, 3, 4}, "2–4", "Jahrgang 2–4"),
        ({1, 3}, "1/3", "Jahrgang 1/3"),
    ],
)
def test_jahrgang_texte(jg, kurz, ueber):
    assert jahrgang_kurz(jg) == kurz
    assert jahrgang_kurz(sorted(jg, reverse=True)) == kurz
    assert jahrgang_ueberschrift(jg) == ueber


def test_gruppen_schluessel():
    kombis = [[1, 2, 3, 4], [3, 4], [1, 2], [4]]
    assert sorted(kombis, key=gruppen_schluessel) == [[1, 2], [1, 2, 3, 4], [3, 4], [4]]


def test_gruppen_und_rituale(kollegin, arbeitsplan_an):
    _vorhaben(arbeitsplan_an, kollegin, "A", [3, 4])
    _vorhaben(arbeitsplan_an, kollegin, "B", [1, 2])
    _vorhaben(arbeitsplan_an, kollegin, "C", [4])
    _vorhaben(arbeitsplan_an, kollegin, "R", [1, 2], ritual=True, rhythmus="wöchentlich")
    _vorhaben(arbeitsplan_an, kollegin, "B2", [1, 2], kooperation_faecher=["kunst"])

    u = uebersicht(arbeitsplan_an, kollegin)
    assert _titel(u.rituale) == ["R"]
    assert [ueber for ueber, _ in u.gruppen] == [
        "Schuleingangsphase (1/2)",
        "Jahrgang 3/4",
        "Jahrgang 4",
    ]
    assert [_titel(zeilen) for _, zeilen in u.gruppen] == [["B", "B2"], ["A"], ["C"]]
    b2 = u.gruppen[0][1][1]
    assert b2.faecherverbindend == ["KU"]
    assert b2.steckbrief.jahrgaenge == [1, 2]


def test_filter_jahrgang(kollegin, arbeitsplan_an):
    _vorhaben(arbeitsplan_an, kollegin, "A", [3, 4])
    _vorhaben(arbeitsplan_an, kollegin, "B", [1, 2])
    _vorhaben(arbeitsplan_an, kollegin, "C", [4])
    _vorhaben(arbeitsplan_an, kollegin, "R", [1, 2, 3, 4], ritual=True)
    _vorhaben(arbeitsplan_an, kollegin, "R2", [1, 2], ritual=True)

    u = uebersicht(arbeitsplan_an, kollegin, jahrgang=4)
    alle = [t for _, zeilen in u.gruppen for t in _titel(zeilen)]
    assert alle == ["A", "C"]
    assert _titel(u.rituale) == ["R"]


def test_verschieben(client_kollegin, kollegin, arbeitsplan_an):
    erstes = _vorhaben(arbeitsplan_an, kollegin, "Erstes", [1, 2])
    zweites = _vorhaben(arbeitsplan_an, kollegin, "Zweites", [1, 2])
    _vorhaben(arbeitsplan_an, kollegin, "Anderes", [3, 4])
    staende = Stand.objects.count()
    url = reverse("arbeitsplan:verschieben", args=[erstes.pk])

    antwort = client_kollegin.post(url, {"richtung": "runter", "jahrgang": "2"})
    assert antwort.status_code == 302
    assert antwort.url == reverse("arbeitsplan:uebersicht", args=["deutsch"]) + "?jahrgang=2"
    gruppe = uebersicht(arbeitsplan_an, kollegin).gruppen[0][1]
    assert _titel(gruppe) == ["Zweites", "Erstes"]
    assert Stand.objects.count() == staende

    # Am Rand passiert nichts.
    vorher = dict(Planseite.objects.values_list("seite_id", "reihenfolge"))
    client_kollegin.post(url, {"richtung": "runter"})
    verschieben(zweites, "hoch")
    assert dict(Planseite.objects.values_list("seite_id", "reihenfolge")) == vorher

    # Ohne Jahrgang zurück zur ungefilterten Übersicht; nur POST.
    antwort = client_kollegin.post(url, {"richtung": "hoch"})
    assert antwort.url == reverse("arbeitsplan:uebersicht", args=["deutsch"])
    assert _titel(uebersicht(arbeitsplan_an, kollegin).gruppen[0][1]) == ["Erstes", "Zweites"]
    assert client_kollegin.get(url).status_code == 405
    assert client_kollegin.post(url, {"richtung": "quer"}).status_code == 400


def test_verschieben_bei_gleicher_reihenfolge(kollegin, arbeitsplan_an):
    a = _vorhaben(arbeitsplan_an, kollegin, "A", [3])
    b = _vorhaben(arbeitsplan_an, kollegin, "B", [3])
    c = _vorhaben(arbeitsplan_an, kollegin, "C", [3])
    Planseite.objects.filter(seite__in=[a, b, c]).update(reihenfolge=5)
    verschieben(c, "hoch")
    assert _titel(uebersicht(arbeitsplan_an, kollegin).gruppen[0][1]) == ["A", "C", "B"]


def test_verschieben_ueberspringt_papierkorb(kollegin, arbeitsplan_an):
    a = _vorhaben(arbeitsplan_an, kollegin, "A", [3])
    weg = _vorhaben(arbeitsplan_an, kollegin, "Weg", [3])
    _vorhaben(arbeitsplan_an, kollegin, "B", [3])
    seiten_dienste.in_papierkorb(weg, kollegin)
    verschieben(a, "runter")
    assert _titel(uebersicht(arbeitsplan_an, kollegin).gruppen[0][1]) == ["B", "A"]


def test_verschieben_papierkorb_404(client_kollegin, kollegin, arbeitsplan_an):
    weg = _vorhaben(arbeitsplan_an, kollegin, "Weg", [3])
    seiten_dienste.in_papierkorb(weg, kollegin)
    url = reverse("arbeitsplan:verschieben", args=[weg.pk])
    assert client_kollegin.post(url, {"richtung": "hoch"}).status_code == 404


def test_abdeckung(kollegin, arbeitsplan_an):
    assert len(fehlende_kompetenzen(arbeitsplan_an)) == 117
    _vorhaben(arbeitsplan_an, kollegin, "A", [1, 2], schwerpunkt=["SZ1.01D", "XX9.99"])
    fehlend = fehlende_kompetenzen(arbeitsplan_an)
    assert len(fehlend) == 116
    assert "SZ1.01D" not in [f.kompetenz.id for f in fehlend]

    _vorhaben(arbeitsplan_an, kollegin, "B", [1, 2], beruehrt=["SZ1.02D"])
    fehlend = {f.kompetenz.id: f for f in fehlende_kompetenzen(arbeitsplan_an)}
    assert len(fehlend) == 116
    assert fehlend["SZ1.02D"].nur_beruehrt is True
    assert fehlend["SZ1.03S"].nur_beruehrt is False

    _vorhaben(arbeitsplan_an, kollegin, "R", [1, 2], ritual=True, schwerpunkt=["SZ1.02D"])
    assert len(fehlende_kompetenzen(arbeitsplan_an)) == 115

    weg = _vorhaben(
        arbeitsplan_an, kollegin, "Weg", [3, 4], schwerpunkt=["SZ1.03S"], beruehrt=["SZ1.04S"]
    )
    seiten_dienste.in_papierkorb(weg, kollegin)
    fehlend = {f.kompetenz.id: f for f in fehlende_kompetenzen(arbeitsplan_an)}
    assert len(fehlend) == 115
    assert fehlend["SZ1.04S"].nur_beruehrt is False
    # Lehrplan-Reihenfolge
    ids = [f.kompetenz.id for f in fehlende_kompetenzen(arbeitsplan_an)]
    assert ids[:2] == ["SZ1.03S", "SZ1.03K"]

    u = uebersicht(arbeitsplan_an, kollegin)
    titel = _titel(u.rituale) + [t for _, z in u.gruppen for t in _titel(z)]
    assert "Weg" not in titel
    assert u.gruppen and all(ueber != "Jahrgang 3/4" for ueber, _ in u.gruppen)
    assert len(u.fehlend) == 115


def test_aus_anderen_faechern(kollegin, betreuung, arbeitsplan_an):
    kunst, _ = plan_anlegen("kunst", betreuung)
    koop = _vorhaben(
        arbeitsplan_an, kollegin, "Die Idee auf dem Papier", [1, 2],
        kooperation_faecher=["kunst"], schwerpunkt=["SZ1.01D"],
    )  # fmt: skip
    _vorhaben(arbeitsplan_an, kollegin, "Nur Deutsch", [1, 2])
    weg = _vorhaben(arbeitsplan_an, kollegin, "Weg", [1, 2], kooperation_faecher=["kunst"])
    seiten_dienste.in_papierkorb(weg, kollegin)

    u = uebersicht(kunst, kollegin)
    assert u.aus_anderen == [koop]
    assert u.gruppen == [] and u.rituale == []
    assert len(u.fehlend) == len(fehlende_kompetenzen(kunst))
    assert uebersicht(arbeitsplan_an, kollegin).aus_anderen == []


def test_uebersicht_seite(client_kollegin, kollegin, arbeitsplan_an):
    url = reverse("arbeitsplan:uebersicht", args=["deutsch"])
    antwort = client_kollegin.get(url)
    assert antwort.status_code == 200
    inhalt = antwort.content.decode()
    assert reverse("arbeitsplan:kapitel", args=["deutsch", "1"]) in inhalt
    assert reverse("arbeitsplan:kapitel", args=["deutsch", "2.2"]) in inhalt
    assert reverse("arbeitsplan:vorhaben_neu", args=["deutsch"]) in inhalt
    assert '<span class="unsichtbar"> anlegen</span>' in inhalt
    assert "117 Kompetenzerwartungen sind noch in keinem Vorhaben Schwerpunkt" in inhalt
    assert "Leg das erste Unterrichtsvorhaben an." in inhalt

    gut = _vorhaben(arbeitsplan_an, kollegin, "Gut ankommen!", [1, 2], zeitumfang=15, quartal="Q1")
    _vorhaben(
        arbeitsplan_an, kollegin, "Lust auf Lesen!", [1, 2], ritual=True, rhythmus="wöchentlich"
    )
    _vorhaben(arbeitsplan_an, kollegin, "Die Idee", [1, 2], kooperation_faecher=["kunst"])
    weg = _vorhaben(arbeitsplan_an, kollegin, "Weggeworfen", [3, 4])
    seiten_dienste.in_papierkorb(weg, kollegin)

    inhalt = client_kollegin.get(url).content.decode()
    assert "Leg das erste Unterrichtsvorhaben an." not in inhalt
    assert "Rituale" in inhalt and "Lust auf Lesen!" in inhalt and "wöchentlich" in inhalt
    assert "Schuleingangsphase (1/2)" in inhalt
    assert "ca. 15 Std." in inhalt and "Q1" in inhalt
    assert "fächerübergreifend (KU)" in inhalt
    assert reverse("arbeitsplan:vorhaben", args=[gut.pk]) in inhalt
    assert reverse("arbeitsplan:verschieben", args=[gut.pk]) in inhalt
    assert "Weggeworfen" not in inhalt and "Jahrgang 3/4" not in inhalt
    assert "117 Kompetenzerwartungen sind noch in keinem Vorhaben Schwerpunkt" in inhalt

    gefiltert = client_kollegin.get(url, {"jahrgang": "3"}).content.decode()
    assert "Gut ankommen!" not in gefiltert
    assert 'href="?jahrgang=3" aria-current="true"' in gefiltert
    assert client_kollegin.get(url, {"jahrgang": "x"}).status_code == 200


def test_abdeckung_texte(client_kollegin, kollegin, arbeitsplan_an):
    from arbeitsplan import lehrplan

    url = reverse("arbeitsplan:uebersicht", args=["deutsch"])
    _vorhaben(arbeitsplan_an, kollegin, "B", [1, 2], beruehrt=["SZ1.02D"])
    inhalt = client_kollegin.get(url).content.decode()
    assert "nur berührt" in inhalt

    alle = [k.id for k in lehrplan.kompetenzen("deutsch")]
    _vorhaben(arbeitsplan_an, kollegin, "Fast alles", [1, 2, 3, 4], schwerpunkt=alle[1:])
    inhalt = client_kollegin.get(url).content.decode()
    assert "1 Kompetenzerwartung ist noch in keinem Vorhaben Schwerpunkt" in inhalt

    _vorhaben(arbeitsplan_an, kollegin, "Rest", [1], schwerpunkt=alle[:1])
    inhalt = client_kollegin.get(url).content.decode()
    assert "Alle Kompetenzerwartungen sind abgedeckt." in inhalt


def test_rituale_verschieben(client_kollegin, kollegin, arbeitsplan_an):
    erstes = _vorhaben(arbeitsplan_an, kollegin, "Lesezeit", [1, 2], ritual=True)
    zweites = _vorhaben(arbeitsplan_an, kollegin, "Erzählkreis", [1, 2], ritual=True)
    allein = _vorhaben(arbeitsplan_an, kollegin, "Wochenplan", [3, 4], ritual=True)
    uebersicht_url = reverse("arbeitsplan:uebersicht", args=["deutsch"])

    inhalt = client_kollegin.get(uebersicht_url).content.decode()
    leiste = inhalt[inhalt.index('class="karte ap-rituale"') : inhalt.index("</section>")]
    # Pfeile je Ritualgruppe; am Rand gesperrt, ein einzelnes Ritual hat keine.
    assert reverse("arbeitsplan:verschieben", args=[erstes.pk]) in leiste
    assert reverse("arbeitsplan:verschieben", args=[zweites.pk]) in leiste
    assert reverse("arbeitsplan:verschieben", args=[allein.pk]) not in leiste
    assert "„Lesezeit“ nach oben" in leiste and "„Erzählkreis“ nach unten" in leiste
    assert re.search(r'value="hoch" disabled>\s*<svg[^>]*>.*?„Lesezeit“ nach oben', leiste, re.S)
    assert re.search(
        r'value="runter" disabled>\s*<svg[^>]*>.*?„Erzählkreis“ nach unten', leiste, re.S
    )

    antwort = client_kollegin.post(
        reverse("arbeitsplan:verschieben", args=[erstes.pk]), {"richtung": "runter"}
    )
    assert antwort.status_code == 302 and antwort.url == uebersicht_url
    assert _titel(uebersicht(arbeitsplan_an, kollegin).rituale) == [
        "Erzählkreis", "Lesezeit", "Wochenplan",
    ]  # fmt: skip
    inhalt = client_kollegin.get(uebersicht_url).content.decode()
    assert inhalt.index(">Erzählkreis</a>") < inhalt.index(">Lesezeit</a>")


def test_uebersicht_breit(client_kollegin, kollegin, arbeitsplan_an):
    """Neugestaltung: volle Breite, alle Aktionen in einer Knopfreihe über dem Inhalt."""
    _vorhaben(arbeitsplan_an, kollegin, "Gut ankommen!", [1, 2])
    url = reverse("arbeitsplan:uebersicht", args=["deutsch"])
    inhalt = client_kollegin.get(url).content.decode()
    assert "raster--breit" in inhalt and "raster__rand" not in inhalt
    reihe = re.search(
        r'<div class="titelzeile">\s*<h1[^>]*>.*?</h1>\s*'
        r'<div class="knopfreihe ap-plan__knoepfe">(.*?)</div>',
        inhalt,
        re.S,
    )
    assert reihe, "Titelzeile mit Knopfreihe fehlt"
    knoepfe = reihe.group(1)
    assert reverse("arbeitsplan:vorhaben_neu", args=["deutsch"]) in knoepfe
    assert reverse("arbeitsplan:beschliessen", args=["deutsch"]) in knoepfe
    assert reverse("arbeitsplan:drucken", args=["deutsch"]) in knoepfe
    # Die Knopfreihe steht vor Filter und Vorhaben.
    assert reihe.end() < inhalt.index('class="ap-werkzeuge"') < inhalt.index("Gut ankommen!")


def test_liste_breit_mit_titelzeile(client_betreuung, betreuung):
    from kern import zusatz

    zusatz.schalten("arbeitsplaene", True)
    plan_anlegen("deutsch", betreuung)
    inhalt = client_betreuung.get(reverse("arbeitsplan:liste")).content.decode()
    assert "raster--breit" in inhalt and "raster__rand" not in inhalt
    reihe = re.search(
        r'<div class="titelzeile">\s*<h1[^>]*>.*?</h1>\s*<div class="knopfreihe">(.*?)</div>',
        inhalt,
        re.S,
    )
    assert reihe and reverse("arbeitsplan:einrichten") in reihe.group(1)
    assert reverse("arbeitsplan:uebersicht", args=["deutsch"]) in inhalt
