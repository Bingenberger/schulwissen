import html
import re

from django.test import Client
from django.urls import reverse

from arbeitsplan.dienste import vorhaben_anlegen
from arbeitsplan.models import Planseite, Steckbrief
from kern import zusatz
from seiten.models import Seite
from suche.dienste import suchen

NEU = reverse("arbeitsplan:vorhaben_neu", args=["deutsch"])


def _daten(**mehr) -> dict:
    daten = {"titel": "Gut ankommen!", "jahrgaenge": ["1", "2"]}
    daten.update(mehr)
    return daten


def _anlegen(client, **mehr) -> Seite:
    antwort = client.post(NEU, _daten(**mehr))
    assert antwort.status_code == 302, antwort.content.decode()[:2000]
    seite = Seite.objects.get(planseite__art="vorhaben", titel=mehr.get("titel", "Gut ankommen!"))
    assert antwort.url == reverse("arbeitsplan:vorhaben", args=[seite.pk])
    return seite


def _formular_daten(seite, **aenderung) -> dict:
    """Alle Felder so, wie das Bearbeitungsformular sie gerade schicken würde."""
    sb = Steckbrief.objects.get(seite=seite)
    seite.refresh_from_db()
    daten = {
        "titel": seite.titel,
        "jahrgaenge": [str(j) for j in sb.jahrgaenge],
        "zeitumfang": "" if sb.zeitumfang is None else str(sb.zeitumfang),
        "quartal": sb.quartal,
        "rhythmus": sb.rhythmus,
        "waechst_mit": sb.waechst_mit,
        "zugaenge": sb.zugaenge,
        "materialien": sb.materialien,
        "leistung": sb.leistung,
        "kooperation_faecher": list(sb.kooperation_faecher),
        "kooperation_text": sb.kooperation_text,
        "schlagworte": ", ".join(seite.schlagworte),
        "inhalt": seite.inhalt,
        "basis_stand_id": str(seite.aktueller_stand_id),
    }
    if sb.ritual:
        daten["ritual"] = "on"
    for k in sb.schwerpunkt:
        daten[f"k_{k}"] = "s"
    for k in sb.beruehrt:
        daten[f"k_{k}"] = "b"
    daten.update(aenderung)
    return daten


def test_vorhaben_anlegen_minimal(client_kollegin, arbeitsplan_an):
    formular = client_kollegin.get(NEU)
    assert formular.status_code == 200
    seite = _anlegen(client_kollegin)
    sb = Steckbrief.objects.get(seite=seite)
    assert sb.jahrgaenge == [1, 2]
    assert seite.bereich_id == arbeitsplan_an.bereich_id
    assert seite.nur_betreuung is False
    planseite = seite.planseite
    assert planseite.plan == arbeitsplan_an and planseite.art == "vorhaben"
    # Der erste Stand trägt schon den Steckbrief.
    assert seite.aktueller_stand.zusatzdaten["arbeitsplan"]["jahrgaenge"] == [1, 2]

    zweite = _anlegen(client_kollegin, titel="Die Idee auf dem Papier")
    assert zweite.planseite.reihenfolge == planseite.reihenfolge + 1

    # Der Kern leitet auf die eigenen Seiten um.
    ansehen = client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk]))
    assert ansehen.status_code == 302
    assert ansehen.url == reverse("arbeitsplan:vorhaben", args=[seite.pk])
    bearbeiten = client_kollegin.get(reverse("seiten:bearbeiten", args=[seite.pk]))
    assert bearbeiten.status_code == 302
    assert bearbeiten.url == reverse("arbeitsplan:vorhaben_bearbeiten", args=[seite.pk])

    inhalt = client_kollegin.get(reverse("arbeitsplan:vorhaben", args=[seite.pk])).content.decode()
    assert "Gut ankommen!" in inhalt and "SEP (1/2)" in inhalt
    assert "Arbeitsplan Deutsch" in inhalt
    assert reverse("seiten:verlauf", args=[seite.pk]) in inhalt
    assert reverse("arbeitsplan:vorhaben_bearbeiten", args=[seite.pk]) in inhalt
    assert "In den Papierkorb" in inhalt

    # Ausgeschaltet: nicht da.
    zusatz.schalten("arbeitsplaene", False)
    for url in (
        NEU,
        reverse("arbeitsplan:vorhaben", args=[seite.pk]),
        reverse("arbeitsplan:vorhaben_bearbeiten", args=[seite.pk]),
    ):
        assert client_kollegin.get(url).status_code == 404, url


