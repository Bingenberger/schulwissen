"""Gruppierte Suche: Seiten, Seitenerweiterungen, Anhänge, Nextcloud; Wortanfänge."""

from __future__ import annotations

import pytest
from django.contrib.postgres.search import SearchVector
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import Value

from arbeitsplan.dienste import vorhaben_anlegen
from kern import zusatz
from nextcloud.models import NextcloudDatei
from seiten import anhaenge, dienste
from suche import dienste as suche
from suche.dienste import Treffer


@pytest.fixture(autouse=True)
def medien(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def _txt(name: str, text: str) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, text.encode(), content_type="text/plain")


def _datei(ordner, pfad: str, text: str) -> NextcloudDatei:
    d = NextcloudDatei.objects.create(
        ordner=ordner, pfad=pfad, name=pfad.rsplit("/", 1)[-1], suchtext=text
    )
    NextcloudDatei.objects.filter(pk=d.pk).update(
        suchvektor=SearchVector(Value(d.name), weight="A", config="german")
        + SearchVector(Value(text), weight="C", config="german")
    )
    return d


def _vorhaben(plan, nutzer):
    return vorhaben_anlegen(
        plan,
        nutzer,
        {
            "titel": "Lust auf Lesen!",
            "jahrgaenge": [1, 2],
            "zugaenge": "<p>Wir erzählen mit dem Kamishibai.</p>",
        },
    )


def _t(gruppe: str, titel: str) -> Treffer:
    return Treffer("seite", titel, "", f"/{titel}/", gruppe=gruppe)


def test_treffer_tragen_gruppe(kollegin, suchordner, nc_zugang):
    dienste.anlegen(kollegin, "Zirkusprojekt", "<p>Ablauf</p>")
    seite = dienste.anlegen(kollegin, "Elternbrief", "<p>Nur kurz.</p>")
    anhaenge.hochladen(seite, kollegin, _txt("liste.txt", "Zirkusprojekt Packliste"))
    datei = _datei(suchordner, "Kollegium/Zirkus.txt", "Zirkusprojekt Ablauf")
    treffer = suche.suchen(kollegin, "Zirkusprojekt")
    assert [(t.art, t.gruppe) for t in treffer] == [
        ("seite", "seiten"),
        ("anhang", "anhaenge"),
        ("datei", "nextcloud"),
    ]
    assert treffer[2].datei_id == datei.pk
    assert treffer[0].datei_id is None


def test_gruppieren_reihenfolge_und_kuerzung(arbeitsplan_an):
    eingabe = [
        _t("nextcloud", "n1"),
        _t("anhaenge", "a1"),
        _t("arbeitsplan", "p1"),
        _t("seiten", "s1"),
        _t("seiten", "s2"),
        _t("arbeitsplan", "p2"),
        _t("seiten", "s3"),
    ]
    gruppen = suche.gruppieren(eingabe, je_gruppe=2)
    assert [g.schluessel for g in gruppen] == ["seiten", "arbeitsplan", "anhaenge", "nextcloud"]
    assert [g.titel for g in gruppen] == [
        "Seiten",
        "Arbeitspläne",
        "In angehängten Dateien",
        "Nextcloud",
    ]
    seiten = gruppen[0]
    assert [t.titel for t in seiten.treffer] == ["s1", "s2"]
    assert seiten.anzahl == 3 and seiten.mehr is True
    assert gruppen[1].anzahl == 2 and gruppen[1].mehr is False
    alle = suche.gruppieren(eingabe, je_gruppe=None)
    assert len(alle[0].treffer) == 3 and alle[0].mehr is False


def test_leere_gruppen_entfallen(db):
    gruppen = suche.gruppieren([_t("nextcloud", "n1"), _t("", "ohne")], je_gruppe=10)
    assert [g.schluessel for g in gruppen] == ["seiten", "nextcloud"]
    assert suche.gruppieren([], je_gruppe=10) == []


