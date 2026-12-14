"""Suche über Seiten, Anhänge und Nextcloud-Ordner."""

from __future__ import annotations

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from nextcloud.models import NextcloudDatei
from seiten import anhaenge, dienste
from seiten.models import Anhang, Gremium, Seite
from suche import dienste as suche
from suche.dienste import Treffer


@pytest.fixture(autouse=True)
def medien(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def _txt(name: str, text: str) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, text.encode(), content_type="text/plain")


def _datei(ordner, pfad: str, text: str) -> NextcloudDatei:
    from django.contrib.postgres.search import SearchVector
    from django.db.models import Value

    d = NextcloudDatei.objects.create(
        ordner=ordner, pfad=pfad, name=pfad.rsplit("/", 1)[-1], suchtext=text
    )
    NextcloudDatei.objects.filter(pk=d.pk).update(
        suchvektor=SearchVector(Value(d.name), weight="A", config="german")
        + SearchVector(Value(text), weight="C", config="german")
    )
    return d


def test_findet_seite_ueber_flexion(kollegin):
    seite = dienste.anlegen(kollegin, "Märchen", "<p>Wir lesen gemeinsam.</p>")
    treffer = suche.suchen(kollegin, "Märchens")
    assert [t.titel for t in treffer] == ["Märchen"]
    t = treffer[0]
    assert t.art == "seite"
    assert t.url == reverse("seiten:ansehen", args=[seite.pk])


def test_auszug_markiert_treffer(kollegin):
    dienste.anlegen(kollegin, "Wandertag", "<p>Im Juni gehen alle Klassen in den Wald.</p>")
    (t,) = suche.suchen(kollegin, "Wald")
    assert "<mark>Wald</mark>" in t.auszug_html


def test_findet_text_im_anhang_und_zeigt_seite(kollegin):
    seite = dienste.anlegen(kollegin, "Elternbrief", "<p>Nur kurz.</p>")
    anhaenge.hochladen(seite, kollegin, _txt("liste.txt", "Packliste für die Klassenfahrt"))
    (t,) = suche.suchen(kollegin, "Klassenfahrt")
    assert t.art == "anhang"
    assert t.titel == "Elternbrief"
    assert t.url == reverse("seiten:ansehen", args=[seite.pk])
    assert "liste.txt" in t.auszug_html
    assert "<mark>Klassenfahrt</mark>" in t.auszug_html


def test_anhang_entfernen_nimmt_text_aus_der_suche(kollegin):
    seite = dienste.anlegen(kollegin, "Elternbrief", "<p>Nur kurz.</p>")
    a = anhaenge.hochladen(seite, kollegin, _txt("liste.txt", "Packliste Klassenfahrt"))
    anhaenge.entfernen(a, kollegin)
    assert suche.suchen(kollegin, "Klassenfahrt") == []


def test_speichern_behaelt_anhangstext_im_suchvektor(kollegin):
    seite = dienste.anlegen(kollegin, "Elternbrief", "<p>Alt</p>")
    anhaenge.hochladen(seite, kollegin, _txt("liste.txt", "Packliste Klassenfahrt"))
    dienste.speichern(
        seite, kollegin, titel="Elternbrief", inhalt="<p>Neu</p>", schlagworte=[],
        bereich=None, nur_betreuung=False, basis_stand_id=seite.aktueller_stand_id,
    )  # fmt: skip
    assert Seite.objects.filter(pk=seite.pk, suchvektor="Klassenfahrt").exists()
    assert [t.art for t in suche.suchen(kollegin, "Klassenfahrt")] == ["anhang"]


def test_seitentreffer_vor_anhangstreffer_und_kein_doppel(kollegin):
    seite = dienste.anlegen(kollegin, "Klassenfahrt", "<p>Infos zur Klassenfahrt</p>")
    anhaenge.hochladen(seite, kollegin, _txt("liste.txt", "Klassenfahrt Packliste"))
    treffer = suche.suchen(kollegin, "Klassenfahrt")
    assert [(t.art, t.titel) for t in treffer] == [("seite", "Klassenfahrt")]