def test_ohne_jahrgang_fehler(client_kollegin, arbeitsplan_an):
    antwort = client_kollegin.post(NEU, {"titel": "Ohne Jahrgang"})
    assert antwort.status_code == 200
    assert "Bitte wähle mindestens einen Jahrgang." in antwort.content.decode()
    assert not Seite.objects.filter(titel="Ohne Jahrgang").exists()


def test_kompetenzen_schwerpunkt_und_beruehrt(client_kollegin, arbeitsplan_an):
    formular = client_kollegin.get(NEU).content.decode()
    assert 'name="k_SZ1.01D"' in formular
    assert 'data-stufe="S"' in formular

    seite = _anlegen(client_kollegin, **{"k_SZ1.01D": "s", "k_SZ1.03S": "b", "k_LE1.04D": ""})
    sb = Steckbrief.objects.get(seite=seite)
    assert sb.schwerpunkt == ["SZ1.01D"]
    assert sb.beruehrt == ["SZ1.03S"]

    inhalt = client_kollegin.get(reverse("arbeitsplan:vorhaben", args=[seite.pk])).content.decode()
    assert "KB 1: Sprechen und Zuhören" in inhalt
    assert "Die Schülerinnen und Schüler …" in inhalt
    assert "sprechen angemessen hinsichtlich des Adressatenkreises und des Inhaltes" in inhalt
    assert "formulieren eigene Gesprächsbeiträge unter Einhaltung" in inhalt
    assert "berührt" in inhalt

    # Bearbeiten zeigt die Auswahl vorbelegt.
    bearbeiten = client_kollegin.get(
        reverse("arbeitsplan:vorhaben_bearbeiten", args=[seite.pk])
    ).content.decode()
    assert 'name="k_SZ1.01D" value="s" checked' in bearbeiten
    assert 'name="k_SZ1.03S" value="b" checked' in bearbeiten


def test_ritual_felder(client_kollegin, arbeitsplan_an):
    seite = _anlegen(
        client_kollegin,
        titel="Lust auf Lesen!",
        ritual="on",
        rhythmus="wöchentlich",
        quartal="Q1",
        waechst_mit="<p>Erst vorlesen, dann selbst lesen.</p>",
    )
    sb = Steckbrief.objects.get(seite=seite)
    assert sb.ritual is True and sb.rhythmus == "wöchentlich" and sb.quartal == ""
    inhalt = client_kollegin.get(reverse("arbeitsplan:vorhaben", args=[seite.pk])).content.decode()
    assert "wöchentlich" in inhalt and "Ritual" in inhalt
    assert "Erst vorlesen, dann selbst lesen." in inhalt

    # Ohne Ritual fallen Rhythmus und „So wächst es mit“ weg.
    url = reverse("arbeitsplan:vorhaben_bearbeiten", args=[seite.pk])
    daten = _formular_daten(seite, quartal="Q2")
    del daten["ritual"]
    assert client_kollegin.post(url, daten).status_code == 302
    sb.refresh_from_db()
    assert (sb.ritual, sb.rhythmus, sb.waechst_mit, sb.quartal) == (False, "", "", "Q2")


def test_nur_steckbrief_geaendert_neuer_stand_und_konflikt(
    client_kollegin, kollegin, arbeitsplan_an
):
    seite = _anlegen(client_kollegin, zeitumfang="10")
    url = reverse("arbeitsplan:vorhaben_bearbeiten", args=[seite.pk])
    b = Client()
    b.force_login(kollegin)
    assert client_kollegin.get(url).status_code == 200
    assert b.get(url).status_code == 200
    daten_a = _formular_daten(seite, zeitumfang="15")
    daten_b = _formular_daten(seite, zugaenge="<p>Von B</p>", **{"k_SZ1.01D": "s"})
    assert daten_a["basis_stand_id"] == daten_b["basis_stand_id"]

    staende = seite.staende.count()
    assert client_kollegin.post(url, daten_a).status_code == 302
    assert seite.staende.count() == staende + 1  # nur der Steckbrief hat sich geändert

    antwort = b.post(url, daten_b)
    # Wie bei Kapiteln und Seiten antwortet der Konflikt mit 409.
    assert antwort.status_code == 409
    inhalt = antwort.content.decode()
    assert "inzwischen geändert" in inhalt
    assert "Von B" in inhalt and "ca. 15 Std." in inhalt
    assert f'action="{url}"' in inhalt
    sb = Steckbrief.objects.get(seite=seite)
    assert sb.zeitumfang == 15 and sb.zugaenge == ""

    # „Trotzdem speichern“ schickt alle Felder noch einmal, Kompetenzen eingeschlossen.
    formular = inhalt[inhalt.index(f'action="{url}"') :]
    versteckt = re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', formular)
    nochmal: dict[str, list[str]] = {}
    for name, wert in versteckt:
        nochmal.setdefault(name, []).append(html.unescape(wert))
    assert nochmal["trotzdem"] == ["1"]
    assert b.post(url, nochmal).status_code == 302
    sb.refresh_from_db()
    assert sb.zugaenge == "<p>Von B</p>" and sb.zeitumfang == 10 and sb.jahrgaenge == [1, 2]
    assert sb.schwerpunkt == ["SZ1.01D"]

    # Speichern ohne Änderung erzeugt keinen neuen Stand.
    staende = seite.staende.count()
    assert client_kollegin.post(url, _formular_daten(seite)).status_code == 302
    assert seite.staende.count() == staende


