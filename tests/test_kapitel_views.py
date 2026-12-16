"""Kapitel in der Oberfläche: anlegen, ordnen, Navigation „Inhalt“ und Blättern."""

from __future__ import annotations

import re

import pytest
from django.contrib.messages import get_messages
from django.urls import reverse
from django.utils import timezone

from seiten import dienste, kapitel
from seiten.models import Seite


@pytest.fixture
def konzept(kollegin, bereich):
    """H mit Kapitel A (Unterkapitel A1, A2) und B."""
    h = dienste.anlegen(kollegin, "H", "<p>x</p>", bereich=bereich)
    a = kapitel.anlegen(h, kollegin, "A")
    b = kapitel.anlegen(h, kollegin, "B")
    a1 = kapitel.anlegen(a, kollegin, "A1")
    a2 = kapitel.anlegen(a, kollegin, "A2")
    return h, a, b, a1, a2


def _get(client, name, seite):
    return client.get(reverse(name, args=[seite.pk]))


def _ansehen(client, seite) -> str:
    antwort = _get(client, "seiten:ansehen", seite)
    assert antwort.status_code == 200
    return antwort.content.decode()


def _inhalt_abschnitte(html: str) -> list[str]:
    """Die Navigation „Inhalt“ – je Breite eine Kopie."""
    muster = r'<(?:nav|details) class="[^"]*konzept-inhalt.*?</(?:nav|details)>'
    return re.findall(muster, html, re.S)


BLAETTERN = r'<nav class="blaettern" aria-label="Im Konzept blättern">.*?</nav>'


def _blaettern(html: str) -> str:
    """Text der Blätter-Leiste ohne Tags."""
    nav = re.search(BLAETTERN, html, re.S)
    assert nav
    return " ".join(re.sub(r"<[^>]+>", " ", nav.group(0)).split())


def _meldungen(antwort) -> list[str]:
    return [str(m) for m in get_messages(antwort.wsgi_request)]


# --- Anlegen -------------------------------------------------------------------


def test_kapitel_neu_legt_an_und_oeffnet_bearbeiten(client_kollegin, kollegin, bereich):
    h = dienste.anlegen(kollegin, "Medienkonzept", "<p>x</p>", bereich=bereich)
    formular = _get(client_kollegin, "seiten:kapitel_neu", h)
    assert formular.status_code == 200
    assert 'name="titel"' in formular.content.decode()

    antwort = client_kollegin.post(
        reverse("seiten:kapitel_neu", args=[h.pk]), {"titel": "Leseförderung"}
    )
    neu = Seite.objects.get(titel="Leseförderung")
    assert antwort.status_code == 302
    assert antwort.url == reverse("seiten:bearbeiten", args=[neu.pk])
    assert neu.oberseite == h
    assert neu.bereich == bereich


def test_kapitel_neu_ohne_titel_zeigt_fehler(client_kollegin, kollegin):
    h = dienste.anlegen(kollegin, "Medienkonzept", "")
    antwort = client_kollegin.post(reverse("seiten:kapitel_neu", args=[h.pk]), {"titel": " "})
    assert antwort.status_code == 200
    assert "Bitte gib" in antwort.content.decode()
    assert not h.kapitel.exists()


@pytest.mark.parametrize("fall", ["unterkapitel", "protokoll", "geloescht"])
def test_kapitel_neu_abgewiesen(client_kollegin, kollegin, konzept, protokoll_mit_datum, fall):
    if fall == "unterkapitel":
        ziel = konzept[3]
    elif fall == "protokoll":
        ziel = protokoll_mit_datum
    else:
        ziel = dienste.anlegen(kollegin, "Weg", "")
        dienste.in_papierkorb(ziel, kollegin)
    vorher = Seite.objects.count()
    for antwort in (
        _get(client_kollegin, "seiten:kapitel_neu", ziel),
        client_kollegin.post(reverse("seiten:kapitel_neu", args=[ziel.pk]), {"titel": "Neu"}),
    ):
        assert antwort.status_code in (403, 404)
    assert Seite.objects.count() == vorher


def test_kapitel_neu_abgewiesen_an_erweiterungsseite(client_kollegin, kollegin, test_erweiterung):
    plan = dienste.anlegen(kollegin, "Plan", "", schlagworte=["erw"])
    vorher = Seite.objects.count()
    antwort = client_kollegin.post(
        reverse("seiten:kapitel_neu", args=[plan.pk]), {"titel": "Neu"}
    )
    assert antwort.status_code in (403, 404)
    assert Seite.objects.count() == vorher


def test_kapitel_neu_nur_mit_bearbeitungsrecht(client_kollegin, betreuung):
    h = dienste.anlegen(betreuung, "Intern", "", nur_betreuung=True)
    antwort = client_kollegin.post(reverse("seiten:kapitel_neu", args=[h.pk]), {"titel": "Neu"})
    assert antwort.status_code == 404
    assert not h.kapitel.exists()