def test_arbeitsplan_vorhaben_in_eigener_gruppe(kollegin, arbeitsplan_an):
    seite = _vorhaben(arbeitsplan_an, kollegin)
    dienste.anlegen(kollegin, "Erzähltheater", "<p>Das Kamishibai steht im Regal.</p>")
    gruppen = suche.suchen_gruppiert(kollegin, "Kamishibai")
    assert [(g.schluessel, g.titel) for g in gruppen] == [
        ("seiten", "Seiten"),
        ("arbeitsplan", "Arbeitspläne"),
    ]
    assert [t.titel for t in gruppen[1].treffer] == [seite.titel]
    assert [t.gruppe for t in suche.suchen(kollegin, "Kamishibai")] == ["seiten", "arbeitsplan"]


def test_arbeitsplaene_aus_keine_gruppe(kollegin, arbeitsplan_an):
    _vorhaben(arbeitsplan_an, kollegin)
    zusatz.schalten("arbeitsplaene", False)
    assert suche.suchen_gruppiert(kollegin, "Kamishibai") == []
    assert suche.gruppieren([_t("arbeitsplan", "p1")], je_gruppe=10)[0].schluessel == "seiten"


def test_gruppe_verdraengt_keine_andere(kollegin, suchordner, nc_zugang):
    for i in range(40):
        dienste.anlegen(kollegin, f"Zirkus {i:02}", "<p>Zirkus in der Turnhalle</p>")
    _datei(suchordner, "Kollegium/Zirkus.txt", "Zirkus Ablauf")
    gruppen = {g.schluessel: g for g in suche.suchen_gruppiert(kollegin, "Zirkus")}
    assert set(gruppen) == {"seiten", "nextcloud"}
    assert gruppen["seiten"].anzahl == 40
    assert len(gruppen["seiten"].treffer) == 10
    assert gruppen["seiten"].mehr is True
    assert gruppen["nextcloud"].anzahl == 1


def test_nur_eine_gruppe_ungekuerzt(kollegin, suchordner, nc_zugang):
    for i in range(40):
        dienste.anlegen(kollegin, f"Zirkus {i:02}", "<p>Zirkus in der Turnhalle</p>")
    _datei(suchordner, "Kollegium/Zirkus.txt", "Zirkus Ablauf")
    (gruppe,) = suche.suchen_gruppiert(kollegin, "Zirkus", gruppe="seiten")
    assert gruppe.schluessel == "seiten"
    assert len(gruppe.treffer) == 40 and gruppe.anzahl == 40 and gruppe.mehr is False
    (nc,) = suche.suchen_gruppiert(kollegin, "Zirkus", gruppe="nextcloud")
    assert nc.schluessel == "nextcloud" and nc.anzahl == 1


def test_wortanfang_findet_auch_volle_suche(kollegin):
    dienste.anlegen(kollegin, "Erzählen", "<p>Wir spielen Kamishibaitheater.</p>")
    (t,) = suche.suchen(kollegin, "Kamishibai")
    assert t.titel == "Erzählen"
    assert t.art == "seite"
    assert t.gruppe == "seiten"


def test_exakter_treffer_vor_wortanfang(kollegin):
    dienste.anlegen(kollegin, "B Tagebuch", "<p>Unser Lesetagebuch</p>")
    dienste.anlegen(kollegin, "A Lesen", "<p>Text</p>")
    dienste.anlegen(kollegin, "C Ohne", "<p>Rechnen</p>")
    assert [t.titel for t in suche.suchen(kollegin, "Lesen")] == ["A Lesen", "B Tagebuch"]


def test_ausgeschlossenes_wort_bleibt_ausgeschlossen(kollegin):
    dienste.anlegen(kollegin, "Märchen", "<p>Mit Hexe</p>")
    dienste.anlegen(kollegin, "Märchenstunde", "<p>Ohne</p>")
    assert [t.titel for t in suche.suchen(kollegin, "Märchen -Hexe")] == ["Märchenstunde"]


def test_vorschlaege_gruppiert(kollegin, suchordner, nc_zugang):
    for i in range(6):
        dienste.anlegen(kollegin, f"Zirkus {i}", "<p>Text</p>")
    for i in range(5):
        _datei(suchordner, f"Kollegium/Zirkus{i}.txt", "Ablauf")
    gruppen = suche.vorschlaege_gruppiert(kollegin, "Zirk")
    assert [g.schluessel for g in gruppen] == ["seiten", "nextcloud"]
    assert [len(g.treffer) for g in gruppen] == [4, 4]
    assert all(t.gruppe == "nextcloud" and t.datei_id for t in gruppen[1].treffer)
    assert suche.vorschlaege_gruppiert(kollegin, "!!") == []


