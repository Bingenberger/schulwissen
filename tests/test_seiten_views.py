"""Seiten-Oberfläche: ansehen, anlegen, bearbeiten, Verlauf, Papierkorb, Bereiche."""

from __future__ import annotations

import re
from datetime import timedelta
from html.parser import HTMLParser

import pytest
from django.urls import reverse
from django.utils import timezone

from seiten.dienste import anlegen, aus_papierkorb, in_papierkorb, speichern
from seiten.models import Bereich, Seite, Stand, Verweis, Vorlage
from seiten.templatetags.seitenzeit import vor_wann

JARGON = ("Eintrag", "Fassung", "Zugangsregel", "Dokumenttyp", "abgestimmt")


def _formular(seite, **kw):
    daten = {
        "titel": seite.titel,
        "inhalt": seite.inhalt,
        "schlagworte": ", ".join(seite.schlagworte),
        "bereich": seite.bereich_id or "",
        "basis_stand_id": seite.aktueller_stand_id,
    }
    daten.update(kw)
    return daten


def test_neue_seite_aus_vorlage(client_kollegin):
    ablauf = Vorlage.objects.get(name="Ablauf")
    bereich = Bereich.objects.get(name="Abläufe")
    html = client_kollegin.get(
        reverse("seiten:neu"), {"vorlage": ablauf.pk, "bereich": bereich.pk}
    ).content.decode()
    assert "Schritt für Schritt" in html
    assert 'data-editor="richtext"' in html
    assert f'<option value="{bereich.pk}" selected>' in html


def test_neu_ohne_vorlage_zeigt_vorlagenauswahl(client_kollegin):
    html = client_kollegin.get(reverse("seiten:neu")).content.decode()
    for name in ("Leere Seite", "Konzept", "Ablauf", "Protokoll", "Elterninfo"):
        assert name in html
    assert f"?vorlage={Vorlage.objects.get(name='Ablauf').pk}" in html


def test_seite_anlegen_und_ansehen(client_kollegin, kollegin):
    oben = Bereich.objects.get(name="Konzepte")
    unten = Bereich.objects.create(name="Unterricht im Fach", eltern=oben)
    antwort = client_kollegin.post(
        reverse("seiten:neu"),
        {
            "titel": "Hausaufgabenkonzept",
            "inhalt": "<p><b>Freitags</b> keine Hausaufgaben.</p><script>x()</script>",
            "schlagworte": "Hausaufgaben, Eltern, Hausaufgaben",
            "bereich": unten.pk,
        },
    )
    seite = Seite.objects.get(titel="Hausaufgabenkonzept")
    assert antwort.status_code == 302
    assert antwort.url == reverse("seiten:ansehen", args=[seite.pk])
    assert seite.schlagworte == ["Hausaufgaben", "Eltern"]
    assert seite.aktueller_stand.autor == kollegin
    assert "script" not in seite.inhalt

    html = client_kollegin.get(antwort.url).content.decode()
    assert "<h1" in html and "Hausaufgabenkonzept" in html
    assert "Konzepte" in html and "Unterricht im Fach" in html  # Brotkrumen
    assert "Zuletzt geändert von Anna Kaiser" in html
    assert reverse("seiten:verlauf", args=[seite.pk]) in html
    assert 'class="schlagwort"' in html and "Eltern" in html
    assert reverse("seiten:bearbeiten", args=[seite.pk]) in html
    assert "keine Hausaufgaben" in html


def test_titel_pflicht_und_hoechstens_200_zeichen(client_kollegin):
    antwort = client_kollegin.post(reverse("seiten:neu"), {"titel": "   ", "inhalt": "<p>x</p>"})
    assert antwort.status_code == 200
    assert "Bitte gib der Seite einen Titel." in antwort.content.decode()
    antwort = client_kollegin.post(reverse("seiten:neu"), {"titel": "x" * 201, "inhalt": ""})
    assert "höchstens 200 Zeichen" in antwort.content.decode()
    assert not Seite.objects.exists()


def test_ansehen_zeigt_verwandte_seiten(client_kollegin, kollegin):
    a = anlegen(kollegin, "Ganztag und Lernzeit", "")
    b = anlegen(kollegin, "Hausaufgaben", f'<p><a href="/seiten/{a.pk}/">Ganztag</a></p>')
    html = client_kollegin.get(reverse("seiten:ansehen", args=[a.pk])).content.decode()
    assert "Verwandte Seiten" in html
    assert reverse("seiten:ansehen", args=[b.pk]) in html


def test_bearbeiten_speichert_neuen_stand(client_kollegin, kollegin):
    seite = anlegen(kollegin, "A", "<p>1</p>")
    url = reverse("seiten:bearbeiten", args=[seite.pk])
    html = client_kollegin.get(url).content.decode()
    assert f'name="basis_stand_id" value="{seite.aktueller_stand_id}"' in html
    antwort = client_kollegin.post(url, _formular(seite, inhalt="<p>2</p>"))
    assert antwort.status_code == 302
    seite.refresh_from_db()
    assert seite.inhalt == "<p>2</p>" and seite.staende.count() == 2