# --- Navigation „Inhalt“ ---------------------------------------------------------


@pytest.mark.parametrize("gezeigt", [0, 3])  # Hauptseite H, Unterkapitel A1
def test_navigation_auf_hauptseite_und_kapitel(client_kollegin, konzept, gezeigt):
    seite = konzept[gezeigt]
    html = _ansehen(client_kollegin, seite)
    kopien = _inhalt_abschnitte(html)
    assert len(kopien) == 2  # Randspalte (breit) und aufklappbar unter dem Titel (schmal)
    assert 'class="rand-abschnitt konzept-inhalt nur-breit"' in html
    assert re.search(r'<details class="konzept-inhalt nur-schmal">\s*<summary>Inhalt<', html)
    for kopie in kopien:
        assert "Inhalt" in kopie
        for nummer, titel in (("1", "A"), ("1.1", "A1"), ("1.2", "A2"), ("2", "B")):
            assert re.search(
                rf'konzept-inhalt__nummer">{re.escape(nummer)}</span>\s*{titel}\b', kopie
            ), (nummer, titel)
        assert ">H<" in kopie or ">H\n" in kopie or "H</a>" in kopie
        aktuell = re.findall(r'<a [^>]*aria-current="page"[^>]*>', kopie)
        assert len(aktuell) == 1
        assert f'href="{reverse("seiten:ansehen", args=[seite.pk])}"' in aktuell[0]


def test_navigation_ids_eindeutig(client_kollegin, konzept):
    html = _ansehen(client_kollegin, konzept[1])
    ids = re.findall(r'\sid="([^"]+)"', html)
    assert len(ids) == len(set(ids))


def test_keine_navigation_ohne_kapitel(client_kollegin, kollegin):
    s = dienste.anlegen(kollegin, "Einzelseite", "<p>x</p>")
    html = _ansehen(client_kollegin, s)
    assert _inhalt_abschnitte(html) == []
    assert ">Inhalt<" not in html
    assert f'href="{reverse("seiten:kapitel_neu", args=[s.pk])}"' in html
    assert "Kapitel hinzufügen" in html
    assert 'aria-label="Im Konzept blättern"' not in html


def test_kein_hinzufuegen_link_ohne_moeglichkeit(client_kollegin, protokoll_mit_datum):
    html = _ansehen(client_kollegin, protokoll_mit_datum)
    assert "Kapitel hinzufügen" not in html
    assert _inhalt_abschnitte(html) == []


def test_unterkapitel_hat_keinen_hinzufuegen_link(client_kollegin, konzept):
    h, a, b, a1, a2 = konzept
    html = _ansehen(client_kollegin, a1)
    assert "Unterkapitel hinzufügen" not in html
    assert "Kapitel hinzufügen" not in html

    html = _ansehen(client_kollegin, a)
    assert "Unterkapitel hinzufügen" in html
    assert f'href="{reverse("seiten:kapitel_neu", args=[a.pk])}"' in html

    html = _ansehen(client_kollegin, h)
    assert "Kapitel hinzufügen" in html and "Unterkapitel hinzufügen" not in html
    assert f'href="{reverse("seiten:kapitel_neu", args=[h.pk])}"' in html


def test_blaettern(client_kollegin, konzept):
    h, a, b, a1, a2 = konzept
    html = _ansehen(client_kollegin, a1)
    nav = re.search(BLAETTERN, html, re.S)
    assert nav
    teil = nav.group(0)
    assert f'href="{reverse("seiten:ansehen", args=[a.pk])}"' in teil
    assert f'href="{reverse("seiten:ansehen", args=[a2.pk])}"' in teil
    assert _blaettern(html) == "← A A2 →"


def test_blaettern_an_den_enden(client_kollegin, konzept):
    h, a, b, a1, a2 = konzept
    assert _blaettern(_ansehen(client_kollegin, h)) == "A →"
    assert _blaettern(_ansehen(client_kollegin, b)) == "← A2"


def test_geloeschtes_kapitel_nicht_in_navigation(client_kollegin, kollegin, konzept):
    h, a, b, a1, a2 = konzept
    dienste.in_papierkorb(a, kollegin)
    html = _ansehen(client_kollegin, h)
    for kopie in _inhalt_abschnitte(html):
        assert ">A<" not in kopie and "A1" not in kopie and "A2" not in kopie
        assert re.search(r'konzept-inhalt__nummer">1</span>\s*B\b', kopie)
    assert _blaettern(html) == "B →"


# --- Ordnen ----------------------------------------------------------------------