def test_findet_nextcloud_datei(kollegin, suchordner, nc_zugang):
    _datei(suchordner, "Kollegium/Konzepte/Hausaufgaben.pdf", "Unser Hausaufgabenkonzept")
    (t,) = suche.suchen(kollegin, "Hausaufgabenkonzept")
    assert t.art == "datei"
    assert t.titel == "Hausaufgaben.pdf"
    assert t.bereich == "Kollegium"
    assert t.url.startswith("https://cloud.example.org/apps/files/?dir=/Kollegium/Konzepte")


def test_nextcloud_datei_ohne_zugang_stuerzt_nicht(kollegin, suchordner):
    _datei(suchordner, "Kollegium/Plan.txt", "Vertretungsplan")
    assert suche.suchen(kollegin, "Vertretungsplan") == []


def test_seiten_vor_dateien(kollegin, suchordner, nc_zugang):
    _datei(suchordner, "Kollegium/Zirkus.txt", "Zirkusprojekt Ablauf")
    dienste.anlegen(kollegin, "Zirkusprojekt", "<p>Ablauf</p>")
    assert [t.art for t in suche.suchen(kollegin, "Zirkusprojekt")] == ["seite", "datei"]


def test_nur_betreuung_seite_nicht_in_treffern(kollegin, betreuung):
    nur = dienste.anlegen(betreuung, "Ferienbetreuung", "<p>Intern</p>", nur_betreuung=True)
    anhaenge.hochladen(nur, betreuung, _txt("plan.txt", "Notfallnummern Ferienbetreuung"))
    assert suche.suchen(kollegin, "Ferienbetreuung") == []
    assert suche.suchen(kollegin, "Notfallnummern") == []
    assert suche.vorschlaege(kollegin, "Ferien") == []
    assert [t.titel for t in suche.suchen(betreuung, "Ferienbetreuung")] == ["Ferienbetreuung"]


def test_papierkorb_nicht_in_treffern(kollegin):
    seite = dienste.anlegen(kollegin, "Sportfest", "<p>Staffellauf</p>")
    anhaenge.hochladen(seite, kollegin, _txt("ablauf.txt", "Siegerehrung"))
    dienste.in_papierkorb(seite, kollegin)
    assert suche.suchen(kollegin, "Sportfest") == []
    assert suche.suchen(kollegin, "Siegerehrung") == []
    assert suche.vorschlaege(kollegin, "Sport") == []


def test_vorschlaege_mit_praefix(kollegin):
    dienste.anlegen(kollegin, "Märchen", "<p>Text</p>")
    dienste.anlegen(kollegin, "Mathematik", "<p>Text</p>")
    assert [t.titel for t in suche.vorschlaege(kollegin, "Märch")] == ["Märchen"]
    assert [t.titel for t in suche.vorschlaege(kollegin, "  märch!!  ")] == ["Märchen"]


def test_vorschlaege_mehrere_woerter(kollegin):
    dienste.anlegen(kollegin, "Märchen lesen", "<p>Text</p>")
    dienste.anlegen(kollegin, "Märchen spielen", "<p>Text</p>")
    assert [t.titel for t in suche.vorschlaege(kollegin, "mär spi")] == ["Märchen spielen"]


@pytest.mark.parametrize("eingabe", ["", "   ", "&|!:*()'\"", "<>", "-"])
def test_vorschlaege_ohne_woerter_leer(kollegin, eingabe):
    dienste.anlegen(kollegin, "Märchen", "<p>Text</p>")
    assert suche.vorschlaege(kollegin, eingabe) == []


def test_sonderzeichen_brechen_nichts(client_kollegin, kollegin):
    dienste.anlegen(kollegin, "Märchen", "<p>Text</p>")
    for q in ["a & | ! :*(", "'", "\\", "<script>", '-"', "!!!", "x" * 500]:
        assert client_kollegin.get(reverse("suche:ergebnisse"), {"q": q}).status_code == 200
        antwort = client_kollegin.get(reverse("suche:vorschlaege"), {"q": q})
        assert antwort.status_code == 200
        assert "<script>" not in antwort.content.decode()
    assert suche.suchen(kollegin, "a & | ! :*(") == []


def test_kein_html_aus_inhalt_oder_anfrage_im_auszug(kollegin):
    dienste.anlegen(
        kollegin, "Hofpause", "<p>&lt;img src=x onerror=alert(1)&gt; Hofpause mit Ball</p>"
    )
    (t,) = suche.suchen(kollegin, "Ball or <b>")
    assert "<img" not in t.auszug_html
    assert "<b>" not in t.auszug_html
    rest = t.auszug_html.replace("<mark>", "").replace("</mark>", "")
    assert "<" not in rest


