import pytest
from django.core.exceptions import ValidationError

from seiten.bereinigen import html_bereinigen
from seiten.dienste import (
    Konflikt,
    anlegen,
    aus_papierkorb,
    in_papierkorb,
    speichern,
    verwandt_entfernen,
    verwandt_hinzufuegen,
    verwandte,
    wiederherstellen,
)  # fmt: skip
from seiten.models import Bereich, Seite, Vorlage
from seiten.rechte import darf_bearbeiten, sichtbare_seiten


def _speichern(seite, autor, basis, **kw):
    felder = dict(
        titel=seite.titel, inhalt=seite.inhalt, schlagworte=seite.schlagworte,
        bereich=seite.bereich, nur_betreuung=seite.nur_betreuung,
    )  # fmt: skip
    felder.update(kw)
    return speichern(seite, autor, basis_stand_id=basis, **felder)


def test_anlegen_erzeugt_ersten_stand(kollegin):
    s = anlegen(kollegin, "A", "<p>Hallo</p>", schlagworte=["x", "x", " y "])
    assert s.staende.count() == 1
    assert s.aktueller_stand.autor == kollegin
    assert s.schlagworte == ["x", "y"]


def test_speichern_erzeugt_stand_und_verlauf(kollegin):
    s = anlegen(kollegin, "A", "<p>1</p>")
    neu = _speichern(s, kollegin, s.aktueller_stand_id, inhalt="<p>2</p>")
    s.refresh_from_db()
    assert s.staende.count() == 2
    assert s.aktueller_stand == neu and s.inhalt == "<p>2</p>"


def test_speichern_ohne_aenderung_kein_neuer_stand(kollegin):
    s = anlegen(kollegin, "A", "<p>1</p>")
    alt = s.aktueller_stand_id
    nach = _speichern(s, kollegin, alt, nur_betreuung=True)
    s.refresh_from_db()
    assert s.staende.count() == 1 and nach.pk == alt
    assert s.nur_betreuung is True


def test_veraltete_grundlage_gibt_konflikt(kollegin, betreuung):
    s = anlegen(kollegin, "A", "<p>1</p>")
    alt = s.aktueller_stand_id
    _speichern(s, betreuung, alt, inhalt="<p>2</p>")
    with pytest.raises(Konflikt) as e:
        _speichern(s, kollegin, alt, inhalt="<p>3</p>")
    assert "2" in e.value.aktuell.inhalt
    _speichern(s, kollegin, alt, inhalt="<p>3</p>", trotzdem=True)
    s.refresh_from_db()
    assert s.inhalt == "<p>3</p>" and s.staende.count() == 3


def test_wiederherstellen_erzeugt_neuen_stand(kollegin):
    s = anlegen(kollegin, "A", "<p>1</p>")
    erster = s.aktueller_stand
    _speichern(s, kollegin, erster.pk, inhalt="<p>2</p>", titel="B")
    neu = wiederherstellen(s, erster, kollegin)
    s.refresh_from_db()
    assert s.staende.count() == 3
    assert s.inhalt == "<p>1</p>" and s.titel == "A" and s.aktueller_stand == neu


def test_wiederherstellen_lehnt_stand_einer_anderen_seite_ab(kollegin):
    a = anlegen(kollegin, "A", "<p>a</p>")
    b = anlegen(kollegin, "B", "<p>b</p>")
    with pytest.raises(ValueError):
        wiederherstellen(a, b.aktueller_stand, kollegin)
    a.refresh_from_db()
    assert a.titel == "A" and a.staende.count() == 1


@pytest.mark.parametrize(
    "roh",
    [
        '<a href="JaVaScRiPt:alert(1)">x</a>',
        '<a href="java\tscript:alert(1)">x</a>',
        '<a href=" javascript:alert(1)">x</a>',
        '<a href="data:text/html,&lt;script&gt;alert(1)&lt;/script&gt;">x</a>',
        '<a href="vbscript:alert(1)">x</a>',
        '<p onclick="alert(1)">x</p>',
    ],
)
def test_html_bereinigen_entfernt_gefaehrliches(roh):
    sauber = html_bereinigen(roh)
    assert "x" in sauber
    klein = sauber.lower()
    for verboten in ("alert", "script", "data:", "onclick", "href"):
        assert verboten not in klein, sauber


def test_word_html_wird_bereinigt(kollegin):
    roh = (
        '<p style="mso-x:1">Hi<o:p></o:p><script>x</script><a href="javascript:alert(1)">l</a></p>'
    )
    sauber = html_bereinigen(roh)
    assert "script" not in sauber and "javascript" not in sauber and "style" not in sauber
    assert "Hi" in sauber
    s = anlegen(kollegin, "W", roh)
    assert "script" not in s.inhalt and "Hi" in s.inhalt
    assert 'rel="noopener"' in html_bereinigen('<a href="https://a.de">x</a>')