def test_bearbeiten_konflikt_zeigt_beide_staende(client_kollegin, kollegin, betreuung):
    seite = anlegen(kollegin, "A", "<p>Anfang</p>")
    alt = seite.aktueller_stand_id
    speichern(
        seite, betreuung, titel="A", inhalt="<p>Von Bernd</p>", schlagworte=[], bereich=None,
        nur_betreuung=False, basis_stand_id=alt,
    )  # fmt: skip
    url = reverse("seiten:bearbeiten", args=[seite.pk])
    antwort = client_kollegin.post(url, _formular(seite, inhalt="<p>Von Anna</p>"))
    html = antwort.content.decode()
    assert antwort.status_code == 409
    assert "Von Bernd" in html and "Von Anna" in html and "Bernd Betreuer" in html
    assert "Meine Änderungen trotzdem speichern" in html
    assert "Verwerfen und neuen Stand ansehen" in html
    assert 'name="trotzdem" value="1"' in html
    seite.refresh_from_db()
    assert seite.inhalt == "<p>Von Bernd</p>"

    antwort = client_kollegin.post(url, _formular(seite, inhalt="<p>Von Anna</p>", trotzdem="1"))
    assert antwort.status_code == 302
    seite.refresh_from_db()
    assert seite.inhalt == "<p>Von Anna</p>" and seite.staende.count() == 3


def test_verlauf_und_wiederherstellen(client_kollegin, kollegin):
    seite = anlegen(kollegin, "Erster Titel", "<p>alt</p>")
    erster = seite.aktueller_stand
    client_kollegin.post(
        reverse("seiten:bearbeiten", args=[seite.pk]),
        _formular(seite, titel="Zweiter Titel", inhalt="<p>neu</p>"),
    )
    html = client_kollegin.get(reverse("seiten:verlauf", args=[seite.pk])).content.decode()
    stand_url = reverse("seiten:stand", args=[seite.pk, erster.pk])
    assert stand_url in html and "Anna Kaiser" in html

    html = client_kollegin.get(stand_url).content.decode()
    assert "alt" in html and "Diesen Stand wiederherstellen" in html

    antwort = client_kollegin.post(reverse("seiten:wiederherstellen", args=[seite.pk, erster.pk]))
    assert antwort.status_code == 302
    seite.refresh_from_db()
    assert seite.titel == "Erster Titel" and seite.inhalt == "<p>alt</p>"
    assert seite.staende.count() == 3


def test_wiederherstellen_fremder_stand_404(client_kollegin, kollegin):
    a = anlegen(kollegin, "A", "<p>a</p>")
    b = anlegen(kollegin, "B", "<p>b</p>")
    url = reverse("seiten:wiederherstellen", args=[a.pk, b.aktueller_stand_id])
    assert client_kollegin.post(url).status_code == 404
    fremd = reverse("seiten:stand", args=[a.pk, b.aktueller_stand_id])
    assert client_kollegin.get(fremd).status_code == 404
    a.refresh_from_db()
    assert a.titel == "A" and Stand.objects.filter(seite=a).count() == 1


def test_wiederherstellen_nur_per_post(client_kollegin, kollegin):
    s = anlegen(kollegin, "A", "")
    url = reverse("seiten:wiederherstellen", args=[s.pk, s.aktueller_stand_id])
    assert client_kollegin.get(url).status_code == 405


def test_geloeschte_seite_zeigt_hinweis_410(client_kollegin, client_betreuung, kollegin):
    seite = anlegen(kollegin, "Alte Seite", "<p>x</p>")
    antwort = client_kollegin.post(reverse("seiten:loeschen", args=[seite.pk]))
    assert antwort.status_code == 302
    seite.refresh_from_db()
    assert seite.geloescht_am is not None and seite.geloescht_von == kollegin

    for name in ("ansehen", "bearbeiten", "verlauf"):
        antwort = client_kollegin.get(reverse(f"seiten:{name}", args=[seite.pk]))
        assert antwort.status_code == 410
        assert "Diese Seite liegt im Papierkorb" in antwort.content.decode()
    assert (
        "Wiederherstellen"
        not in client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk])).content.decode()
    )
    # Kollegium kann nicht aus dem Papierkorb holen.
    zurueck = reverse("seiten:aus_papierkorb", args=[seite.pk])
    assert client_kollegin.post(zurueck).status_code == 403

    antwort = client_betreuung.get(reverse("seiten:ansehen", args=[seite.pk]))
    assert antwort.status_code == 410 and "Wiederherstellen" in antwort.content.decode()
    antwort = client_betreuung.post(reverse("seiten:aus_papierkorb", args=[seite.pk]))
    assert antwort.status_code == 302
    assert client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk])).status_code == 200