def test_verschieben_post(client_kollegin, konzept):
    h, a, b, a1, a2 = konzept
    url = reverse("seiten:kapitel_verschieben", args=[a.pk])
    antwort = client_kollegin.post(url, {"richtung": "runter"})
    assert antwort.status_code == 302
    assert antwort.url == reverse("seiten:ansehen", args=[h.pk])
    assert [e.seite.titel for e in kapitel.gliederung(h) if e.ebene == 1] == ["B", "A"]
    assert client_kollegin.get(url).status_code == 405


def test_verschieben_kehrt_zur_gezeigten_seite_zurueck(client_kollegin, konzept):
    h, a, b, a1, a2 = konzept
    url = reverse("seiten:kapitel_verschieben", args=[a2.pk])
    antwort = client_kollegin.post(url, {"richtung": "hoch", "zurueck": a1.pk})
    assert antwort.status_code == 302
    assert antwort.url == reverse("seiten:ansehen", args=[a1.pk])
    assert [e.seite.titel for e in kapitel.gliederung(h) if e.ebene == 2] == ["A2", "A1"]


def test_verschieben_fremdes_zurueck_geht_zur_hauptseite(client_kollegin, konzept, kollegin):
    h, a, *_ = konzept
    fremd = dienste.anlegen(kollegin, "Fremd", "<p>x</p>")
    url = reverse("seiten:kapitel_verschieben", args=[a.pk])
    for zurueck in (fremd.pk, "quatsch", 999999):
        antwort = client_kollegin.post(url, {"richtung": "runter", "zurueck": zurueck})
        assert antwort.url == reverse("seiten:ansehen", args=[h.pk])


def test_verschieben_formular_merkt_gezeigte_seite(client_kollegin, konzept):
    h, a, b, a1, a2 = konzept
    html = _ansehen(client_kollegin, a1)
    aktion = reverse("seiten:kapitel_verschieben", args=[b.pk])
    formulare = re.findall(rf'<form [^>]*action="{re.escape(aktion)}".*?</form>', html, re.S)
    assert formulare
    for f in formulare:
        assert f'<input type="hidden" name="zurueck" value="{a1.pk}">' in f


def test_verschieben_unbekannte_richtung(client_kollegin, konzept):
    h, a, *_ = konzept
    antwort = client_kollegin.post(
        reverse("seiten:kapitel_verschieben", args=[a.pk]), {"richtung": "quer"}
    )
    assert antwort.status_code == 400


def test_verschieben_unsichtbar(client_kollegin, betreuung):
    h = dienste.anlegen(betreuung, "Intern", "", nur_betreuung=True)
    k = kapitel.anlegen(h, betreuung, "K")
    antwort = client_kollegin.post(
        reverse("seiten:kapitel_verschieben", args=[k.pk]), {"richtung": "hoch"}
    )
    assert antwort.status_code == 404


def test_ohne_js_bedienbar(client_kollegin, konzept):
    h, a, *_ = konzept
    html = _ansehen(client_kollegin, h)
    aktion = reverse("seiten:kapitel_verschieben", args=[a.pk])
    formulare = re.findall(
        rf'<form [^>]*method="post"[^>]*action="{re.escape(aktion)}"[^>]*>.*?</form>', html, re.S
    )
    assert formulare
    for f in formulare:
        assert 'name="csrfmiddlewaretoken"' in f
        assert re.search(r'<button [^>]*type="submit" name="richtung" value="hoch"', f)
        assert re.search(r'<button [^>]*type="submit" name="richtung" value="runter"', f)
        assert "„A“ nach oben" in f and "„A“ nach unten" in f
    assert re.search(
        rf'<a [^>]*href="{re.escape(reverse("seiten:kapitel_neu", args=[h.pk]))}"[^>]*>'
        r"[^<]*(<svg.*?</svg>)?\s*Kapitel hinzufügen",
        html,
        re.S,
    )


def test_erstes_hoch_und_letztes_runter_gesperrt(client_kollegin, konzept):
    h, a, b, *_ = konzept
    html = _ansehen(client_kollegin, h)
    f_a = re.search(
        rf'<form [^>]*action="{reverse("seiten:kapitel_verschieben", args=[a.pk])}".*?</form>',
        html, re.S,
    ).group(0)  # fmt: skip
    assert 'value="hoch" disabled' in f_a and 'value="runter" disabled' not in f_a
    f_b = re.search(
        rf'<form [^>]*action="{reverse("seiten:kapitel_verschieben", args=[b.pk])}".*?</form>',
        html, re.S,
    ).group(0)  # fmt: skip
    assert 'value="runter" disabled' in f_b and 'value="hoch" disabled' not in f_b


# --- Bearbeiten, Brotkrumen, Löschen, Papierkorb ---------------------------------