def test_nur_betreuung_unsichtbar_fuer_kollegium(kollegin, betreuung):
    offen = anlegen(kollegin, "Offen", "")
    intern = anlegen(betreuung, "Intern", "", nur_betreuung=True)
    assert set(sichtbare_seiten(kollegin)) == {offen}
    assert set(sichtbare_seiten(betreuung)) == {offen, intern}
    assert darf_bearbeiten(kollegin, offen) and not darf_bearbeiten(kollegin, intern)
    assert darf_bearbeiten(betreuung, intern)


def test_papierkorb_versteckt_und_stellt_wieder_her(kollegin):
    a = anlegen(kollegin, "A", "")
    b = anlegen(kollegin, "B", f'<p><a href="/seiten/{a.pk}/">A</a></p>')
    in_papierkorb(a, kollegin)
    assert a not in sichtbare_seiten(kollegin) and verwandte(b, kollegin) == []
    assert not darf_bearbeiten(kollegin, a)
    a.refresh_from_db()
    assert not darf_bearbeiten(kollegin, a)
    aus_papierkorb(a)
    assert a in sichtbare_seiten(kollegin) and verwandte(b, kollegin) == [a]
    assert darf_bearbeiten(kollegin, a)


def test_darf_bearbeiten_nicht_ohne_anmeldung(kollegin):
    assert not darf_bearbeiten(None, anlegen(kollegin, "A", ""))


def test_verweise_aus_links(kollegin):
    a = anlegen(kollegin, "A", "")
    b = anlegen(
        kollegin, "B", f'<p><a href="/seiten/{a.pk}/">A</a> <a href="/seiten/99999/">x</a></p>'
    )
    assert verwandte(b, kollegin) == [a] and verwandte(a, kollegin) == [b]
    _speichern(b, kollegin, b.aktueller_stand_id, inhalt="<p>kein Link</p>")
    assert verwandte(a, kollegin) == []


def test_verweis_auf_sich_selbst_ignoriert(kollegin):
    s = anlegen(kollegin, "A", "")
    _speichern(s, kollegin, s.aktueller_stand_id, inhalt=f'<a href="/seiten/{s.pk}/x">s</a>')
    assert s.verweise_ausgehend.count() == 0


def test_suchvektor_gepflegt(kollegin):
    s = anlegen(
        kollegin,
        "Schulfest",
        "<p>Wir feiern <strong>Laternenumzug</strong></p>",
        schlagworte=["Herbst"],
    )
    assert Seite.objects.filter(pk=s.pk, suchvektor__isnull=False).exists()
    from django.contrib.postgres.search import SearchQuery

    def treffer(q):
        return Seite.objects.filter(suchvektor=SearchQuery(q, config="german")).exists()

    assert treffer("Schulfeste") and treffer("Laternenumzug") and treffer("Herbst")
    assert not treffer("strong")
    _speichern(s, kollegin, s.aktueller_stand_id, titel="Sommerfest")
    assert treffer("Sommerfest") and not treffer("Schulfest")


def test_bereich_hoechstens_eine_unterebene(db):
    a = Bereich.objects.create(name="Oben")
    b = Bereich.objects.create(name="Mitte", eltern=a)
    c = Bereich(name="Unten", eltern=b)
    with pytest.raises(ValidationError):
        c.clean()
    a.eltern = Bereich.objects.create(name="Wurzel")
    with pytest.raises(ValidationError):
        a.clean()


def test_startwerte_vorhanden(db):
    assert Vorlage.objects.filter(name="Ablauf").exists()
    assert Bereich.objects.filter(name="Beschlüsse & Protokolle").exists()
    assert "<h2>Ziele</h2><p></p>" in Vorlage.objects.get(name="Konzept").inhalt


def test_verwandt_von_hand_ueberlebt_speichern(kollegin):
    a = anlegen(kollegin, "A", "")
    b = anlegen(kollegin, "B", "")
    with pytest.raises(ValueError):
        verwandt_hinzufuegen(a, a)
    verwandt_hinzufuegen(a, b)
    _speichern(a, kollegin, a.aktueller_stand_id, inhalt="<p>ohne Link</p>")
    assert verwandte(a, kollegin) == [b] and verwandte(b, kollegin) == [a]
    verwandt_entfernen(a, b.pk)
    assert verwandte(a, kollegin) == []
