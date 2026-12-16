"""Das ganze Konzept drucken: Hauptseite mit allen Kapiteln auf einer Seite."""

from __future__ import annotations

import datetime
import re

import pytest
from django.conf import settings
from django.urls import reverse

from seiten import beschluesse, dienste, kapitel
from seiten.models import Gremium

CSS = (settings.BASIS / "dateien" / "pausenhof.css").read_text()


def _text(seite, autor, text):
    dienste.speichern(
        seite, autor, titel=seite.titel, inhalt=text, schlagworte=[], bereich=seite.bereich,
        nur_betreuung=seite.nur_betreuung, basis_stand_id=seite.aktueller_stand_id,
    )  # fmt: skip
    seite.refresh_from_db()


@pytest.fixture
def konzept(kollegin, bereich):
    """H mit Kapitel A (Unterkapitel A1) und B, jedes mit eigenem Text."""
    h = dienste.anlegen(kollegin, "H", "<p>Text von H</p>", bereich=bereich)
    a = kapitel.anlegen(h, kollegin, "A")
    b = kapitel.anlegen(h, kollegin, "B")
    a1 = kapitel.anlegen(a, kollegin, "A1")
    for s in (a, b, a1):
        _text(s, kollegin, f"<p>Text von {s.titel}</p>")
    return h, a, b, a1


def _druck(client, seite):
    return client.get(reverse("seiten:konzept_drucken", args=[seite.pk]))


def _ohne_tags(html: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def test_druck_reihenfolge(client_kollegin, konzept):
    h, *_ = konzept
    antwort = _druck(client_kollegin, h)
    assert antwort.status_code == 200
    html = antwort.content.decode()
    assert re.search(r"<h1[^>]*>\s*H\s*</h1>", html)
    assert re.search(r"<h2[^>]*>\s*1 A\s*</h2>", html)
    assert re.search(r"<h3[^>]*>\s*1\.1 A1\s*</h3>", html)
    assert re.search(r"<h2[^>]*>\s*2 B\s*</h2>", html)
    text = _ohne_tags(html.split('konzept-druck__inhalt">', 1)[1])
    folge = ["H", "Text von H", "1 A", "Text von A", "1.1 A1", "Text von A1", "2 B", "Text von B"]
    stellen = [text.index(t) for t in folge]
    assert stellen == sorted(stellen)


def test_druck_ohne_geloeschte(client_kollegin, konzept, kollegin):
    h, a, b, a1 = konzept
    dienste.in_papierkorb(b, kollegin)
    html = _druck(client_kollegin, h).content.decode()
    assert "Text von B" not in html
    assert not re.search(r"<h2[^>]*>\s*\d B\s*</h2>", html)
    assert "Text von A1" in html


def test_druck_kapitel_leitet_um(client_kollegin, konzept):
    h, a, b, a1 = konzept
    for s in (a, a1):
        antwort = _druck(client_kollegin, s)
        assert antwort.status_code == 302
        assert antwort.url == reverse("seiten:konzept_drucken", args=[h.pk])


def test_druck_ohne_kapitel_404(client_kollegin, kollegin):
    s = dienste.anlegen(kollegin, "Einzeln", "<p>x</p>")
    assert _druck(client_kollegin, s).status_code == 404


def test_druck_geloeschte_hauptseite_404(client_kollegin, konzept, kollegin):
    h, *_ = konzept
    dienste.in_papierkorb(h, kollegin)
    assert _druck(client_kollegin, h).status_code == 404


def test_druck_betreuung_verborgen(client_kollegin, client_betreuung, betreuung):
    h = dienste.anlegen(betreuung, "Intern", "<p>x</p>", nur_betreuung=True)
    k = kapitel.anlegen(h, betreuung, "Geheimkapitel")
    assert _druck(client_kollegin, h).status_code == 404
    assert _druck(client_kollegin, k).status_code == 404
    antwort = _druck(client_betreuung, h)
    assert antwort.status_code == 200 and "Geheimkapitel" in antwort.content.decode()


def test_druck_link(client_kollegin, konzept, kollegin):
    h, a, *_ = konzept
    ziel = reverse("seiten:konzept_drucken", args=[h.pk])
    for s in (h, a):
        html = client_kollegin.get(reverse("seiten:ansehen", args=[s.pk])).content.decode()
        muster = rf'href="{re.escape(ziel)}"[^>]*>[^<]*(<svg.*?</svg>)?\s*Ganzes Konzept drucken'
        assert re.search(muster, html, re.S)
    einzeln = dienste.anlegen(kollegin, "Einzeln", "<p>x</p>")
    html = client_kollegin.get(reverse("seiten:ansehen", args=[einzeln.pk])).content.decode()
    assert "Ganzes Konzept drucken" not in html


def test_druck_zeigt_siegel(client_kollegin, konzept, kollegin):
    h, a, *_ = konzept
    gremium = Gremium.objects.get(name="Lehrerkonferenz")
    beschluesse.eintragen(h, kollegin, gremium=gremium, datum=datetime.date(2026, 11, 2))
    html = _druck(client_kollegin, h).content.decode()
    kopf = html.split('konzept-druck__inhalt">', 1)[1].split("1 A", 1)[0]
    assert "Beschlossen · Lehrerkonferenz 2.11.2026" in _ohne_tags(kopf)


def test_druck_umbruch_vor_kapiteln():
    druck = CSS.split("@media print {", 1)[1]
    assert re.search(r"\.konzept-druck__kapitel\s*\{[^}]*break-before: page", druck)
