"""Erweiterungspunkt im Kern: Seitenerweiterungen hängen sich an Seiten an."""

import datetime

import pytest
from django.urls import reverse

from kern import zusatz
from seiten import beschluesse, dienste, erweiterung
from seiten.formulare import SeitenFormular
from seiten.models import Bereich, Gremium, Seite
from seiten.rechte import sichtbare_seiten
from suche.dienste import suchen

TAG = datetime.date(2026, 11, 2)


def _erw_seite(autor, erw, titel="Farbseite", farbe="rot", **kw):
    """Eine Seite der Testerweiterung; die Farbe steht schon beim ersten Stand fest."""
    return dienste.anlegen(
        autor, titel, "<p>Text</p>", schlagworte=["erw"],
        beim_anlegen=lambda s: erw.farben.__setitem__(s.pk, farbe), **kw,
    )  # fmt: skip


def _speichern(seite, autor, **kw):
    werte = dict(
        titel=seite.titel, inhalt=seite.inhalt, schlagworte=list(seite.schlagworte),
        bereich=seite.bereich, nur_betreuung=seite.nur_betreuung,
        basis_stand_id=seite.aktueller_stand_id,
    )  # fmt: skip
    werte.update(kw)
    return dienste.speichern(seite, autor, **werte)


def test_registrieren_doppelt_und_vorgaben(test_erweiterung):
    with pytest.raises(ValueError):
        erweiterung.registrieren(test_erweiterung)
    assert test_erweiterung in erweiterung.alle()
    leer = erweiterung.Seitenerweiterung()
    assert leer.aktiv() is True and leer.loeschbar(None) is True
    assert leer.schnappschuss(None) is None and leer.suchtext(None) == ("", "")
    assert leer.stand_html(None) == "" and leer.beschluss_zeilen(None, None) == []
    assert leer.umleitung(None, "ansehen") is None and leer.bereich_umleitung(None) is None


def test_stand_speichert_zusatzdaten_und_nur_zusatz_aenderung_gibt_neuen_stand(
    kollegin, test_erweiterung
):
    seite = _erw_seite(kollegin, test_erweiterung)
    assert seite.aktueller_stand.zusatzdaten == {"test": {"farbe": "rot"}}
    erster = seite.aktueller_stand_id

    stand = _speichern(
        seite, kollegin, beim_speichern=lambda s: test_erweiterung.farben.__setitem__(s.pk, "blau")
    )
    assert stand.pk != erster
    assert stand.zusatzdaten == {"test": {"farbe": "blau"}}

    seite.refresh_from_db()
    gleich = _speichern(seite, kollegin)
    assert gleich.pk == stand.pk
    assert seite.staende.count() == 2


def test_normale_seite_hat_leere_zusatzdaten(kollegin, test_erweiterung):
    seite = dienste.anlegen(kollegin, "Normal", "<p>a</p>")
    assert seite.aktueller_stand.zusatzdaten == {}
    assert _speichern(seite, kollegin).pk == seite.aktueller_stand_id


def test_beim_speichern_laeuft_nicht_bei_konflikt(kollegin, test_erweiterung):
    seite = _erw_seite(kollegin, test_erweiterung)
    alt = seite.aktueller_stand_id
    seite.refresh_from_db()
    _speichern(seite, kollegin, inhalt="<p>Neu</p>")
    aufgerufen = []
    with pytest.raises(dienste.Konflikt):
        _speichern(
            seite, kollegin, basis_stand_id=alt,
            beim_speichern=lambda s: aufgerufen.append(s) or test_erweiterung.farben.update(
                {s.pk: "grün"}
            ),
        )  # fmt: skip
    assert aufgerufen == []
    assert test_erweiterung.farben[seite.pk] == "rot"