def test_papierkorb_hinweis_wird_nicht_zwischengespeichert(client_kollegin, kollegin):
    # Abnahme: 410 dürfen Browser ohne Cache-Control zwischenspeichern. Nach dem
    # Wiederherstellen sah man dann weiter „Diese Seite liegt im Papierkorb“.
    seite = anlegen(kollegin, "Alte Seite", "<p>x</p>")
    in_papierkorb(seite, kollegin)
    antwort = client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk]))
    assert antwort.status_code == 410
    kopf = antwort.headers.get("Cache-Control", "")
    assert "no-store" in kopf and "no-cache" in kopf


def test_geloeschte_seite_bearbeiten_per_post_abgelehnt(client_kollegin, kollegin):
    seite = anlegen(kollegin, "A", "<p>1</p>")
    in_papierkorb(seite, kollegin)
    antwort = client_kollegin.post(
        reverse("seiten:bearbeiten", args=[seite.pk]), _formular(seite, inhalt="<p>2</p>")
    )
    assert antwort.status_code == 410
    seite.refresh_from_db()
    assert seite.inhalt == "<p>1</p>"


def test_nur_betreuung_seite_404_fuer_kollegium(client_kollegin, client_betreuung, betreuung):
    seite = anlegen(betreuung, "Intern", "<p>geheim</p>", nur_betreuung=True)
    for name in ("ansehen", "bearbeiten", "verlauf"):
        assert client_kollegin.get(reverse(f"seiten:{name}", args=[seite.pk])).status_code == 404
    assert client_kollegin.post(reverse("seiten:loeschen", args=[seite.pk])).status_code == 404
    assert client_betreuung.get(reverse("seiten:ansehen", args=[seite.pk])).status_code == 200
    # Nur die Betreuung sieht das Häkchen „Nur für die Betreuung“.
    html = client_betreuung.get(reverse("seiten:neu"), {"vorlage": ""}).content.decode()
    assert 'name="nur_betreuung"' in html


def test_kollegium_kann_nur_betreuung_nicht_setzen(client_kollegin):
    client_kollegin.post(reverse("seiten:neu"), {"titel": "T", "inhalt": "", "nur_betreuung": "on"})
    assert Seite.objects.get(titel="T").nur_betreuung is False
    html = client_kollegin.get(reverse("seiten:neu"), {"vorlage": ""}).content.decode()
    assert 'name="nur_betreuung"' not in html


def test_bereichsseite_listet_seiten(client_kollegin, kollegin, betreuung):
    bereich = Bereich.objects.get(name="Konzepte")
    unter = Bereich.objects.create(name="Unterricht", eltern=bereich)
    anlegen(kollegin, "Hausaufgabenkonzept", "", bereich=bereich)
    anlegen(betreuung, "Geheimes Konzept", "", bereich=bereich, nur_betreuung=True)
    weg = anlegen(kollegin, "Weggeworfen", "", bereich=bereich)
    in_papierkorb(weg, kollegin)
    anlegen(kollegin, "Anderswo", "", bereich=Bereich.objects.get(name="Abläufe"))

    html = client_kollegin.get(reverse("seiten:bereich", args=[bereich.pk])).content.decode()
    assert "Hausaufgabenkonzept" in html
    assert "Geheimes Konzept" not in html and "Weggeworfen" not in html
    assert "Anderswo" not in html
    assert reverse("seiten:bereich", args=[unter.pk]) in html
    assert f"{reverse('seiten:neu')}?bereich={bereich.pk}" in html

    html = client_kollegin.get(reverse("seiten:bereiche")).content.decode()
    assert "Konzepte" in html and reverse("seiten:bereich", args=[bereich.pk]) in html


def test_leerer_bereich_lädt_zum_anlegen_ein(client_kollegin):
    bereich = Bereich.objects.get(name="Organisation")
    html = client_kollegin.get(reverse("seiten:bereich", args=[bereich.pk])).content.decode()
    assert 'class="leer"' in html


def test_schlagwort_vorschlaege(client_kollegin, kollegin, betreuung):
    anlegen(kollegin, "A", "", schlagworte=["Hausaufgaben", "Eltern"])
    anlegen(kollegin, "B", "", schlagworte=["Hausaufgaben", "Haushalt"])
    anlegen(betreuung, "C", "", schlagworte=["Hausgeheimnis"], nur_betreuung=True)
    daten = client_kollegin.get(reverse("seiten:schlagworte"), {"q": "haus"}).json()
    assert daten["vorschlaege"] == ["Hausaufgaben", "Haushalt"]
    assert "Eltern" in client_kollegin.get(reverse("seiten:schlagworte")).json()["vorschlaege"]


def test_seiten_brauchen_anmeldung(client, kollegin):
    seite = anlegen(kollegin, "A", "")
    antwort = client.get(reverse("seiten:ansehen", args=[seite.pk]))
    assert antwort.status_code == 302 and reverse("kern:anmelden") in antwort.url