def test_kapitel_bearbeiten_ohne_bereich_feld(client_kollegin, konzept, zweiter_bereich, bereich):
    h, a, *_ = konzept
    html = _get(client_kollegin, "seiten:bearbeiten", a).content.decode()
    for feld in ("bereich", "nur_betreuung", "datum"):
        assert f'name="{feld}"' not in html
    assert 'name="titel"' in html

    antwort = client_kollegin.post(
        reverse("seiten:bearbeiten", args=[a.pk]),
        {
            "titel": "A neu",
            "inhalt": "<p>y</p>",
            "schlagworte": "",
            "bereich": zweiter_bereich.pk,  # wird nicht beachtet
            "basis_stand_id": a.aktueller_stand_id,
        },
    )
    assert antwort.status_code == 302
    a.refresh_from_db()
    assert a.titel == "A neu"
    assert a.bereich == bereich
    assert a.datum is None


def test_normale_seite_behaelt_bereich_feld(client_kollegin, kollegin):
    ohne_kapitel = dienste.anlegen(kollegin, "Ohne Kapitel", "<p>x</p>")
    html = _get(client_kollegin, "seiten:bearbeiten", ohne_kapitel).content.decode()
    assert 'name="bereich"' in html and 'name="datum"' in html


def test_brotkrumen_kapitel(client_kollegin, konzept, bereich):
    h, a, b, a1, a2 = konzept
    html = _ansehen(client_kollegin, a1)
    krumen = re.search(r'<nav class="brotkrumen".*?</nav>', html, re.S).group(0)
    assert f'href="{reverse("seiten:bereich", args=[bereich.pk])}"' in krumen
    assert f'href="{reverse("seiten:ansehen", args=[h.pk])}">H</a>' in krumen
    assert f'href="{reverse("seiten:ansehen", args=[a.pk])}">A</a>' in krumen
    assert krumen.index(">H</a>") < krumen.index(">A</a>")
    assert "A1" not in krumen


def test_loeschen_kapitel_fuehrt_zur_oberseite(client_kollegin, konzept):
    h, a, *_ = konzept
    antwort = client_kollegin.post(reverse("seiten:loeschen", args=[a.pk]))
    assert antwort.status_code == 302
    assert antwort.url == reverse("seiten:ansehen", args=[h.pk])


def test_papierkorb_zurueck_gesperrt(client_betreuung, kollegin, konzept):
    h, a, *_ = konzept
    dienste.in_papierkorb(a, kollegin)
    dienste.in_papierkorb(h, kollegin)
    antwort = client_betreuung.post(reverse("verwaltung:papierkorb_zurueck", args=[a.pk]))
    assert antwort.status_code == 302
    assert "Hole zuerst „H“ aus dem Papierkorb." in _meldungen(antwort)
    a.refresh_from_db()
    assert a.geloescht_am is not None


def test_aus_papierkorb_gesperrt_auf_der_seite(client_betreuung, kollegin, konzept):
    h, a, *_ = konzept
    dienste.in_papierkorb(a, kollegin)
    dienste.in_papierkorb(h, kollegin)
    antwort = client_betreuung.post(reverse("seiten:aus_papierkorb", args=[a.pk]))
    assert antwort.status_code == 302
    assert "Hole zuerst „H“ aus dem Papierkorb." in _meldungen(antwort)
    a.refresh_from_db()
    assert a.geloescht_am is not None


# --- Schlussrunde ----------------------------------------------------------------


def test_verschieben_geloeschtes_zurueck_geht_zur_hauptseite(client_kollegin, konzept):
    h, a, b, a1, a2 = konzept
    Seite.objects.filter(pk=a1.pk).update(geloescht_am=timezone.now())
    url = reverse("seiten:kapitel_verschieben", args=[a2.pk])
    antwort = client_kollegin.post(url, {"richtung": "hoch", "zurueck": a1.pk})
    assert antwort.url == reverse("seiten:ansehen", args=[h.pk])


def test_bereichsuebersicht_zeigt_kapitel_nicht_unter_ohne_bereich(client_kollegin, kollegin):
    h = dienste.anlegen(kollegin, "Hauptseite Ohne", "<p>x</p>")
    kapitel.anlegen(h, kollegin, "Kapitel Ohne")
    html = client_kollegin.get(reverse("seiten:bereiche")).content.decode()
    assert "Hauptseite Ohne" in html
    assert "Kapitel Ohne" not in html


def test_hauptseite_mit_kapitel_hat_kein_datumsfeld(client_kollegin, konzept):
    h = konzept[0]
    url = reverse("seiten:bearbeiten", args=[h.pk])
    assert 'name="datum"' not in client_kollegin.get(url).content.decode()
    daten = {"titel": "H", "inhalt": "<p>x</p>", "datum": "2026-01-02"}
    daten["basis_stand_id"] = h.aktueller_stand_id
    antwort = client_kollegin.post(url, daten)
    assert antwort.status_code == 302
    h.refresh_from_db()
    assert h.datum is None
