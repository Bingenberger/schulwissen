import pytest
from django.urls import reverse

from kern import zusatz
from kern.models import Einstellungen
from kern.zusatz import Kachel, Zusatzfunktion
from suche import dienste as suche


def test_aus_ist_unsichtbar(client_kollegin, kollegin, rf, test_zusatz):
    assert zusatz.ist_an("testfunktion") is False
    assert zusatz.aktive() == []
    assert client_kollegin.get(reverse("zusatz_test")).status_code == 404
    assert suche.suchen(kollegin, "Zauberwort") == []
    anfrage = rf.get("/")
    anfrage.user = kollegin
    from kern.kontext import oberflaeche

    werte = oberflaeche(anfrage)
    assert werte["zusatz_kacheln"] == [] and werte["zusatz_navigation"] == []


def test_an_zeigt_kachel_und_treffer(client_kollegin, kollegin, rf, test_zusatz):
    zusatz.schalten("testfunktion", True)
    assert zusatz.ist_an("testfunktion") is True
    assert [z.schluessel for z in zusatz.aktive()] == ["testfunktion"]
    antwort = client_kollegin.get(reverse("zusatz_test"))
    assert antwort.status_code == 200 and antwort.content == b"Testfunktion"
    (treffer,) = suche.suchen(kollegin, "Zauberwort")
    assert treffer.titel == "Testtreffer"
    from kern.kontext import oberflaeche

    anfrage = rf.get("/")
    anfrage.user = kollegin
    werte = oberflaeche(anfrage)
    assert [k.titel for k in werte["zusatz_kacheln"]] == ["Testkachel"]
    assert werte["zusatz_navigation"] == [("Testseite", "zusatz_test")]
    html = client_kollegin.get(reverse("seiten:bereiche")).content.decode()
    assert 'href="/zusatz-test/"' in html and "Testseite" in html
    zusatz.schalten("testfunktion", False)
    assert client_kollegin.get(reverse("zusatz_test")).status_code == 404
    assert suche.suchen(kollegin, "Zauberwort") == []


@pytest.mark.django_db
def test_schalten_unbekannt_und_sortiert(test_zusatz):
    with pytest.raises(ValueError):
        zusatz.schalten("gibt-es-nicht", True)
    zusatz.schalten("testfunktion", True)
    zusatz.schalten("testfunktion", True)
    assert Einstellungen.laden().zusatzfunktionen == ["testfunktion"]
    zusatz.schalten("testfunktion", False)
    zusatz.schalten("testfunktion", False)
    assert Einstellungen.laden().zusatzfunktionen == []


def test_doppelt_registrieren_und_reihenfolge(test_zusatz):
    with pytest.raises(ValueError):
        zusatz.registrieren(Zusatzfunktion("testfunktion", "x", "y"))
    kachel = Kachel("Z", "x", "mint", "s-info")
    zusatz.registrieren(Zusatzfunktion("zweite", "Zweite", "…", kachel=kachel))
    try:
        assert [z.schluessel for z in zusatz.alle()][-2:] == ["testfunktion", "zweite"]
    finally:
        zusatz._abmelden("zweite")


@pytest.mark.django_db
def test_aktive_ohne_register_ohne_datenbank(django_assert_num_queries, monkeypatch):
    monkeypatch.setattr(zusatz, "_REGISTER", {})
    assert zusatz.alle() == []
    Einstellungen.laden()
    with django_assert_num_queries(0):
        assert zusatz.aktive() == []
        assert zusatz.ist_an("irgendwas") is False


def test_kaputte_suchquelle_stoert_die_suche_nicht(kollegin, caplog):
    from seiten import dienste

    def kaputt(nutzer, begriff, grenze):
        raise RuntimeError("Zusatz kaputt")

    zusatz.registrieren(Zusatzfunktion("kaputt", "Kaputt", "…", suchquelle=kaputt))
    try:
        zusatz.schalten("kaputt", True)
        dienste.anlegen(kollegin, "Zauberwort im Hof", "<p>Pausenregeln</p>")
        treffer = suche.suchen(kollegin, "Zauberwort")
        assert [t.titel for t in treffer] == ["Zauberwort im Hof"]
        assert "Suchquelle" in caplog.text
    finally:
        zusatz._abmelden("kaputt")