def test_siegel_und_bereich(kollegin):
    from datetime import date

    from seiten import beschluesse
    from seiten.models import Bereich

    bereich = Bereich.objects.create(name="Organisation")
    seite = dienste.anlegen(kollegin, "Pausenregeln", "<p>Text</p>", bereich=bereich)
    beschluesse.eintragen(
        seite, kollegin, gremium=Gremium.objects.get_or_create(name="Lehrerkonferenz")[0],
        datum=date(2026, 11, 3),
    )  # fmt: skip
    (t,) = suche.suchen(kollegin, "Pausenregeln")
    assert t.siegel is True and t.bereich == "Organisation"


def test_registrierte_quelle_zwischen_seiten_und_dateien(kollegin, suchordner, nc_zugang):
    _datei(suchordner, "Kollegium/Garten.txt", "Schulgarten")
    dienste.anlegen(kollegin, "Schulgarten", "<p>Beete</p>")

    def quelle(nutzer, begriff, grenze):
        return [Treffer("seite", f"Zusatz {begriff}", "", "/zusatz/", "Zusatz", False)]

    suche.quellen_registrieren(quelle)
    try:
        treffer = suche.suchen(kollegin, "Schulgarten")
    finally:
        suche.QUELLEN.remove(quelle)
    assert [t.titel for t in treffer] == ["Schulgarten", "Zusatz Schulgarten", "Garten.txt"]


def test_grenze(kollegin):
    for i in range(5):
        dienste.anlegen(kollegin, f"Laterne {i}", "<p>Laternenfest</p>")
    assert len(suche.suchen(kollegin, "Laternenfest", grenze=3)) == 3


def test_ergebnisseite_zeigt_treffer(client_kollegin, kollegin):
    seite = dienste.anlegen(kollegin, "Märchen", "<p>Wir lesen Märchen.</p>")
    html = client_kollegin.get(reverse("suche:ergebnisse"), {"q": "Märchen"}).content.decode()
    assert reverse("seiten:ansehen", args=[seite.pk]) in html
    assert "<mark>Märchen</mark>" in html


def test_ergebnisseite_ohne_treffer(client_kollegin):
    html = client_kollegin.get(reverse("suche:ergebnisse"), {"q": "Zebrastreifen"}).content.decode()
    assert "Zebrastreifen" in html
    assert "Nichts gefunden" in html


def test_leere_suche_zeigt_beispielbegriffe(client_kollegin, kollegin, betreuung):
    for i in range(3):
        dienste.anlegen(kollegin, f"A{i}", "", schlagworte=["Elternabend"])
    dienste.anlegen(kollegin, "B", "", schlagworte=["Mathe", "Elternabend"])
    dienste.anlegen(kollegin, "C", "", schlagworte=["Mathe"])
    dienste.anlegen(betreuung, "Geheim", "", schlagworte=["Intern"], nur_betreuung=True)
    for i in range(6):
        dienste.anlegen(kollegin, f"D{i}", "", schlagworte=[f"Wort{i}"])
    antwort = client_kollegin.get(reverse("suche:ergebnisse"))
    assert antwort.status_code == 200
    assert antwort.context["beispiele"][:2] == ["Elternabend", "Mathe"]
    assert len(antwort.context["beispiele"]) == 6
    html = antwort.content.decode()
    assert "Intern" not in html
    assert f"{reverse('suche:ergebnisse')}?q=Elternabend" in html


def test_suche_verlangt_anmeldung(client, db):
    antwort = client.get(reverse("suche:ergebnisse"), {"q": "x"})
    assert antwort.status_code == 302
    assert client.get(reverse("suche:vorschlaege"), {"q": "x"}).status_code == 302


def test_vorschlaege_view(client_kollegin, kollegin):
    seite = dienste.anlegen(kollegin, "Märchen", "<p>Text</p>")
    html = client_kollegin.get(reverse("suche:vorschlaege"), {"q": "Märch"}).content.decode()
    assert reverse("seiten:ansehen", args=[seite.pk]) in html
    assert "Märchen" in html


