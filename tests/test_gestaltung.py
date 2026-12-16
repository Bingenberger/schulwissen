"""Gestaltungsgrundlagen: Schrift Nunito, flache Bausteine, Raster mit Randspalte."""

from __future__ import annotations

import re
from datetime import date

import pytest
from django.conf import settings
from django.urls import reverse

from seiten import dienste
from seiten.beschluesse import eintragen
from seiten.models import Gremium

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


# --- Feinschliff aus der Abnahme (Task 7) --------------------------------------


def _regel(selektor: str) -> str:
    """Rumpf der ersten Regel, deren Selektorliste genau mit ``selektor`` beginnt."""
    treffer = re.search(r"(?:^|\n)\s*" + re.escape(selektor) + r"\s*\{([^}]*)\}", CSS)
    assert treffer, selektor
    return treffer.group(1)


def test_nur_breit_ohne_subpixel_fuge():
    assert "max-width: 63.999rem" not in CSS
    assert re.search(r"@media not all and \(min-width: 64rem\) \{\s*\n\s*\.nur-breit", CSS)


def test_kopflinks_normal_aktiver_kraeftig():
    assert "font-weight: 400" in _regel(".kopf__link")
    assert "font-weight: 650" in _regel('.kopf__link[aria-current="page"]')


def test_unterbereiche_in_der_liste_unterstrichen():
    assert "text-decoration: underline" in _regel(".liste-ruhig__neben a")


def test_pflegeknoepfe_ohne_abstand_unten():
    assert "margin-bottom: 0" in _regel(".pflege__knoepfe")


def test_lange_woerter_in_rand_und_listen_getrennt():
    assert "hyphens: auto" in _regel(".raster__rand")
    assert "hyphens: auto" in _regel(".liste-ruhig")


def test_keine_ungenutzten_kachelreihen():
    assert ".kacheln" not in CSS


def test_suchtreffer_titel_bricht_neben_dem_symbol_um(client_kollegin, seite):
    assert "min-width: 0" in _regel(".treffer__titeltext")
    html = client_kollegin.get(reverse("suche:ergebnisse"), {"q": "Elternbrief"}).content.decode()
    assert '<span class="treffer__titeltext">Elternbrief</span>' in html


def test_suchtreffer_siegel_folgt_dem_titel(client_kollegin, kollegin, seite):
    seite.refresh_from_db()
    eintragen(seite, kollegin, gremium=Gremium.objects.first(), datum=date(2026, 12, 3))
    html = client_kollegin.get(reverse("suche:ergebnisse"), {"q": "Elternbrief"}).content.decode()
    titel = html.split('<span class="treffer__titeltext">', 1)[1].split("</a>", 1)[0]
    assert titel.startswith("Elternbrief <span class=\"siegel\">") and "Beschlossen" in titel


def test_arbeitsplan_zeilen_hervorgehoben():
    assert ".ap-zeile:hover, .ap-zeile:focus-within" in CSS


def test_druck_ohne_handy_aktionen():
    """Hochformat ist schmaler als 64rem: Ohne eigene Regel kämen Bearbeiten & Co. aufs Papier."""
    druck = CSS.split("@media print {", 1)[1]
    assert re.search(r"\.nur-schmal \{ display: none !important; \}", druck)


def test_siegel_liste_der_kapitel_kompakt():
    regel = re.search(r"\.siegel-seitdem\s*\{([^}]*)\}", CSS)
    assert regel, "ul.siegel-seitdem braucht eine eigene Regel"
    assert "font-size" in regel.group(1) and "var(--leise)" in regel.group(1)
