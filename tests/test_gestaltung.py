"""Gestaltungsgrundlagen: Schrift Nunito, flache Bausteine, Raster mit Randspalte."""

from __future__ import annotations

import re

import pytest
from django.conf import settings
from django.urls import reverse

from seiten import dienste

CSS = (settings.BASIS / "dateien" / "pausenhof.css").read_text()


@pytest.fixture
def seite(kollegin):
    return dienste.anlegen(kollegin, "Elternbrief", "<p>Text</p>")


def test_nunito_selbst_ausgeliefert():
    assert "@font-face" in CSS and '"Nunito"' in CSS and "font-display: swap" in CSS
    for name in (
        "nunito-latin-wght-normal.woff2",
        "nunito-latin-ext-wght-normal.woff2",
        "nunito-latin-wght-italic.woff2",
        "OFL.txt",
    ):
        assert (settings.BASIS / "dateien" / "schrift" / name).exists()
    erste_schrift = CSS.split("@font-face", 1)[1].split("}")[0]
    assert "fonts.googleapis" not in CSS and "http" not in erste_schrift


def test_keine_schweren_schriftstaerken():
    assert not re.search(r"font-weight:\s*(700|800|bold)", CSS)


def test_raster_masse():
    for wert in (
        "--breite-gesamt: 77.5rem",
        "--breite-lesen: 47.5rem",
        "--breite-rand: 18.75rem",
        "--linie: #eadccd",
        ".raster__rand",
        ".knopfreihe",
        ".farbpunkt--vanille",
    ):
        assert wert in CSS


def test_druck_blendet_kopf_und_rand_aus():
    druck = CSS.split("@media print", 1)[1]
    assert ".kopf" in druck and ".raster__rand" in druck and "display: none" in druck


@pytest.mark.xfail(strict=True, reason="Task 4")
def test_seite_mit_rand_hat_aside(client_kollegin, seite):
    html = client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk])).content.decode()
    assert 'class="raster"' in html and '<aside class="raster__rand"' in html


def test_breite_form_ohne_aside(client_kollegin):
    html = client_kollegin.get(reverse("suche:ergebnisse") + "?q=x").content.decode()
    assert "raster--breit" in html and "raster__rand" not in html


def test_schrift_wird_vorgeladen(client_kollegin):
    html = client_kollegin.get("/").content.decode()
    assert 'rel="preload"' in html and "nunito-latin-wght-normal.woff2" in html


def _basis(bloecke: str, **werte) -> str:
    from django.template import Context, Template

    return Template('{% extends "basis.html" %}' + bloecke).render(Context(werte))


def test_form_rand_gibt_randspalte_nach_dem_inhalt_aus():
    html = _basis(
        "{% block form %}rand{% endblock %}{% block inhalt %}INHALT {{ form }}{% endblock %}"
        "{% block rand %}RAND{% endblock %}",
        form="Formular der Ansicht",
    )
    assert '<div class="raster">' in html
    assert '<aside class="raster__rand" aria-label="Seitenleiste">' in html
    assert html.index("INHALT") < html.index("raster__rand") < html.index("RAND")
    assert "INHALT Formular der Ansicht" in html  # die Kontextvariable „form“ bleibt unberührt


def test_ohne_form_bleibt_eine_spalte():
    html = _basis("{% block inhalt %}INHALT{% endblock %}{% block rand %}RAND{% endblock %}")
    assert '<div class="raster raster--breit">' in html and "INHALT" in html
    assert "raster__rand" not in html and "RAND" not in html


def test_druck_hebt_das_raster_auch_auf_breitem_papier_auf():
    druck = CSS.split("@media print", 1)[1]
    regel = re.search(r"\.raster:not\(\.raster--breit\)[^{]*\{([^}]*)\}", druck)
    assert regel and "display: block" in regel.group(1)


def test_suchfeld_zeigt_deutlichen_fokusring():
    regel = re.search(r"\.suchfeld:focus-within\s*\{([^}]*)\}", CSS)
    assert regel and re.search(r"outline:\s*3px solid var\(--text\)", regel.group(1))