@pytest.mark.parametrize("name", ["ansehen", "bearbeiten", "verlauf"])
def test_kein_jargon_in_seitenansichten(client_kollegin, kollegin, name):
    seite = anlegen(kollegin, "A", "<p>Text</p>", schlagworte=["x"])
    html = client_kollegin.get(reverse(f"seiten:{name}", args=[seite.pk])).content.decode()
    for wort in JARGON:
        assert wort not in html, f"{wort} in seiten:{name}"


def test_kein_jargon_neu_konflikt_papierkorb(client_kollegin, kollegin, betreuung):
    seite = anlegen(kollegin, "A", "<p>1</p>")
    alt = seite.aktueller_stand_id
    speichern(
        seite, betreuung, titel="A", inhalt="<p>2</p>", schlagworte=[], bereich=None,
        nur_betreuung=False, basis_stand_id=alt,
    )  # fmt: skip
    seiten = [
        client_kollegin.get(reverse("seiten:neu")),
        client_kollegin.get(reverse("seiten:neu"), {"vorlage": ""}),
        client_kollegin.post(
            reverse("seiten:bearbeiten", args=[seite.pk]),
            _formular(seite, basis_stand_id=alt, inhalt="<p>3</p>"),
        ),
        client_kollegin.get(reverse("seiten:bereiche")),
    ]
    in_papierkorb(seite, kollegin)
    seiten.append(client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk])))
    for antwort in seiten:
        html = antwort.content.decode()
        for wort in JARGON:
            assert wort not in html


@pytest.mark.parametrize(
    "abstand, text",
    [
        (timedelta(seconds=20), "gerade eben"),
        (timedelta(minutes=1, seconds=5), "vor 1 Minute"),
        (timedelta(minutes=12), "vor 12 Minuten"),
        (timedelta(hours=3), "vor 3 Stunden"),
        (timedelta(days=1, hours=2), "vor 1 Tag"),
        (timedelta(days=3), "vor 3 Tagen"),
        (timedelta(days=15), "vor 2 Wochen"),
        (timedelta(days=65), "vor 2 Monaten"),
        (timedelta(days=800), "vor 2 Jahren"),
    ],
)
def test_vor_wann(abstand, text):
    jetzt = timezone.now()
    assert vor_wann(jetzt - abstand, jetzt) == text


# --- Konflikt: was konflikt.html wirklich schickt ------------------------------


class _VersteckteFelder(HTMLParser):
    """Sammelt die versteckten Felder des Formulars mit dem Knopf „trotzdem speichern“."""

    def __init__(self):
        super().__init__()
        self.formulare: list[list[tuple[str, str]]] = []
        self._im_formular = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "form" and a.get("method") == "post":
            self._im_formular = True
            self.formulare.append([])
        elif tag == "input" and self._im_formular and a.get("type") == "hidden":
            self.formulare[-1].append((a["name"], a.get("value") or ""))

    def handle_endtag(self, tag):
        if tag == "form":
            self._im_formular = False


def _trotzdem_daten(html: str) -> dict[str, str]:
    parser = _VersteckteFelder()
    parser.feed(html)
    formulare = [f for f in parser.formulare if ("trotzdem", "1") in f]
    assert len(formulare) == 1
    daten = dict(formulare[0])
    assert len(daten) == len(formulare[0]), "doppelte Feldnamen"
    return daten


def _konflikt_herbeifuehren(seite, anderer):
    alt = seite.aktueller_stand_id
    speichern(
        seite, anderer, titel=seite.titel, inhalt="<p>Von jemand anderem</p>", schlagworte=[],
        bereich=None, nur_betreuung=seite.nur_betreuung, basis_stand_id=alt,
    )  # fmt: skip
    return alt


@pytest.mark.parametrize("haken", [True, False])
def test_konflikt_rundreise_mit_gerenderten_feldern(client_betreuung, betreuung, kollegin, haken):
    seite = anlegen(betreuung, "Plan", "<p>Anfang</p>", nur_betreuung=not haken)
    alt = _konflikt_herbeifuehren(seite, kollegin)
    bereich = Bereich.objects.get(name="Organisation")
    url = reverse("seiten:bearbeiten", args=[seite.pk])
    eingabe = {
        "titel": "Plan neu",
        "inhalt": '<p>Meine <strong>Zeilen</strong> &amp; "Zitat"</p>',
        "schlagworte": "Aufsicht, Pause",
        "bereich": bereich.pk,
        "basis_stand_id": alt,
    }
    if haken:
        eingabe["nur_betreuung"] = "on"
    antwort = client_betreuung.post(url, eingabe)
    assert antwort.status_code == 409

    daten = _trotzdem_daten(antwort.content.decode())
    assert "csrfmiddlewaretoken" in daten
    antwort = client_betreuung.post(url, daten)
    assert antwort.status_code == 302
    seite.refresh_from_db()
    assert seite.titel == "Plan neu"
    assert seite.inhalt == '<p>Meine <strong>Zeilen</strong> &amp; "Zitat"</p>'
    assert seite.schlagworte == ["Aufsicht", "Pause"]
    assert seite.bereich == bereich
    assert seite.nur_betreuung is haken
    assert seite.aktueller_stand.autor == betreuung