def test_schlagwort_links_zeigen_auf_suche(client_kollegin, kollegin):
    seite = dienste.anlegen(kollegin, "Märchen", "<p>Text</p>", schlagworte=["Lesen & Schreiben"])
    html = client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk])).content.decode()
    assert f'href="{reverse("suche:ergebnisse")}?q=Lesen%20%26%20Schreiben"' in html


def test_kein_jargon_in_der_suche(client_kollegin, kollegin):
    dienste.anlegen(kollegin, "Märchen", "<p>Text</p>")
    for q in ["", "Märchen", "Zebra"]:
        html = client_kollegin.get(reverse("suche:ergebnisse"), {"q": q}).content.decode()
        for wort in ("Eintrag", "Fassung", "Zugangsregel", "Dokumenttyp", "abgestimmt"):
            assert wort not in html


def test_anhang_fehler_nach_speichern_hinterlaesst_nichts(kollegin, monkeypatch, tmp_path):
    seite = dienste.anlegen(kollegin, "Elternbrief", "<p>Text</p>")

    def kaputt(seite):
        raise RuntimeError("kaputt")

    monkeypatch.setattr(dienste, "suchvektor_aktualisieren", kaputt)
    with pytest.raises(RuntimeError):
        anhaenge.hochladen(seite, kollegin, _txt("liste.txt", "Packliste"))
    assert Anhang.objects.count() == 0
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


# --- Kosten der Suche (Abschlussprüfung) --------------------------------------


@pytest.fixture
def zugaenge(monkeypatch):
    """Zählt, wie oft der Nextcloud-Zugang (Einstellungen + Entschlüsseln) gelesen wird."""
    from nextcloud import client

    echt = client._zugang
    aufrufe = []

    def zaehlen():
        aufrufe.append(1)
        return echt()

    monkeypatch.setattr(client, "_zugang", zaehlen)
    return aufrufe


def test_weblinks_lesen_den_zugang_einmal(kollegin, suchordner, nc_zugang, zugaenge):
    from nextcloud import client

    for i in range(3):
        _datei(suchordner, f"Kollegium/Konzepte/Plan{i}.pdf", "Vertretungsplan")
    treffer = suche.suchen(kollegin, "Vertretungsplan")
    assert len(treffer) == 3 and len(zugaenge) == 1
    assert {t.url for t in treffer} == {
        client.weblink(f"Kollegium/Konzepte/Plan{i}.pdf") for i in range(3)
    }
    assert client.weblinks(["a/b c.pdf", "x.txt"]) == [
        "https://cloud.example.org/apps/files/?dir=/a&scrollto=b%20c.pdf",
        "https://cloud.example.org/apps/files/?dir=/&scrollto=x.txt",
    ]


def test_uebersicht_und_anhaenge_lesen_den_zugang_einmal(
    client_kollegin, kollegin, suchordner, nc_zugang, zugaenge
):
    from django.utils import timezone

    from seiten.models import Anhang

    for i in range(3):
        d = _datei(suchordner, f"Kollegium/Datei{i}.pdf", "x")
        NextcloudDatei.objects.filter(pk=d.pk).update(geaendert=timezone.now())
    html = client_kollegin.get(reverse("nextcloud:uebersicht")).content.decode()
    assert html.count("https://cloud.example.org/apps/files/") == 3
    assert len(zugaenge) == 1

    seite = dienste.anlegen(kollegin, "Mit Links", "<p>x</p>")
    for i in range(3):
        Anhang.objects.create(
            seite=seite, art="nextcloud", name=f"Datei{i}.pdf",
            nextcloud_pfad=f"Kollegium/Datei{i}.pdf",
        )  # fmt: skip
    zugaenge.clear()
    html = client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk])).content.decode()
    link = "https://cloud.example.org/apps/files/?dir=/Kollegium&amp;scrollto=Datei"
    assert html.count(link) == 3
    assert len(zugaenge) == 1


def test_auszug_nur_aus_dem_textanfang(kollegin):
    # Sehr lange Texte: ts_headline sieht nur die ersten 50 000 Zeichen.
    lang = "Füllwort " * 6000 + "Kletterturm am Ende."
    (t,) = suche._auszuege("Kletterturm", [lang])
    assert "<mark>" not in t[0]
    assert t[1] is True  # gefunden wird der Text trotzdem
    (kurz,) = suche._auszuege("Kletterturm", ["Der Kletterturm ist gesperrt."])
    assert "<mark>Kletterturm</mark>" in kurz[0]
