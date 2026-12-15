import datetime
import re

import pytest
from django.db.models import ProtectedError
from django.urls import reverse

from seiten import beschluesse
from seiten.dienste import anlegen, in_papierkorb, speichern
from seiten.models import Beschluss, Gremium

TAG = datetime.date(2026, 11, 2)


def _gremium(name="Lehrerkonferenz"):
    return Gremium.objects.get(name=name)


def _aendern(seite, autor, text):
    speichern(
        seite, autor, titel=seite.titel, inhalt=text, schlagworte=[], bereich=None,
        nur_betreuung=seite.nur_betreuung, basis_stand_id=seite.aktueller_stand_id,
    )  # fmt: skip
    seite.refresh_from_db()


def test_startwerte_gremien(db):
    assert Gremium.objects.count() == 10
    assert _gremium("Fachkonferenz Religion")


def test_beschluss_haengt_am_aktuellen_stand(kollegin):
    s = anlegen(kollegin, "Handyregel", "<p>a</p>")
    b = beschluesse.eintragen(s, kollegin, gremium=_gremium(), datum=TAG)
    assert b.stand_id == s.aktueller_stand_id
    assert b.eingetragen_von == kollegin


def test_aenderung_nach_beschluss_markiert(kollegin):
    s = anlegen(kollegin, "Handyregel", "<p>a</p>")
    beschluesse.eintragen(s, kollegin, gremium=_gremium(), datum=TAG)
    assert beschluesse.stand_fuer(s).seitdem_geaendert is False
    _aendern(s, kollegin, "<p>b</p>")
    assert beschluesse.stand_fuer(s).seitdem_geaendert is True


def test_neuer_beschluss_setzt_zurueck(kollegin):
    s = anlegen(kollegin, "Handyregel", "<p>a</p>")
    beschluesse.eintragen(s, kollegin, gremium=_gremium(), datum=TAG)
    _aendern(s, kollegin, "<p>b</p>")
    neu = beschluesse.eintragen(
        s, kollegin, gremium=_gremium("Schulkonferenz"), datum=datetime.date(2026, 11, 9)
    )
    stand = beschluesse.stand_fuer(s)
    assert stand.beschluss == neu
    assert stand.seitdem_geaendert is False


def test_stand_fuer_ohne_beschluss(kollegin):
    assert beschluesse.stand_fuer(anlegen(kollegin, "X", "")) is None


def test_siegeltext(client_kollegin, kollegin):
    s = anlegen(kollegin, "Handyregel", "<p>a</p>")
    beschluesse.eintragen(s, kollegin, gremium=_gremium(), datum=TAG)
    html = client_kollegin.get(reverse("seiten:ansehen", args=[s.pk])).content.decode()
    assert "Beschlossen · Lehrerkonferenz 2.11.2026" in html
    assert "seit dem Beschluss geändert" not in html
    erster = s.aktueller_stand_id
    _aendern(s, kollegin, "<p>b</p>")
    html = client_kollegin.get(reverse("seiten:ansehen", args=[s.pk])).content.decode()
    assert "seit dem Beschluss geändert" in html
    assert reverse("seiten:stand", args=[s.pk, erster]) in html


def test_nicht_beschlossene_seite_voll_sichtbar(client_kollegin, kollegin):
    s = anlegen(kollegin, "Entwurf", "<p>Text</p>")
    html = client_kollegin.get(reverse("seiten:ansehen", args=[s.pk])).content.decode()
    assert "Text" in html
    assert "Beschlossen" not in html
    assert "Beschluss eintragen" in html


def test_eintragen_per_formular(client_kollegin, kollegin):
    s = anlegen(kollegin, "Handyregel", "<p>a</p>")
    antwort = client_kollegin.post(
        reverse("seiten:beschluss_eintragen", args=[s.pk]),
        {"gremium": _gremium().pk, "datum": "2026-11-02", "protokoll_link": "https://x.example/p"},
    )
    assert antwort.status_code == 302
    b = Beschluss.objects.get()
    assert (b.seite, b.datum, b.protokoll_link) == (s, TAG, "https://x.example/p")


def test_formular_ohne_gremium_zeigt_fehler(client_kollegin, kollegin):
    s = anlegen(kollegin, "Handyregel", "")
    antwort = client_kollegin.post(
        reverse("seiten:beschluss_eintragen", args=[s.pk]), {"datum": "2026-11-02"}
    )
    assert antwort.status_code == 200
    assert "Bitte wähle das Gremium aus." in antwort.content.decode()
    assert not Beschluss.objects.exists()


def test_papierkorb_seite_nicht_eintragbar(client_kollegin, kollegin):
    s = anlegen(kollegin, "Weg", "")
    in_papierkorb(s, kollegin)
    url = reverse("seiten:beschluss_eintragen", args=[s.pk])
    assert client_kollegin.get(url).status_code == 404


def test_betreuungsseite_fuer_kollegium_nicht_eintragbar(client_kollegin, kollegin):
    s = anlegen(kollegin, "Intern", "", nur_betreuung=True)
    assert (
        client_kollegin.get(reverse("seiten:beschluss_eintragen", args=[s.pk])).status_code == 404
    )