def test_konflikt_rundreise_kollegium(client_kollegin, kollegin, betreuung):
    seite = anlegen(kollegin, "A", "<p>1</p>", bereich=Bereich.objects.get(name="Abläufe"))
    alt = _konflikt_herbeifuehren(seite, betreuung)
    url = reverse("seiten:bearbeiten", args=[seite.pk])
    antwort = client_kollegin.post(
        url, {"titel": "A", "inhalt": "<p>Meins</p>", "schlagworte": "", "bereich": "",
              "basis_stand_id": alt},
    )  # fmt: skip
    daten = _trotzdem_daten(antwort.content.decode())
    assert "nur_betreuung" not in daten
    assert client_kollegin.post(url, daten).status_code == 302
    seite.refresh_from_db()
    assert seite.inhalt == "<p>Meins</p>" and seite.bereich is None and seite.schlagworte == []


# --- Verwandte Seiten von Hand -------------------------------------------------


def _hinzufuegen(client, seite, ziel, **kw):
    return client.post(
        reverse("seiten:verwandt_hinzufuegen", args=[seite.pk]), {"nach": ziel.pk}, **kw
    )


def test_verwandte_seite_von_hand_hinzufuegen_und_entfernen(client_kollegin, kollegin):
    a = anlegen(kollegin, "Hausaufgaben", "")
    b = anlegen(kollegin, "Ganztag", "")
    antwort = _hinzufuegen(client_kollegin, a, b)
    assert antwort.status_code == 302
    assert antwort.url == reverse("seiten:bearbeiten", args=[a.pk])
    assert Verweis.objects.filter(von=a, nach=b, von_hand=True).exists()

    # In beide Richtungen sichtbar.
    for seite, andere in ((a, b), (b, a)):
        html = client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk])).content.decode()
        assert "Verwandte Seiten" in html
        assert reverse("seiten:ansehen", args=[andere.pk]) in html

    # Der Eintrag erscheint auf der Bearbeiten-Seite mit Entfernen-Knopf.
    html = client_kollegin.get(reverse("seiten:bearbeiten", args=[a.pk])).content.decode()
    entfernen = reverse("seiten:verwandt_entfernen", args=[a.pk, b.pk])
    assert entfernen in html

    # Speichern des Textes lässt die Hand-Verbindung stehen.
    client_kollegin.post(reverse("seiten:bearbeiten", args=[a.pk]), _formular(a, inhalt="<p>x</p>"))
    assert Verweis.objects.filter(von=a, nach=b, von_hand=True).exists()

    assert client_kollegin.post(entfernen).status_code == 302
    assert not Verweis.objects.filter(von=a, nach=b).exists()
    html = client_kollegin.get(reverse("seiten:ansehen", args=[b.pk])).content.decode()
    assert "Verwandte Seiten" not in html


def test_verwandt_entfernen_laesst_link_aus_dem_text(client_kollegin, kollegin):
    b = anlegen(kollegin, "B", "")
    a = anlegen(kollegin, "A", f'<p><a href="/seiten/{b.pk}/">B</a></p>')
    _hinzufuegen(client_kollegin, a, b)
    client_kollegin.post(reverse("seiten:verwandt_entfernen", args=[a.pk, b.pk]))
    # Der Link steht weiter im Text, also bleibt die automatische Verbindung.
    assert Verweis.objects.filter(von=a, nach=b, von_hand=False).exists()


def test_verwandt_htmx_liefert_abschnitt(client_kollegin, kollegin):
    a = anlegen(kollegin, "A", "")
    b = anlegen(kollegin, "Bauhof", "")
    antwort = _hinzufuegen(client_kollegin, a, b, HTTP_HX_REQUEST="true")
    html = antwort.content.decode()
    assert antwort.status_code == 200
    assert 'id="verwandt-hand"' in html and "Bauhof" in html and "<html" not in html


def test_verwandt_nicht_mit_sich_selbst(client_kollegin, kollegin):
    a = anlegen(kollegin, "A", "")
    _hinzufuegen(client_kollegin, a, a)
    assert not Verweis.objects.filter(von=a).exists()
    url = reverse("seiten:seitensuche")
    titel = [
        s["titel"] for s in client_kollegin.get(url, {"q": "A", "ohne": a.pk}).json()["seiten"]
    ]
    assert "A" not in titel