def test_wiederherstellen_holt_zusatzdaten_zurueck(kollegin, test_erweiterung):
    seite = _erw_seite(kollegin, test_erweiterung)
    alt = seite.aktueller_stand
    _speichern(
        seite, kollegin, beim_speichern=lambda s: test_erweiterung.farben.__setitem__(s.pk, "blau")
    )
    seite.refresh_from_db()
    neu = dienste.wiederherstellen(seite, alt, kollegin)
    assert test_erweiterung.farben[seite.pk] == "rot"
    assert neu.zusatzdaten == {"test": {"farbe": "rot"}}


def test_suchvektor_nimmt_zusatztext(kollegin, test_erweiterung):
    seite = _erw_seite(kollegin, test_erweiterung, farbe="türkis")
    for begriff in ("farbtext", "türkis", "kompetenztext"):
        assert [t.titel for t in suchen(kollegin, begriff)] == [seite.titel], begriff


def test_ausgeschaltet_unsichtbar(client_kollegin, client_betreuung, kollegin, test_erweiterung):
    seite = _erw_seite(kollegin, test_erweiterung, titel="Versteckspiel")
    beschluesse.eintragen(
        seite, kollegin, gremium=Gremium.objects.get(name="Lehrerkonferenz"), datum=TAG
    )
    geloescht = _erw_seite(kollegin, test_erweiterung, titel="Weggelegt")
    dienste.in_papierkorb(geloescht, kollegin)
    normal = dienste.anlegen(kollegin, "Normale Seite", "")
    dienste.in_papierkorb(normal, kollegin)
    assert seite in sichtbare_seiten(kollegin)
    assert "Weggelegt" in client_betreuung.get(reverse("verwaltung:papierkorb")).content.decode()

    test_erweiterung.an = False
    assert seite not in sichtbare_seiten(kollegin)
    for name in ("ansehen", "bearbeiten", "verlauf"):
        assert client_kollegin.get(reverse(f"seiten:{name}", args=[seite.pk])).status_code == 404
    assert "Versteckspiel" not in client_kollegin.get(reverse("kern:startseite")).content.decode()
    assert suchen(kollegin, "farbtext") == []
    html = client_kollegin.get(reverse("seiten:beschluesse")).content.decode()
    assert "Versteckspiel" not in html
    papierkorb = client_betreuung.get(reverse("verwaltung:papierkorb")).content.decode()
    assert "Weggelegt" not in papierkorb and "Normale Seite" in papierkorb
    url = reverse("verwaltung:papierkorb_zurueck", args=[geloescht.pk])
    assert client_betreuung.post(url).status_code == 404

    test_erweiterung.an = True
    assert seite in sichtbare_seiten(kollegin)


def test_umleitung_und_loeschbar(client_kollegin, kollegin, test_erweiterung):
    seite = _erw_seite(kollegin, test_erweiterung)
    for name in ("ansehen", "bearbeiten"):
        antwort = client_kollegin.get(reverse(f"seiten:{name}", args=[seite.pk]))
        assert antwort.status_code == 302 and antwort.url == f"/erw/{seite.pk}/"
    fest = dienste.anlegen(kollegin, "Fest", "")
    assert client_kollegin.post(reverse("seiten:loeschen", args=[fest.pk])).status_code == 403
    fest.refresh_from_db()
    assert fest.geloescht_am is None
    normal = dienste.anlegen(kollegin, "Normal", "")
    assert client_kollegin.get(reverse("seiten:ansehen", args=[normal.pk])).status_code == 200