def test_wiederherstellen_holt_steckbrief(client_kollegin, arbeitsplan_an):
    seite = _anlegen(
        client_kollegin, jahrgaenge=["1"], zugaenge="<p>Erzählkreis</p>", **{"k_SZ1.01D": "s"}
    )
    alt = seite.aktueller_stand
    url = reverse("arbeitsplan:vorhaben_bearbeiten", args=[seite.pk])
    daten = _formular_daten(
        seite, jahrgaenge=["3", "4"], zugaenge="<p>Lesetagebuch</p>",
        **{"k_SZ1.01D": "", "k_LE1.04D": "s"},
    )  # fmt: skip
    assert client_kollegin.post(url, daten).status_code == 302
    sb = Steckbrief.objects.get(seite=seite)
    assert sb.jahrgaenge == [3, 4] and sb.schwerpunkt == ["LE1.04D"]

    antwort = client_kollegin.post(reverse("seiten:wiederherstellen", args=[seite.pk, alt.pk]))
    assert antwort.status_code == 302
    sb.refresh_from_db()
    assert sb.jahrgaenge == [1]
    assert sb.schwerpunkt == ["SZ1.01D"]
    assert sb.zugaenge == "<p>Erzählkreis</p>"

    stand = client_kollegin.get(reverse("seiten:stand", args=[seite.pk, alt.pk])).content.decode()
    assert "Jg. 1" in stand and "3/4" not in stand
    assert "Erzählkreis" in stand


def test_unbekannte_kompetenz_bleibt(client_kollegin, arbeitsplan_an):
    seite = _anlegen(client_kollegin)
    sb = Steckbrief.objects.get(seite=seite)
    sb.schwerpunkt = ["XX9.99Z", "SZ1.01D"]
    sb.save()
    ansicht = client_kollegin.get(reverse("arbeitsplan:vorhaben", args=[seite.pk]))
    assert ansicht.status_code == 200
    assert "Unbekannte Kompetenz XX9.99Z" in ansicht.content.decode()

    url = reverse("arbeitsplan:vorhaben_bearbeiten", args=[seite.pk])
    assert client_kollegin.get(url).status_code == 200
    daten = _formular_daten(seite, zeitumfang="5")
    del daten["k_XX9.99Z"]
    assert client_kollegin.post(url, daten).status_code == 302
    sb.refresh_from_db()
    assert "XX9.99Z" in sb.schwerpunkt and "SZ1.01D" in sb.schwerpunkt
    assert sb.zeitumfang == 5


def test_suche_findet_vorhaben_ueber_kompetenz_und_zugaenge(kollegin, arbeitsplan_an):
    seite = vorhaben_anlegen(
        arbeitsplan_an,
        kollegin,
        {
            "titel": "Geschichten erzählen",
            "jahrgaenge": [1, 2],
            "zugaenge": "<p>Wir erzählen mit dem Kamishibai.</p>",
            "beruehrt": ["SZ1.03S"],
        },
    )
    assert [t.titel for t in suchen(kollegin, "Kamishibai")] == [seite.titel]
    assert seite.titel in [t.titel for t in suchen(kollegin, "Gesprächsbeiträge")]
    assert Planseite.objects.get(seite=seite).art == "vorhaben"