def test_verwandt_unsichtbare_seite_nicht_fuer_kollegium(client_kollegin, kollegin, betreuung):
    a = anlegen(kollegin, "Ablauf Elternabend", "")
    intern = anlegen(betreuung, "Ablauf intern", "", nur_betreuung=True)
    weg = anlegen(kollegin, "Ablauf alt", "")
    in_papierkorb(weg, kollegin)
    daten = client_kollegin.get(reverse("seiten:seitensuche"), {"q": "ablauf"}).json()
    assert [s["titel"] for s in daten["seiten"]] == ["Ablauf Elternabend"]
    assert daten["seiten"][0]["id"] == a.pk

    _hinzufuegen(client_kollegin, a, intern)
    _hinzufuegen(client_kollegin, a, weg)
    assert not Verweis.objects.filter(von=a).exists()


def test_verwandt_ohne_js_per_titel(client_kollegin, kollegin):
    a = anlegen(kollegin, "A", "")
    b = anlegen(kollegin, "Ganztag und Lernzeit", "")
    client_kollegin.post(
        reverse("seiten:verwandt_hinzufuegen", args=[a.pk]), {"suche": "ganztag und lernzeit"}
    )
    assert Verweis.objects.filter(von=a, nach=b, von_hand=True).exists()


def test_verwandt_braucht_post_und_bearbeitungsrecht(client_kollegin, kollegin, betreuung):
    a = anlegen(kollegin, "A", "")
    intern = anlegen(betreuung, "Intern", "", nur_betreuung=True)
    url = reverse("seiten:verwandt_hinzufuegen", args=[a.pk])
    assert client_kollegin.get(url).status_code == 405
    assert _hinzufuegen(client_kollegin, intern, a).status_code == 404
    in_papierkorb(a, kollegin)
    assert _hinzufuegen(client_kollegin, a, a).status_code == 410


# --- Review-Fokus 4: Papierkorb und Verweise -----------------------------------


def test_verwandte_verschwinden_im_papierkorb_und_kommen_zurueck(
    client_kollegin, client_betreuung, kollegin
):
    a = anlegen(kollegin, "Ziel", "")
    b = anlegen(kollegin, "Quelle", f'<p><a href="/seiten/{a.pk}/">Ziel</a></p>')
    url_b = reverse("seiten:ansehen", args=[b.pk])
    ziel = reverse("seiten:ansehen", args=[a.pk])
    assert ziel in client_kollegin.get(url_b).content.decode()

    client_kollegin.post(reverse("seiten:loeschen", args=[a.pk]))
    html = client_kollegin.get(url_b).content.decode()
    assert "Verwandte Seiten" not in html

    client_betreuung.post(reverse("seiten:aus_papierkorb", args=[a.pk]))
    html = client_kollegin.get(url_b).content.decode()
    assert "Verwandte Seiten" in html and ziel in html
    a.refresh_from_db()
    aus_papierkorb(a)  # zweimal zurückholen schadet nicht
    assert ziel in client_kollegin.get(url_b).content.decode()


def test_verwandt_nicht_gefunden_meldet_es(client_kollegin, kollegin):
    a = anlegen(kollegin, "A", "")
    url = reverse("seiten:verwandt_hinzufuegen", args=[a.pk])
    html = client_kollegin.post(url, {"suche": "gibt es nicht"}, HTTP_HX_REQUEST="true")
    assert "nicht gefunden" in html.content.decode()
    antwort = client_kollegin.post(url, {"suche": "gibt es nicht"}, follow=True)
    assert "nicht gefunden" in antwort.content.decode()


# --- Zweite Bereinigung beim Anzeigen (Abschlussprüfung) ----------------------

BOESE = '<p>Text</p><script>alert("x")</script><img src=x onerror="alert(1)">'


def _ohne_boeses(html: str) -> None:
    assert "<script>alert" not in html and "onerror" not in html


def test_gespeichertes_skript_wird_nicht_ausgegeben(client_kollegin, kollegin, betreuung):
    seite = anlegen(kollegin, "A", "<p>Anfang</p>")
    erster = seite.aktueller_stand
    # Direkt in die Datenbank, an der Bereinigung beim Speichern vorbei.
    Seite.objects.filter(pk=seite.pk).update(inhalt=BOESE)
    Stand.objects.filter(pk=erster.pk).update(inhalt=BOESE)

    html = client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk])).content.decode()
    assert "<p>Text</p>" in html
    _ohne_boeses(html)
    html = client_kollegin.get(reverse("seiten:stand", args=[seite.pk, erster.pk])).content.decode()
    assert "<p>Text</p>" in html
    _ohne_boeses(html)

    # Konflikt: der neue Stand der anderen kommt ebenfalls bereinigt.
    seite.refresh_from_db()
    speichern(
        seite, betreuung, titel="A", inhalt="<p>Von Bernd</p>", schlagworte=[], bereich=None,
        nur_betreuung=False, basis_stand_id=erster.pk,
    )  # fmt: skip
    seite.refresh_from_db()
    Stand.objects.filter(pk=seite.aktueller_stand_id).update(inhalt=BOESE)
    seite.aktueller_stand_id = erster.pk
    url = reverse("seiten:bearbeiten", args=[seite.pk])
    antwort = client_kollegin.post(url, _formular(seite, inhalt="<p>Von Anna</p>"))
    assert antwort.status_code == 409
    _ohne_boeses(antwort.content.decode())


