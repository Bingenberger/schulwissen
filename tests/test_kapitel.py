import pytest

from seiten import dienste, kapitel
from seiten.dienste import aus_papierkorb, in_papierkorb
from seiten.models import Bereich, Seite


@pytest.fixture
def konzept(kollegin, bereich):
    """H mit Kapitel A (Unterkapitel A1, A2) und B."""
    h = dienste.anlegen(kollegin, "H", "<p>x</p>", bereich=bereich)
    a = kapitel.anlegen(h, kollegin, "A")
    b = kapitel.anlegen(h, kollegin, "B")
    a1 = kapitel.anlegen(a, kollegin, "A1")
    a2 = kapitel.anlegen(a, kollegin, "A2")
    return h, a, b, a1, a2


def _liste(h):
    return [(e.nummer, e.seite.titel) for e in kapitel.gliederung(h)]


def test_anlegen_erbt_bereich_und_betreuung(kollegin, bereich):
    h = dienste.anlegen(kollegin, "H", "<p>x</p>", bereich=bereich, nur_betreuung=True)
    k = kapitel.anlegen(h, kollegin, "Kap")
    assert k.bereich == bereich
    assert k.nur_betreuung is True
    assert k.datum is None
    assert k.aktueller_stand_id is not None
    assert k.oberseite == h


def test_gliederung_nummern(konzept):
    h = konzept[0]
    assert _liste(h) == [("1", "A"), ("1.1", "A1"), ("1.2", "A2"), ("2", "B")]
    assert [e.ebene for e in kapitel.gliederung(h)] == [1, 2, 2, 1]


def test_gliederung_hoechstens_zwei_abfragen(konzept, django_assert_max_num_queries):
    with django_assert_max_num_queries(2):
        kapitel.gliederung(konzept[0])


def test_dritte_ebene_abgelehnt(konzept, kollegin):
    with pytest.raises(ValueError):
        kapitel.anlegen(konzept[3], kollegin, "Zu tief")


def test_keine_kapitel_an_protokoll(protokoll_mit_datum):
    assert kapitel.kann_kapitel_bekommen(protokoll_mit_datum) is False


def test_keine_kapitel_an_erweiterungsseite(kollegin, test_erweiterung):
    s = dienste.anlegen(kollegin, "Plan", "", schlagworte=["erw"])
    assert kapitel.kann_kapitel_bekommen(s) is False
    with pytest.raises(ValueError):
        kapitel.anlegen(s, kollegin, "K")


def test_keine_kapitel_an_geloeschter_seite(kollegin):
    s = dienste.anlegen(kollegin, "S", "")
    in_papierkorb(s, kollegin)
    assert kapitel.kann_kapitel_bekommen(s) is False


def test_hauptseite_und_ebene(konzept):
    h, a, b, a1, a2 = konzept
    assert kapitel.hauptseite(a1) == h and kapitel.hauptseite(h) == h
    assert [kapitel.ebene(s) for s in (h, a, a1)] == [0, 1, 2]


def test_nachbarn(konzept):
    h, a, b, a1, a2 = konzept
    assert kapitel.nachbarn(a1) == (a, a2)
    assert kapitel.nachbarn(h) == (None, a)
    assert kapitel.nachbarn(b) == (a2, None)
    assert [s.titel for s in kapitel.lesefolge(h)] == ["H", "A", "A1", "A2", "B"]


def test_verschieben_tauscht_ohne_stand(konzept):
    h, a, b, a1, a2 = konzept
    vorher = b.aktueller_stand_id
    kapitel.verschieben(b, "hoch")
    assert _liste(h) == [("1", "B"), ("2", "A"), ("2.1", "A1"), ("2.2", "A2")]
    b.refresh_from_db()
    assert b.aktueller_stand_id == vorher
    assert b.staende.count() == 1


def test_verschieben_runter(konzept):
    h, a, b, a1, a2 = konzept
    kapitel.verschieben(a1, "runter")
    assert _liste(h) == [("1", "A"), ("1.1", "A2"), ("1.2", "A1"), ("2", "B")]