# --- Nachbesserung nach Durchsicht ---------------------------------------------


def test_vorschlaege_erkennen_anhangstreffer(kollegin):
    seite = dienste.anlegen(kollegin, "Elternbrief", "<p>Nur kurz.</p>")
    anhaenge.hochladen(seite, kollegin, _txt("liste.txt", "Zirkuszelt aufbauen"))
    dienste.anlegen(kollegin, "Zirkus", "<p>Manege</p>")
    gruppen = suche.vorschlaege_gruppiert(kollegin, "Zirkus")
    assert [(g.schluessel, [t.titel for t in g.treffer]) for g in gruppen] == [
        ("seiten", ["Zirkus"]),
        ("anhaenge", ["Elternbrief"]),
    ]
    volle = suche.suchen_gruppiert(kollegin, "Zirkus")
    assert [g.schluessel for g in volle] == [g.schluessel for g in gruppen]


def test_viele_seiten_verdraengen_keinen_arbeitsplan(kollegin, arbeitsplan_an, monkeypatch):
    vorhaben_anlegen(
        arbeitsplan_an,
        kollegin,
        {"titel": "Bewegung", "jahrgaenge": [1], "zugaenge": "<p>Wir spielen Zirkus.</p>"},
    )
    for i in range(41):
        dienste.anlegen(kollegin, f"Zirkus {i:02}", "<p>Zirkus Zirkus Zirkus</p>")
    vorschlaege = {g.schluessel: g for g in suche.vorschlaege_gruppiert(kollegin, "Zirkus")}
    assert [t.titel for t in vorschlaege["arbeitsplan"].treffer] == ["Bewegung"]
    assert len(vorschlaege["seiten"].treffer) == 4 and vorschlaege["seiten"].anzahl == 41
    monkeypatch.setattr(suche, "GRUPPIERT_GRENZE", 5)
    gruppen = {g.schluessel: g for g in suche.suchen_gruppiert(kollegin, "Zirkus", je_gruppe=None)}
    assert gruppen["arbeitsplan"].anzahl == 1
    assert len(gruppen["seiten"].treffer) == 5 and gruppen["seiten"].anzahl == 41
    gruppen = {g.schluessel: g for g in suche.suchen_gruppiert(kollegin, "Zirkus")}
    assert [t.titel for t in gruppen["seiten"].treffer] == [f"Zirkus {i:02}" for i in range(10)]
    assert [t.titel for t in gruppen["arbeitsplan"].treffer] == ["Bewegung"]


def test_auszuege_nur_fuer_gezeigte_treffer(kollegin, suchordner, nc_zugang, monkeypatch):
    for i in range(25):
        dienste.anlegen(kollegin, f"Zirkus {i:02}", "<p>Zirkus in der Turnhalle</p>")
    for i in range(15):
        _datei(suchordner, f"Kollegium/Zirkus{i:02}.txt", "Zirkus Ablauf")
    echt = suche._auszuege
    texte = []

    def zaehlen(begriff, liste, *args, **kwargs):
        texte.extend(liste)
        return echt(begriff, liste, *args, **kwargs)

    monkeypatch.setattr(suche, "_auszuege", zaehlen)
    gruppen = suche.suchen_gruppiert(kollegin, "Zirkus")
    assert [(g.schluessel, len(g.treffer), g.anzahl) for g in gruppen] == [
        ("seiten", 10, 25),
        ("nextcloud", 10, 15),
    ]
    assert len(texte) == 20
    assert all("<mark>Zirkus</mark>" in t.auszug_html for g in gruppen for t in g.treffer)


def test_vorschlaege_behalten_ausschluss(kollegin):
    dienste.anlegen(kollegin, "Märchen", "<p>Mit Hexe</p>")
    dienste.anlegen(kollegin, "Märchenstunde", "<p>Ohne</p>")
    assert [t.titel for t in suche.vorschlaege(kollegin, "Märch -Hexe")] == ["Märchenstunde"]
    (g,) = suche.vorschlaege_gruppiert(kollegin, "Märch -Hexe")
    assert [t.titel for t in g.treffer] == ["Märchenstunde"]
    assert [t.titel for t in suche.vorschlaege(kollegin, "Or")] == []  # „or“ allein ist ein Wort