def test_filter_bereinigt():
    from django.template import Context, Template

    html = Template("{% load seiten_html %}{{ x|bereinigt }}").render(Context({"x": BOESE}))
    assert html.startswith("<p>Text</p>")
    _ohne_boeses(html)


# --- Neugestaltung: Bereiche und Bereich ---------------------------------------


def _rand(html: str) -> str:
    return html.split('<aside class="raster__rand"', 1)[1]


def test_bereich_rand_neue_seite_hier_und_andere(client_kollegin, bereich, zweiter_bereich):
    html = client_kollegin.get(reverse("seiten:bereich", args=[bereich.pk])).content.decode()
    rand = _rand(html)
    assert f"?bereich={bereich.pk}" in rand and zweiter_bereich.name in rand
    assert bereich.name not in rand
    assert "farbpunkt--" in rand


def test_bereich_datum_vorn(client_kollegin, protokoll_mit_datum):
    url = reverse("seiten:bereich", args=[protokoll_mit_datum.bereich_id])
    html = client_kollegin.get(url).content.decode()
    zeile = html.split(protokoll_mit_datum.titel, 1)[0].rsplit("<li", 1)[1]
    assert "<time" in zeile and 'datetime="2026-12-03"' in zeile


def test_bereiche_als_liste_mit_farbpunkt_und_anzahl(client_kollegin, seite_in_bereich):
    html = client_kollegin.get(reverse("seiten:bereiche")).content.decode()
    haupt = html.split('<aside class="raster__rand"', 1)[0]
    assert 'class="kachel' not in html
    assert "farbpunkt--pfirsich" in haupt and "1 Seite" in haupt
    assert reverse("seiten:neu") in _rand(html)


# --- Neugestaltung: Seite ansehen, Bearbeiten, Neue Seite ----------------------


@pytest.fixture
def seite_mit_text(kollegin):
    return anlegen(
        kollegin, "Regenpause", "<h2>Wann?</h2><p>Bei Regen bleiben alle drinnen.</p>",
        schlagworte=["Pause", "Aufsicht"],
    )  # fmt: skip


@pytest.fixture
def seite_mit_anhang(seite_mit_text, kollegin, settings, tmp_path):
    from django.core.files.uploadedfile import SimpleUploadedFile

    from seiten import anhaenge
    from seiten.models import Anhang

    settings.MEDIA_ROOT = tmp_path
    anhaenge.hochladen(
        seite_mit_text, kollegin, SimpleUploadedFile("Regenplan.txt", b"Plan", "text/plain")
    )
    Anhang.objects.create(
        seite=seite_mit_text, art="nextcloud", name="Spieleliste.docx",
        nextcloud_pfad="Kollegium/Spieleliste.docx", hochgeladen_von=kollegin,
    )  # fmt: skip
    return seite_mit_text


def _ansehen(client, seite) -> str:
    return client.get(reverse("seiten:ansehen", args=[seite.pk])).content.decode()


def test_aktionen_vor_text_und_rand_nach_inhalt(client_kollegin, seite_mit_text):
    html = _ansehen(client_kollegin, seite_mit_text)
    text, rand = html.index('class="text"'), html.index('class="raster__rand"')
    assert html.index("Bearbeiten") < text < rand
    haupt = html.split('<aside class="raster__rand"', 1)[0].split("<main", 1)[1]
    assert 'class="karte"' not in haupt


def test_dateien_schlagworte_verwandte_im_rand(client_kollegin, seite_mit_anhang, kollegin):
    ziel = anlegen(kollegin, "Hofpause", "<p>x</p>")
    speichern(
        seite_mit_anhang, kollegin, titel=seite_mit_anhang.titel,
        inhalt=f'<p><a href="/seiten/{ziel.pk}/">Hof</a></p>',
        schlagworte=seite_mit_anhang.schlagworte, bereich=None, nur_betreuung=False,
        basis_stand_id=seite_mit_anhang.aktueller_stand_id,
    )  # fmt: skip
    html = _ansehen(client_kollegin, seite_mit_anhang)
    haupt, rand = html.split('<aside class="raster__rand"', 1)
    for text in ("Regenplan.txt", "Spieleliste.docx", "data-vorschau", "Pause", "Hofpause"):
        assert text in rand and text not in haupt.split("<main", 1)[1], text
    for titel in ("Dateien", "Schlagworte", "Verwandte Seiten"):
        assert re.search(rf'class="rand-abschnitt__titel"[^>]*>{titel}<', rand), titel


def test_dateien_im_rand_mit_abstand(client_kollegin, seite_mit_anhang):
    rand = _ansehen(client_kollegin, seite_mit_anhang).split('<aside class="raster__rand"', 1)[1]
    assert "Hochladen" in rand and "Nextcloud" in rand
    assert re.search(
        r'class="knopfreihe[^"]*"[^>]*>(?:(?!</div>).)*Hochladen(?:(?!</div>).)*Nextcloud',
        rand,
        re.S,
    )


