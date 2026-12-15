"""Startseite im Pausenhof-Look und Dateiübersicht."""

from __future__ import annotations

import datetime as dt

from django.contrib.postgres.search import SearchVector
from django.db.models import Value
from django.urls import reverse
from django.utils import timezone

from nextcloud.models import NextcloudDatei
from seiten import beschluesse, dienste
from seiten.models import Gremium, Seite
from suche import dienste as suche


def _text(antwort) -> str:
    return antwort.content.decode()


def test_begruessung_mit_vorname(client_kollegin):
    antwort = client_kollegin.get(reverse("kern:startseite"))
    assert antwort.status_code == 200
    assert "Hallo Anna!" in _text(antwort)
    assert "Was möchtest du heute nachschlagen?" in _text(antwort)
    assert reverse("suche:vorschlaege") in _text(antwort)


def test_vorname_faellt_auf_mail_zurueck(client, db):
    from kern.models import Nutzer

    nutzer = Nutzer.objects.create_user("otto@example.org", "pw-1234567890", anzeigename="")
    client.force_login(nutzer)
    assert "Hallo otto!" in _text(client.get(reverse("kern:startseite")))


def test_leerzustand(client_kollegin):
    html = _text(client_kollegin.get(reverse("kern:startseite")))
    assert (
        "Hier ist noch alles leer. Leg die erste Seite an – "
        "zum Beispiel euer Hausaufgabenkonzept."
    ) in html
    assert reverse("seiten:neu") in html
    assert "Zuletzt geändert" not in html


def test_links_ohne_dateien(client_kollegin):
    html = _text(client_kollegin.get(reverse("kern:startseite")))
    for name in ("seiten:neu", "seiten:beschluesse", "seiten:bereiche"):
        assert reverse(name) in html
    assert reverse("nextcloud:uebersicht") not in html


def test_betreuung_sieht_checklistenhinweis(client_betreuung, client_kollegin):
    html = _text(client_betreuung.get(reverse("kern:startseite")))
    assert reverse("verwaltung:start") in html
    assert "Einrichtung" in html
    assert reverse("verwaltung:start") not in _text(client_kollegin.get(reverse("kern:startseite")))


def test_checklistenhinweis_weg_wenn_erledigt(client_betreuung, monkeypatch):
    from verwaltung import checkliste

    monkeypatch.setattr(checkliste, "schritte", lambda nutzer: [
        checkliste.Schritt("schule", "x", True, False, "verwaltung:schule")
    ])
    html = _text(client_betreuung.get(reverse("kern:startseite")))
    assert "Einrichtung" not in html.split("<main", 1)[1]


def test_zuletzt_geaendert_mit_siegel(client_kollegin, kollegin):
    alt = dienste.anlegen(kollegin, "Ablauf Elternsprechtag", "<p>x</p>")
    Seite.objects.filter(pk=alt.pk).update(geaendert=timezone.now() - dt.timedelta(days=3))
    neu = dienste.anlegen(kollegin, "Hausaufgabenkonzept", "<p>y</p>")
    gremium = Gremium.objects.get_or_create(name="Lehrerkonferenz")[0]
    beschluesse.eintragen(neu, kollegin, gremium=gremium, datum=dt.date(2026, 11, 2))
    html = _text(client_kollegin.get(reverse("kern:startseite")))
    assert "Zuletzt geändert" in html
    assert html.index("Hausaufgabenkonzept") < html.index("Ablauf Elternsprechtag")
    assert "Beschlossen" in html
    assert "vor 3 Tagen" in html
    assert "Hier ist noch alles leer" not in html


def test_siegel_zeigt_spaetere_aenderung(client_kollegin, kollegin):
    seite = dienste.anlegen(kollegin, "Hausaufgabenkonzept", "<p>y</p>")
    gremium = Gremium.objects.get_or_create(name="Konferenz")[0]
    beschluesse.eintragen(seite, kollegin, gremium=gremium, datum=dt.date(2026, 11, 2))
    url = reverse("kern:startseite")
    assert "seit dem Beschluss geändert" not in _text(client_kollegin.get(url))
    dienste.speichern(
        seite, kollegin, titel=seite.titel, inhalt="<p>neu</p>", schlagworte=[],
        bereich=None, nur_betreuung=False, basis_stand_id=seite.aktueller_stand_id,
    )
    html = _text(client_kollegin.get(url))
    assert "Beschlossen" in html and "seit dem Beschluss geändert" in html