def test_kamishibais_findet_kamishibai(kollegin):
    dienste.anlegen(kollegin, "Bilderbühne", "<p>Unsere Kamishibais stehen im Regal.</p>")
    (t,) = suche.suchen(kollegin, "Kamishibai")
    assert t.titel == "Bilderbühne" and t.art == "seite"
    assert "<mark>" in t.auszug_html


# --- Darstellung --------------------------------------------------------------


def _viele(kollegin, suchordner, n=12):
    for i in range(n):
        dienste.anlegen(kollegin, f"Zirkusseite {i:02d}", "<p>Zirkusprojekt</p>")
    _datei(suchordner, "Kollegium/Zirkus.txt", "Zirkusprojekt Ablauf")


def _ansehen_links(html: str) -> int:
    return html.count('class="liste__punkt"')


def test_ergebnisseite_zeigt_gruppen(client_kollegin, kollegin, suchordner, nc_zugang):
    from django.urls import reverse

    _viele(kollegin, suchordner)
    html = client_kollegin.get(reverse("suche:ergebnisse"), {"q": "Zirkusprojekt"}).content.decode()
    assert "Seiten (12)" in html and "Nextcloud (1)" in html
    assert html.index("Seiten (12)") < html.index("Nextcloud (1)")
    seiten_teil = html.split("Nextcloud (1)")[0]
    assert _ansehen_links(seiten_teil) == 10
    assert "gruppe=seiten" in html
    assert "weitere anzeigen" in html
    assert "13 Treffer" in html


def test_weitere_anzeigen_zeigt_ganze_gruppe(client_kollegin, kollegin, suchordner, nc_zugang):
    from django.urls import reverse

    _viele(kollegin, suchordner)
    html = client_kollegin.get(
        reverse("suche:ergebnisse"), {"q": "Zirkusprojekt", "gruppe": "seiten"}
    ).content.decode()
    assert _ansehen_links(html) == 12
    assert "Nextcloud (" not in html
    assert "Alle Gruppen zeigen" in html


def test_unbekannte_gruppe_zeigt_alle(client_kollegin, kollegin, suchordner, nc_zugang):
    from django.urls import reverse

    _viele(kollegin, suchordner)
    html = client_kollegin.get(
        reverse("suche:ergebnisse"), {"q": "Zirkusprojekt", "gruppe": "quatsch"}
    ).content.decode()
    assert "Seiten (12)" in html and "Nextcloud (1)" in html
    assert "Alle Gruppen zeigen" not in html


def test_nur_dateien_ist_gruppe_nextcloud(client_kollegin, kollegin, suchordner, nc_zugang):
    from django.urls import reverse

    _viele(kollegin, suchordner)
    html = client_kollegin.get(
        reverse("suche:ergebnisse"), {"q": "Zirkusprojekt", "nur": "dateien"}
    ).content.decode()
    assert _ansehen_links(html) == 1
    assert "Seiten (" not in html


def test_vorschlaege_haben_ueberschriften(client_kollegin, kollegin, suchordner, nc_zugang):
    from django.urls import reverse

    _viele(kollegin, suchordner)
    html = client_kollegin.get(reverse("suche:vorschlaege"), {"q": "Zirkus"}).content.decode()
    assert html.count('<li class="vorschlaege__gruppe"') == 2
    assert "Seiten" in html and "Nextcloud" in html
    assert html.count('class="vorschlaege__punkt"') == 5  # 4 Seiten + 1 Datei
    assert html.rstrip().rfind("Alle Treffer zeigen") > html.rfind("Zirkus.txt")


def test_suche_breit(client_kollegin, kollegin):
    from django.urls import reverse

    dienste.anlegen(kollegin, "Zirkusprojekt", "<p>Manege</p>")
    html = client_kollegin.get(reverse("suche:ergebnisse"), {"q": "Zirkusprojekt"}).content.decode()
    assert "raster--breit" in html and "raster__rand" not in html
    assert "treffer-gruppe" in html