def test_eigene_bereiche_versteckt(client_kollegin, client_betreuung, test_erweiterung):
    erw = Bereich.objects.create(name="Erw-Bereich")
    Bereich.objects.create(name="Sichtbarer Bereich")

    auswahl = [text for _, text in SeitenFormular().fields["bereich"].choices]
    assert "Erw-Bereich" not in auswahl and "Sichtbarer Bereich" in auswahl
    assert not SeitenFormular({"titel": "x", "bereich": erw.pk}).is_valid()

    html = client_kollegin.get(reverse("seiten:bereiche")).content.decode()
    assert "Erw-Bereich" not in html and "Sichtbarer Bereich" in html
    html = client_betreuung.get(reverse("verwaltung:bereiche")).content.decode()
    assert "Erw-Bereich" not in html and "Sichtbarer Bereich" in html
    for name in ("umbenennen", "verschieben", "loeschen"):
        url = reverse(f"verwaltung:bereich_{name}", args=[erw.pk])
        assert client_betreuung.post(url, {"name": "Neu", "richtung": "hoch"}).status_code == 404
    assert Bereich.objects.filter(pk=erw.pk, name="Erw-Bereich").exists()

    url = reverse("seiten:bereich", args=[erw.pk])
    antwort = client_kollegin.get(url)
    assert antwort.status_code == 302 and antwort.url == "/erw/"
    test_erweiterung.bereich_ziel = None
    assert client_kollegin.get(url).status_code == 404
    test_erweiterung.bereich_ziel = "/erw/"
    test_erweiterung.an = False
    assert client_kollegin.get(url).status_code == 404


def test_beschluesse_uebersicht_mit_zeilen(client_kollegin, kollegin, test_erweiterung):
    lk = Gremium.objects.get(name="Lehrerkonferenz")
    seite = _erw_seite(kollegin, test_erweiterung, titel="Versteckte Einzelseite")
    beschluesse.eintragen(seite, kollegin, gremium=lk, datum=TAG)
    normal = dienste.anlegen(kollegin, "Handyregel", "")
    beschluesse.eintragen(normal, kollegin, gremium=lk, datum=TAG)

    url = reverse("seiten:beschluesse")
    html = client_kollegin.get(url).content.decode()
    assert "Versteckte Einzelseite" not in html
    assert "Erw-Gesamt" in html and 'href="/erw/"' in html
    # Neuere Zeile zuerst: Erw-Gesamt (5.11.) vor Handyregel (2.11.)
    assert html.index("Erw-Gesamt") < html.index("Handyregel")

    html = client_kollegin.get(url, {"gremium": lk.pk}).content.decode()
    assert "Handyregel" in html and "Erw-Gesamt" not in html
    schulkonferenz = Gremium.objects.get(name="Schulkonferenz")
    html = client_kollegin.get(url, {"gremium": schulkonferenz.pk}).content.decode()
    assert "Handyregel" not in html and "Erw-Gesamt" in html

    test_erweiterung.an = False
    html = client_kollegin.get(url).content.decode()
    assert "Erw-Gesamt" not in html and "Handyregel" in html


def test_stand_ansicht_zeigt_stand_html(client_kollegin, kollegin, test_erweiterung):
    seite = _erw_seite(kollegin, test_erweiterung, farbe="<b>rot</b>")
    url = reverse("seiten:stand", args=[seite.pk, seite.aktueller_stand_id])
    html = client_kollegin.get(url).content.decode()
    assert "<p>Farbe: &lt;b&gt;rot&lt;/b&gt;</p>" in html


def test_einrichten_knopf_bei_zusatzfunktion(client_betreuung, test_zusatz):
    zusatz.registrieren(
        zusatz.Zusatzfunktion(
            "mit-einrichtung", "Mit Einrichtung", "…", einrichten_url="zusatz_test"
        )
    )
    try:
        url = reverse("verwaltung:zusatz")
        assert 'href="/zusatz-test/"' not in client_betreuung.get(url).content.decode()
        zusatz.schalten("mit-einrichtung", True)
        html = client_betreuung.get(url).content.decode()
        assert 'href="/zusatz-test/"' in html and "Einrichten" in html
    finally:
        zusatz._abmelden("mit-einrichtung")


def test_seiten_ohne_erweiterung_unveraendert(kollegin, monkeypatch):
    monkeypatch.setattr(erweiterung, "_REGISTER", {})
    assert erweiterung.alle() == []
    seite = dienste.anlegen(kollegin, "Ganz normal", "")
    assert seite in sichtbare_seiten(kollegin)
    assert Seite.objects.get(pk=seite.pk).aktueller_stand.zusatzdaten == {}