def test_nur_acht_und_keine_unsichtbaren(client_kollegin, kollegin):
    for i in range(10):
        dienste.anlegen(kollegin, f"Seite Nummer {i}", "<p>x</p>")
    dienste.anlegen(kollegin, "Geheim intern", "<p>x</p>", nur_betreuung=True)
    html = _text(client_kollegin.get(reverse("kern:startseite")))
    assert html.count("Seite Nummer") == 8
    assert "Geheim intern" not in html


def test_keine_n_plus_1(client_kollegin, kollegin, django_assert_max_num_queries):
    gremium = Gremium.objects.get_or_create(name="Konferenz")[0]
    for i in range(8):
        seite = dienste.anlegen(kollegin, f"Seite {i}", "<p>x</p>")
        beschluesse.eintragen(seite, kollegin, gremium=gremium, datum=dt.date(2026, 11, 2))
    # 19 Abfragen, gleich viele bei 1 wie bei 8 Seiten; die Randspalte (Bereiche mit
    # Anzahl, neueste Beschlüsse) bringt vier feste Abfragen mit.
    with django_assert_max_num_queries(20):
        assert client_kollegin.get(reverse("kern:startseite")).status_code == 200


def test_dateilink_nur_mit_ordnern(client_kollegin, suchordner):
    html = _text(client_kollegin.get(reverse("kern:startseite")))
    assert reverse("nextcloud:uebersicht") in html


def test_zusatzkachel_folgt(client_kollegin, test_zusatz, settings):
    from kern import zusatz

    e = zusatz.Einstellungen.laden()
    e.zusatzfunktionen = ["testfunktion"]
    e.save()
    assert "Testkachel" in _text(client_kollegin.get(reverse("kern:startseite")))


def test_kein_jargon_auf_startseite(client_kollegin, client_betreuung, kollegin, suchordner):
    dienste.anlegen(kollegin, "Eine Seite", "<p>x</p>")
    for c in (client_kollegin, client_betreuung):
        html = _text(c.get(reverse("kern:startseite"))).lower()
        for wort in ("eintrag", "fassung", "zugangsregel", "dokumenttyp", "abgestimmt"):
            assert wort not in html


def test_startseite_verlangt_anmeldung(client, db):
    assert client.get(reverse("kern:startseite")).status_code == 302


# --- nur=dateien ----------------------------------------------------------------


def _datei(ordner, pfad, geaendert=None, text="Elternbrief Ausflug"):
    d = NextcloudDatei.objects.create(
        ordner=ordner, pfad=pfad, name=pfad.rsplit("/", 1)[-1], suchtext=text, geaendert=geaendert
    )
    NextcloudDatei.objects.filter(pk=d.pk).update(
        suchvektor=SearchVector(Value(d.name + " " + text), config="german")
    )
    return d


def test_suchen_nur_dateien(kollegin, suchordner, nc_zugang):
    dienste.anlegen(kollegin, "Ausflug", "<p>Elternbrief Ausflug</p>")
    _datei(suchordner, "Kollegium/Ausflug.pdf")
    alle = suche.suchen(kollegin, "Ausflug")
    assert {t.art for t in alle} >= {"seite", "datei"}
    nur = suche.suchen(kollegin, "Ausflug", nur="dateien")
    assert nur and {t.art for t in nur} == {"datei"}
    assert {t.art for t in suche.suchen(kollegin, "Ausflug", nur="quatsch")} >= {"seite", "datei"}


def test_ergebnisse_reicht_nur_durch(client_kollegin, kollegin, suchordner, nc_zugang):
    dienste.anlegen(kollegin, "Ausflug", "<p>Elternbrief Ausflug</p>")
    _datei(suchordner, "Kollegium/Ausflug.pdf")
    antwort = client_kollegin.get(reverse("suche:ergebnisse"), {"q": "Ausflug", "nur": "dateien"})
    html = _text(antwort)
    assert 'name="gruppe" value="nextcloud"' in html
    assert "Ausflug.pdf" in html
    assert "/seiten/" not in html.split("<main", 1)[1]