def test_knoepfe_nur_einmal(client_kollegin, seite_mit_text):
    """Hauptaktionen stehen zweimal im HTML, sichtbar aber je Breite genau einmal:
    am Handy unter dem Titel (.nur-schmal), ab 64rem oben in der Randspalte (.nur-breit)."""
    html = _ansehen(client_kollegin, seite_mit_text)
    haupt, rand = html.split('<aside class="raster__rand"', 1)
    reihen = re.findall(r'<div class="knopfreihe seite__aktionen ([\w-]+)">(.*?)</div>', html, re.S)
    for name in ("seiten:bearbeiten", "seiten:beschluss_eintragen"):
        url = reverse(name, args=[seite_mit_text.pk])
        assert html.count(f'href="{url}"') == 2
        assert [k for k, inhalt in reihen if url in inhalt] == ["nur-schmal", "nur-breit"]
        assert url in haupt.split('class="knopfreihe seite__aktionen nur-schmal"', 1)[1]
        assert rand.split("</aside>")[0].count(url) == 1


def test_bearbeiten_felder_links_speichern_rechts(client_kollegin, seite_mit_text):
    html = client_kollegin.get(
        reverse("seiten:bearbeiten", args=[seite_mit_text.pk])
    ).content.decode()
    rand = html.index('class="raster__rand"')
    speichern_knopf = re.search(
        r'<button class="knopf" type="submit" form="([\w-]+)"[^>]*>.*?Speichern', html, re.S
    )
    assert html.index('name="inhalt"') < rand < speichern_knopf.start()
    # Ohne JavaScript: der Knopf gehört über form="…" zum Formular mit den Feldern.
    formular = re.search(rf'<form id="{speichern_knopf.group(1)}" method="post"[^>]*>', html)
    assert formular and formular.start() < html.index('name="inhalt"') < rand
    rest = html[rand:]
    assert 'id="anhaenge"' in rest and 'id="verwandt-hand"' in rest and "Seite löschen" in rest


def test_neu_felder_links_bereich_dateien_anlegen_rechts(client_kollegin):
    html = client_kollegin.get(reverse("seiten:neu"), {"vorlage": ""}).content.decode()
    form = html.index('<form method="post" enctype="multipart/form-data"')
    rand = html.index('<aside class="raster__rand"')
    ende = html.index("</form>", rand)
    assert form < html.index('name="inhalt"') < rand
    for teil in ('name="bereich"', 'name="dateien"', 'id="nc-auswahl"', "Seite anlegen"):
        assert rand < html.index(teil) < ende, teil


# --- Neugestaltung: Verlauf, Stand, Konflikt, Konto ---------------------------


def test_verlauf_breit(client_kollegin, seite_mit_text):
    html = client_kollegin.get(reverse("seiten:verlauf", args=[seite_mit_text.pk])).content.decode()
    assert "raster--breit" in html and "raster__rand" not in html
    stand = reverse("seiten:stand", args=[seite_mit_text.pk, seite_mit_text.aktueller_stand_id])
    assert stand in html


def test_stand_knoepfe_ueber_dem_text(client_kollegin, seite_mit_text, kollegin):
    alt = seite_mit_text.aktueller_stand_id
    speichern(
        seite_mit_text, kollegin, titel="Regenpause", inhalt="<p>Neu</p>", schlagworte=[],
        bereich=None, nur_betreuung=False, basis_stand_id=alt,
    )  # fmt: skip
    url = reverse("seiten:stand", args=[seite_mit_text.pk, alt])
    html = client_kollegin.get(url).content.decode()
    assert "raster--breit" in html and "raster__rand" not in html
    assert html.index("Diesen Stand wiederherstellen") < html.index('class="text"')


def test_konflikt_knoepfe_vor_der_gegenueberstellung(client_kollegin, kollegin, betreuung):
    seite = anlegen(kollegin, "Plan", "<p>Anfang</p>")
    alt = _konflikt_herbeifuehren(seite, betreuung)
    antwort = client_kollegin.post(
        reverse("seiten:bearbeiten", args=[seite.pk]),
        {"titel": "Plan", "inhalt": "<p>Meins</p>", "schlagworte": "", "basis_stand_id": alt},
    )
    assert antwort.status_code == 409
    html = antwort.content.decode()
    assert "raster--breit" in html and "raster__rand" not in html
    vergleich = html.index('class="vergleich"')
    assert html.index("Meine Änderungen trotzdem speichern") < vergleich
    assert html.index("Verwerfen und neuen Stand ansehen") < vergleich


def test_konto_ohne_inline_style(client_kollegin):
    for name in ("kern:konto", "kern:passwort_aendern"):
        html = client_kollegin.get(reverse(name)).content.decode()
        assert 'style="' not in html.split("<main", 1)[1], name
        assert 'class="kopf__nav"' in html, name  # volle Kopfleiste