def test_verschieben_ueberspringt_geloeschte(konzept, kollegin):
    h, a, b, a1, a2 = konzept
    c = kapitel.anlegen(h, kollegin, "C")
    in_papierkorb(b, kollegin)
    kapitel.verschieben(c, "hoch")
    assert _liste(h) == [("1", "C"), ("2", "A"), ("2.1", "A1"), ("2.2", "A2")]


def test_verschieben_am_rand_nichts(konzept):
    h, a, b, a1, a2 = konzept
    vorher = _liste(h)
    kapitel.verschieben(a, "hoch")
    kapitel.verschieben(b, "runter")
    kapitel.verschieben(h, "hoch")
    assert _liste(h) == vorher


def test_hauptseite_aendert_kapitel_mit(konzept, kollegin):
    h = konzept[0]
    anderer = Bereich.objects.get(name="Abläufe", eltern=None)
    dienste.speichern(
        h, kollegin, titel="H", inhalt="<p>x</p>", schlagworte=[], bereich=anderer,
        nur_betreuung=True, basis_stand_id=h.aktueller_stand_id,
    )  # fmt: skip
    nach = list(kapitel.nachfahren(h))
    assert len(nach) == 4
    assert all(k.bereich == anderer and k.nur_betreuung for k in nach)


def test_kapitel_speichern_nimmt_werte_der_hauptseite(konzept, kollegin, bereich):
    h, a = konzept[:2]
    anderer = Bereich.objects.get(name="Abläufe", eltern=None)
    dienste.speichern(
        a, kollegin, titel="A", inhalt="<p>neu</p>", schlagworte=[], bereich=anderer,
        nur_betreuung=True, basis_stand_id=a.aktueller_stand_id,
    )  # fmt: skip
    a.refresh_from_db()
    assert a.bereich == bereich and a.nur_betreuung is False


def test_papierkorb_nimmt_kapitel_mit(konzept, kollegin):
    in_papierkorb(konzept[0], kollegin)
    assert all(Seite.objects.get(pk=s.pk).geloescht_am for s in konzept)
    aus_papierkorb(konzept[0])
    assert not any(Seite.objects.get(pk=s.pk).geloescht_am for s in konzept)


def test_frueher_geloeschtes_bleibt_geloescht(konzept, kollegin):
    h, a, b, a1, a2 = konzept
    in_papierkorb(b, kollegin)
    in_papierkorb(h, kollegin)
    aus_papierkorb(h)
    assert Seite.objects.get(pk=b.pk).geloescht_am is not None
    assert Seite.objects.get(pk=a.pk).geloescht_am is None


def test_kapitel_ohne_oberseite_nicht_zurueck(konzept, kollegin):
    h, a = konzept[:2]
    in_papierkorb(h, kollegin)
    with pytest.raises(kapitel.KapitelGesperrt, match="H"):
        aus_papierkorb(a)


def test_geloeschtes_kapitel_nicht_in_gliederung(konzept, kollegin):
    h, a = konzept[:2]
    in_papierkorb(a, kollegin)
    assert _liste(h) == [("1", "B")]


def test_endgueltig_loeschen_mit_kapiteln(konzept):
    dienste.endgueltig_loeschen(konzept[0])
    assert not Seite.objects.filter(pk__in=[s.pk for s in konzept]).exists()


def test_anlegen_nimmt_betreuung_aus_gesperrter_hauptseite(konzept, kollegin):
    h, a, *_ = konzept
    veraltet = Seite.objects.get(pk=a.pk)
    haupt_alt = veraltet.oberseite  # im Speicher geladen
    assert haupt_alt.nur_betreuung is False
    Seite.objects.filter(pk=h.pk).update(nur_betreuung=True)
    neu = kapitel.anlegen(veraltet, kollegin, "Neu")
    assert neu.nur_betreuung is True