def test_kooperation_ohne_eigenes_fach(client_kollegin, arbeitsplan_an):
    formular = client_kollegin.get(NEU).content.decode()
    assert 'value="kunst"' in formular
    assert 'value="deutsch"' not in formular
    seite = _anlegen(client_kollegin, kooperation_faecher=["kunst", "musik"])
    assert Steckbrief.objects.get(seite=seite).kooperation_faecher == ["kunst", "musik"]
    inhalt = client_kollegin.get(reverse("arbeitsplan:vorhaben", args=[seite.pk])).content.decode()
    assert "fächerübergreifend (KU, MU)" in inhalt
    # Das eigene Fach lässt sich nicht unterschieben.
    daten = _daten(titel="Mit Deutsch", kooperation_faecher=["deutsch"])
    assert client_kollegin.post(NEU, daten).status_code == 200


def test_vorhaben_in_papierkorb_und_zurueck(client_kollegin, client_betreuung, arbeitsplan_an):
    seite = _anlegen(client_kollegin)
    antwort = client_kollegin.post(reverse("seiten:loeschen", args=[seite.pk]), follow=True)
    assert antwort.redirect_chain[-1][0] == reverse("arbeitsplan:uebersicht", args=["deutsch"])
    seite.refresh_from_db()
    assert seite.geloescht_am is not None
    assert client_kollegin.get(reverse("arbeitsplan:vorhaben", args=[seite.pk])).status_code == 410
    url = reverse("arbeitsplan:vorhaben_bearbeiten", args=[seite.pk])
    assert client_kollegin.get(url).status_code == 410

    antwort = client_betreuung.post(reverse("seiten:aus_papierkorb", args=[seite.pk]), follow=True)
    assert antwort.status_code == 200
    assert antwort.redirect_chain[-1][0] == reverse("arbeitsplan:vorhaben", args=[seite.pk])
    seite.refresh_from_db()
    assert seite.geloescht_am is None


def test_vorhaben_nur_fuer_sichtbare_seiten(
    client_kollegin, client_betreuung, kollegin, arbeitsplan_an
):
    # Wie Kapitel und Kern: was „Nur Betreuung“ ist, gibt es für das Kollegium nicht.
    seite = vorhaben_anlegen(arbeitsplan_an, kollegin, {"titel": "Intern", "jahrgaenge": [3]})
    Seite.objects.filter(pk=seite.pk).update(nur_betreuung=True)
    for name in ("arbeitsplan:vorhaben", "arbeitsplan:vorhaben_bearbeiten"):
        url = reverse(name, args=[seite.pk])
        assert client_kollegin.get(url).status_code == 404, name
        assert client_betreuung.get(url).status_code == 200, name
    # Im Papierkorb: für die Betreuung der Hinweis (410), fürs Kollegium weiter nichts.
    Seite.objects.filter(pk=seite.pk).update(geloescht_am="2026-12-01T10:00:00Z")
    url = reverse("arbeitsplan:vorhaben", args=[seite.pk])
    assert client_betreuung.get(url).status_code == 410
    assert client_kollegin.get(url).status_code == 404


def test_vorhaben_formular_breit(client_kollegin, arbeitsplan_an):
    """Neugestaltung: Formular mit Kompetenzauswahl in voller Breite, Speichern auch oben."""
    inhalt = client_kollegin.get(NEU).content.decode()
    assert "raster--breit" in inhalt and "raster__rand" not in inhalt
    reihe = re.search(
        r'<div class="titelzeile">\s*<h1[^>]*>.*?</h1>\s*<div class="knopfreihe">(.*?)</div>',
        inhalt,
        re.S,
    )
    assert reihe, "Titelzeile mit Knopfreihe fehlt"
    assert '<button class="knopf" type="submit" form="vorhabenformular">' in reihe.group(1)
    assert '<form id="vorhabenformular"' in inhalt
    assert reihe.end() < inhalt.index('class="ap-auswahl"')


def test_vorhaben_breit_aktionen_oben(client_kollegin, arbeitsplan_an):
    seite = _anlegen(client_kollegin)
    inhalt = client_kollegin.get(reverse("arbeitsplan:vorhaben", args=[seite.pk])).content.decode()
    assert "raster--breit" in inhalt and "raster__rand" not in inhalt
    reihe = re.search(
        r'<div class="titelzeile">\s*<h1[^>]*>.*?</h1>\s*<div class="knopfreihe">(.*?)</div>',
        inhalt,
        re.S,
    )
    assert reihe and reverse("arbeitsplan:vorhaben_bearbeiten", args=[seite.pk]) in reihe.group(1)
    assert reihe.end() < inhalt.index('class="karte ap-steckbrief"')