# --- Dateiübersicht ---------------------------------------------------------------


def test_uebersicht_zeigt_fuenf_neueste_mit_links(client_kollegin, suchordner, nc_zugang):
    jetzt = timezone.now()
    for i in range(7):
        _datei(suchordner, f"Kollegium/Datei{i}.pdf", jetzt - dt.timedelta(days=i))
    html = _text(client_kollegin.get(reverse("nextcloud:uebersicht")))
    assert "Kollegium" in html
    assert "Datei0.pdf" in html and "Datei4.pdf" in html
    assert "Datei5.pdf" not in html
    assert "https://cloud.example.org/apps/files/" in html
    assert 'name="nur" value="dateien"' in html


def test_uebersicht_ohne_nextcloud_zeigt_namen(client_kollegin, suchordner, settings):
    for name in ("NEXTCLOUD_URL", "NEXTCLOUD_NUTZER", "NEXTCLOUD_PASSWORT"):
        setattr(settings, name, "")
    _datei(suchordner, "Kollegium/Plan.pdf", timezone.now())
    html = _text(client_kollegin.get(reverse("nextcloud:uebersicht")))
    assert "Plan.pdf" in html
    assert "zurzeit nicht erreichbar" in html
    assert "/apps/files/" not in html


def test_uebersicht_ohne_ordner(client_kollegin, db):
    html = _text(client_kollegin.get(reverse("nextcloud:uebersicht")))
    assert "noch keine Nextcloud-Ordner" in html


# --- Neugestaltung: Liste links, Bereiche und Aktionen rechts --------------------


def _rand(html: str) -> str:
    return html.split('<aside class="raster__rand"', 1)[1]


def test_start_rand_hat_neue_seite_bereiche_beschluesse(client_kollegin, bereich, beschluss):
    rand = _rand(_text(client_kollegin.get(reverse("kern:startseite"))))
    assert reverse("seiten:neu") in rand and bereich.name in rand and "farbpunkt--" in rand
    assert beschluss.seite.titel in rand  # neueste Beschlüsse, höchstens 3
    assert reverse("seiten:beschluesse") in rand  # „Alle Beschlüsse“


def test_start_hoechstens_drei_beschluesse(client_kollegin, kollegin, gremium):
    for i in range(5):
        seite = dienste.anlegen(kollegin, f"Beschlussseite {i}", "<p>x</p>")
        beschluesse.eintragen(seite, kollegin, gremium=gremium, datum=dt.date(2026, 11, 1 + i))
    rand = _rand(_text(client_kollegin.get(reverse("kern:startseite"))))
    assert rand.count("Beschlussseite") == 3
    assert "Beschlussseite 4" in rand and "Beschlussseite 0" not in rand


def test_start_ohne_kacheln(client_kollegin):
    assert 'class="kachel' not in _text(client_kollegin.get(reverse("kern:startseite")))


def test_zuletzt_geaendert_zeigt_bereich(client_kollegin, seite_in_bereich):
    html = _text(client_kollegin.get(reverse("kern:startseite")))
    liste = html.split("Zuletzt geändert", 1)[1].split('<aside class="raster__rand"', 1)[0]
    assert seite_in_bereich.bereich.name in liste


def test_neueste_beschluesse_respektieren_sichtbarkeit(client_kollegin, beschluss_nur_betreuung):
    html = _text(client_kollegin.get(reverse("kern:startseite")))
    assert beschluss_nur_betreuung.seite.titel not in html


def test_zusatzfunktionen_im_rand(client_kollegin, test_zusatz):
    from kern import zusatz

    e = zusatz.Einstellungen.laden()
    e.zusatzfunktionen = ["testfunktion"]
    e.save()
    rand = _rand(_text(client_kollegin.get(reverse("kern:startseite"))))
    assert "Zusatzfunktionen" in rand and "Testkachel" in rand


def test_zusatzfunktionen_fehlen_ohne_zusatz(client_kollegin):
    assert "Zusatzfunktionen" not in _text(client_kollegin.get(reverse("kern:startseite")))