def test_protokollseite_nur_sichtbare_angebot(client_kollegin, kollegin):
    sichtbar = anlegen(kollegin, "Protokoll Nov", "")
    intern = anlegen(kollegin, "Interne Notiz", "", nur_betreuung=True)
    s = anlegen(kollegin, "Handyregel", "")
    html = client_kollegin.get(reverse("seiten:beschluss_eintragen", args=[s.pk])).content.decode()
    assert "Protokoll Nov" in html
    assert "Interne Notiz" not in html
    antwort = client_kollegin.post(
        reverse("seiten:beschluss_eintragen", args=[s.pk]),
        {"gremium": _gremium().pk, "datum": "2026-11-02", "protokoll_seite": intern.pk},
    )
    assert antwort.status_code == 200
    assert not Beschluss.objects.exists()
    assert sichtbar


def test_uebersicht_filtert_nach_gremium(client_kollegin, kollegin):
    a = anlegen(kollegin, "Handyregel", "")
    b = anlegen(kollegin, "Hofordnung", "")
    beschluesse.eintragen(a, kollegin, gremium=_gremium(), datum=TAG)
    beschluesse.eintragen(b, kollegin, gremium=_gremium("Schulkonferenz"), datum=TAG)
    url = reverse("seiten:beschluesse")
    html = client_kollegin.get(url).content.decode()
    assert "Handyregel" in html and "Hofordnung" in html
    html = client_kollegin.get(url, {"gremium": _gremium("Schulkonferenz").pk}).content.decode()
    assert "Hofordnung" in html and "Handyregel" not in html


def test_uebersicht_zeigt_nur_sichtbare_seiten(client_kollegin, kollegin):
    intern = anlegen(kollegin, "Geheim", "", nur_betreuung=True)
    weg = anlegen(kollegin, "Gelöscht", "")
    beschluesse.eintragen(intern, kollegin, gremium=_gremium(), datum=TAG)
    beschluesse.eintragen(weg, kollegin, gremium=_gremium(), datum=TAG)
    in_papierkorb(weg, kollegin)
    html = client_kollegin.get(reverse("seiten:beschluesse")).content.decode()
    assert "Geheim" not in html and "Gelöscht" not in html
    assert "Noch keine Beschlüsse" in html


def test_gremium_in_benutzung_nicht_loeschbar(kollegin):
    s = anlegen(kollegin, "X", "")
    g = _gremium()
    beschluesse.eintragen(s, kollegin, gremium=g, datum=TAG)
    with pytest.raises(ProtectedError):
        g.delete()


def test_endgueltig_loeschen_mit_beschluss(kollegin):
    from seiten.dienste import endgueltig_loeschen
    from seiten.models import Seite, Stand

    s = anlegen(kollegin, "Handyregel", "<p>a</p>")
    beschluesse.eintragen(s, kollegin, gremium=_gremium(), datum=TAG)
    _aendern(s, kollegin, "<p>b</p>")
    in_papierkorb(s, kollegin)
    endgueltig_loeschen(s)
    assert not Seite.objects.filter(pk=s.pk).exists()
    assert not Beschluss.objects.exists()
    assert not Stand.objects.filter(seite_id=s.pk).exists()


def test_beschluss_schuetzt_stand_weiter(kollegin):
    s = anlegen(kollegin, "Handyregel", "<p>a</p>")
    b = beschluesse.eintragen(s, kollegin, gremium=_gremium(), datum=TAG)
    with pytest.raises(ProtectedError):
        b.stand.delete()


def test_zeilen_fuer_absteigend_sichtbar_und_gefiltert(kollegin, betreuung):
    alt = anlegen(kollegin, "Alt", "")
    neu = anlegen(kollegin, "Neu", "")
    intern = anlegen(betreuung, "Intern", "", nur_betreuung=True)
    beschluesse.eintragen(alt, kollegin, gremium=_gremium(), datum=TAG)
    schulkonferenz = _gremium("Schulkonferenz")
    beschluesse.eintragen(neu, kollegin, gremium=schulkonferenz, datum=TAG.replace(day=20))
    beschluesse.eintragen(intern, betreuung, gremium=_gremium(), datum=TAG.replace(day=25))
    assert [z.titel for z in beschluesse.zeilen_fuer(kollegin)] == ["Neu", "Alt"]
    assert [z.titel for z in beschluesse.zeilen_fuer(betreuung)] == ["Intern", "Neu", "Alt"]
    gefiltert = beschluesse.zeilen_fuer(kollegin, _gremium("Schulkonferenz"))
    assert [z.titel for z in gefiltert] == ["Neu"]


def test_beschluesse_filter_im_rand(client_kollegin, kollegin):
    a = anlegen(kollegin, "Handyregel", "")
    beschluesse.eintragen(a, kollegin, gremium=_gremium(), datum=TAG)
    url = reverse("seiten:beschluesse")
    html = client_kollegin.get(url).content.decode()
    haupt, rand = html.split('<aside class="raster__rand"', 1)
    formular = re.search(r'<form[^>]*method="get"[^>]*>.*?</form>', rand, re.S)
    assert formular and 'name="gremium"' in formular.group(0)
    assert "Handyregel" in haupt and "Handyregel" not in rand
    assert "onchange" not in html  # keine Inline-Skripte
    # Ohne JavaScript: Knopf „Anzeigen“ schickt per GET ab.
    assert re.search(r'<button[^>]*type="submit"[^>]*>Anzeigen</button>', formular.group(0))
    gefiltert = client_kollegin.get(url, {"gremium": _gremium("Schulkonferenz").pk})
    assert "Handyregel" not in gefiltert.content.decode().split('<aside class="raster__rand"')[0]
