import datetime
import re

from django.urls import reverse

from arbeitsplan.beschluss import beschliessen, siegel
from arbeitsplan.dienste import vorhaben_anlegen, vorhaben_speichern
from arbeitsplan.lehrplan import kompetenzen
from arbeitsplan.models import Gesamtbeschluss, Planseite
from kern import zusatz
from seiten import beschluesse as beschluss_dienst
from seiten import dienste as seiten_dienste
from seiten.models import Beschluss, Seite

DATUM = datetime.date(2026, 12, 10)


def _vorhaben(plan, nutzer, titel, jahrgaenge, **mehr):
    return vorhaben_anlegen(plan, nutzer, {"titel": titel, "jahrgaenge": jahrgaenge, **mehr})


def _kapitelseite(plan, schluessel) -> Seite:
    return Planseite.objects.get(plan=plan, art="kapitel", kapitel=schluessel).seite


def test_beschliessen_siegelt_alle_seiten(client_kollegin, arbeitsplan_an, gremium, kollegin):
    v1 = _vorhaben(arbeitsplan_an, kollegin, "Gut ankommen!", [1, 2])
    _vorhaben(arbeitsplan_an, kollegin, "Lust auf Lesen!", [1, 2, 3, 4], ritual=True)

    url = reverse("arbeitsplan:beschliessen", args=["deutsch"])
    assert client_kollegin.get(url).status_code == 200
    antwort = client_kollegin.post(
        url, {"gremium": gremium.pk, "datum": "2026-12-10", "protokoll_link": ""}
    )
    assert antwort.status_code == 302
    assert antwort.url == reverse("arbeitsplan:uebersicht", args=["deutsch"])

    gb = Gesamtbeschluss.objects.get()
    assert (gb.plan, gb.gremium, gb.datum) == (arbeitsplan_an, gremium, DATUM)
    assert gb.beschluesse.count() == 9
    assert Beschluss.objects.count() == 9
    for p in Planseite.objects.filter(plan=arbeitsplan_an).select_related("seite"):
        stand = beschluss_dienst.stand_fuer(p.seite)
        assert stand is not None and not stand.seitdem_geaendert

    # Die Seiten tragen ihr Siegel wie gewohnt.
    seite = client_kollegin.get(reverse("arbeitsplan:vorhaben", args=[v1.pk])).content.decode()
    assert "Beschlossen · Lehrerkonferenz 10.12.2026" in seite
    kapitel = client_kollegin.get(reverse("arbeitsplan:kapitel", args=["deutsch", "1"]))
    assert "Beschlossen · Lehrerkonferenz 10.12.2026" in kapitel.content.decode()

    uebersicht = client_kollegin.get(reverse("arbeitsplan:uebersicht", args=["deutsch"]))
    text = uebersicht.content.decode()
    assert "Beschlossen · Lehrerkonferenz 10.12.2026" in text
    assert "seitdem geändert" not in text


def test_beschliessen_formular_fehler(client_kollegin, arbeitsplan_an):
    url = reverse("arbeitsplan:beschliessen", args=["deutsch"])
    antwort = client_kollegin.post(url, {"gremium": "", "datum": ""})
    assert antwort.status_code == 200
    assert "Bitte wähle das Gremium aus." in antwort.content.decode()
    assert not Gesamtbeschluss.objects.exists()


def test_beschliessen_ueberspringt_papierkorb(kollegin, arbeitsplan_an, gremium):
    v1 = _vorhaben(arbeitsplan_an, kollegin, "A", [1])
    seiten_dienste.in_papierkorb(v1, kollegin)
    gb = beschliessen(arbeitsplan_an, kollegin, gremium=gremium, datum=DATUM)
    assert gb.beschluesse.count() == 7
    assert not Beschluss.objects.filter(seite=v1).exists()


def test_seitdem_geaendert(kollegin, arbeitsplan_an, gremium):
    v1 = _vorhaben(arbeitsplan_an, kollegin, "Eins", [1])
    v2 = _vorhaben(arbeitsplan_an, kollegin, "Zwei", [2])
    beschliessen(arbeitsplan_an, kollegin, gremium=gremium, datum=DATUM)
    s = siegel(arbeitsplan_an)
    assert s is not None and s.anzahl == 0

    vorhaben_speichern(
        v1, kollegin, {"titel": "Eins", "jahrgaenge": [1, 2]},
        basis_stand_id=v1.aktueller_stand_id, trotzdem=False,
    )  # fmt: skip
    v3 = _vorhaben(arbeitsplan_an, kollegin, "Drei", [3])
    seiten_dienste.in_papierkorb(v2, kollegin)

    s = siegel(arbeitsplan_an)
    assert [x.pk for x in s.geaendert] == [v1.pk]
    assert [x.pk for x in s.neu] == [v3.pk]
    assert [x.pk for x in s.geloescht] == [v2.pk]
    assert s.anzahl == 3


def test_siegel_ohne_beschluss(arbeitsplan_an):
    assert siegel(arbeitsplan_an) is None


def test_einzelbeschluss_aendert_plansiegel_nicht(kollegin, arbeitsplan_an, gremium):
    v1 = _vorhaben(arbeitsplan_an, kollegin, "Eins", [1])
    gb = beschliessen(arbeitsplan_an, kollegin, gremium=gremium, datum=DATUM)
    schulkonferenz = gremium.__class__.objects.get(name="Schulkonferenz")
    einzel = beschluss_dienst.eintragen(
        v1, kollegin, gremium=schulkonferenz, datum=datetime.date(2026, 12, 14)
    )

    s = siegel(arbeitsplan_an)
    assert s.beschluss == gb
    assert s.anzahl == 0
    assert beschluss_dienst.stand_fuer(v1).beschluss == einzel


def test_beschluesse_liste_eine_zeile(client_kollegin, arbeitsplan_an, gremium, kollegin):
    _vorhaben(arbeitsplan_an, kollegin, "Gut ankommen!", [1, 2])
    beschliessen(arbeitsplan_an, kollegin, gremium=gremium, datum=DATUM)

    text = client_kollegin.get(reverse("seiten:beschluesse")).content.decode()
    assert text.count("Arbeitsplan Deutsch") == 1
    assert reverse("arbeitsplan:uebersicht", args=["deutsch"]) in text
    assert "Rahmenbedingungen" not in text
    assert "Gut ankommen!" not in text
    assert "seit dem Beschluss geändert" not in text

    # Gefiltert nach einem anderen Gremium: keine Zeile.
    andere = gremium.__class__.objects.get(name="Schulkonferenz")
    gefiltert = client_kollegin.get(reverse("seiten:beschluesse"), {"gremium": andere.pk})
    assert "Arbeitsplan Deutsch" not in gefiltert.content.decode()
    gefiltert = client_kollegin.get(reverse("seiten:beschluesse"), {"gremium": gremium.pk})
    assert "Arbeitsplan Deutsch" in gefiltert.content.decode()

    zusatz.schalten("arbeitsplaene", False)
    text = client_kollegin.get(reverse("seiten:beschluesse")).content.decode()
    assert "Arbeitsplan Deutsch" not in text
    assert "Rahmenbedingungen" not in text


def test_beschluesse_liste_zeigt_aenderung(client_kollegin, arbeitsplan_an, gremium, kollegin):
    beschliessen(arbeitsplan_an, kollegin, gremium=gremium, datum=DATUM)
    _vorhaben(arbeitsplan_an, kollegin, "Neu", [1])
    text = client_kollegin.get(reverse("seiten:beschluesse")).content.decode()
    assert "Arbeitsplan Deutsch" in text
    assert "seit dem Beschluss geändert" in text


def test_uebersicht_zeigt_seitdem_geaendert(client_kollegin, arbeitsplan_an, gremium, kollegin):
    v1 = _vorhaben(arbeitsplan_an, kollegin, "Eins", [1])
    beschliessen(arbeitsplan_an, kollegin, gremium=gremium, datum=DATUM)
    seiten_dienste.in_papierkorb(v1, kollegin)
    _vorhaben(arbeitsplan_an, kollegin, "Zwei", [2])
    text = client_kollegin.get(reverse("arbeitsplan:uebersicht", args=["deutsch"])).content.decode()
    assert "seitdem geändert: 2" in text
    assert "Im Papierkorb" in text and "Neu" in text


def test_endgueltig_geloeschtes_vorhaben_bricht_nichts(
    client_betreuung, arbeitsplan_an, gremium, betreuung
):
    v1 = _vorhaben(arbeitsplan_an, betreuung, "Eins", [1])
    beschliessen(arbeitsplan_an, betreuung, gremium=gremium, datum=DATUM)
    assert client_betreuung.post(reverse("seiten:loeschen", args=[v1.pk])).status_code == 302
    antwort = client_betreuung.post(reverse("verwaltung:papierkorb_loeschen", args=[v1.pk]))
    assert antwort.status_code == 302
    assert not Seite.objects.filter(pk=v1.pk).exists()

    antwort = client_betreuung.get(reverse("arbeitsplan:uebersicht", args=["deutsch"]))
    assert antwort.status_code == 200
    text = antwort.content.decode()
    # Das beschlossene Vorhaben fehlt jetzt: Der Plan ist seitdem geändert.
    assert "seitdem geändert: 1" in text
    assert "Endgültig gelöscht" in text and "<li>Eins</li>" in text
    s = siegel(arbeitsplan_an)
    assert s.endgueltig_geloescht == ["Eins"] and s.anzahl == 1
    text = client_betreuung.get(reverse("seiten:beschluesse")).content.decode()
    assert "Arbeitsplan Deutsch" in text
    assert "seit dem Beschluss geändert" in text
    assert Gesamtbeschluss.objects.get().beschluesse.count() == 7


def test_druckansicht(client_kollegin, arbeitsplan_an, kollegin):
    k = kompetenzen("deutsch")[0]
    _vorhaben(arbeitsplan_an, kollegin, "Gut ankommen!", [1, 2], schwerpunkt=[k.id])
    _vorhaben(arbeitsplan_an, kollegin, "Lust auf Lesen!", [1, 2], ritual=True)
    kap1 = _kapitelseite(arbeitsplan_an, "1")
    seiten_dienste.speichern(
        kap1, kollegin, titel=kap1.titel, inhalt="<p>Unsere Schule<script>x</script></p>",
        schlagworte=[], bereich=kap1.bereich, nur_betreuung=False,
        basis_stand_id=kap1.aktueller_stand_id, trotzdem=False,
    )  # fmt: skip

    antwort = client_kollegin.get(reverse("arbeitsplan:drucken", args=["deutsch"]))
    assert antwort.status_code == 200
    text = antwort.content.decode()
    ueberschriften = re.findall(r'<h[123][^>]*class="ap-druck__kapitel"[^>]*>\s*([\d.]+) ', text)
    assert ueberschriften == ["1", "2", "2.1", "2.2", "2.3", "2.4", "2.5", "3", "4"]
    # Rituale zuerst, dann die Gruppen.
    assert text.index("Lust auf Lesen!") < text.index("Gut ankommen!")
    assert text.count('class="karte ap-steckbrief"') == 2
    assert k.text in text
    assert "Unsere Schule" in text
    assert "<script>x" not in text
    assert "aus anderen Fächern" not in text
    assert "{#" not in text
    assert 'class="ap-kapitel"' not in text  # keine Kapitelnavigation
    assert "kopf__suche" not in text
    assert "window.print()" in text

    uebersicht = client_kollegin.get(reverse("arbeitsplan:uebersicht", args=["deutsch"]))
    assert reverse("arbeitsplan:drucken", args=["deutsch"]) in uebersicht.content.decode()


def test_druckansicht_ohne_zusatz_404(client_kollegin, arbeitsplan_an):
    zusatz.schalten("arbeitsplaene", False)
    assert client_kollegin.get(reverse("arbeitsplan:drucken", args=["deutsch"])).status_code == 404
    url = reverse("arbeitsplan:beschliessen", args=["deutsch"])
    assert client_kollegin.get(url).status_code == 404


def test_einzelbeschluss_ueber_knopf(client_kollegin, arbeitsplan_an, gremium, kollegin):
    v1 = _vorhaben(arbeitsplan_an, kollegin, "Eins", [1])
    gb = beschliessen(arbeitsplan_an, kollegin, gremium=gremium, datum=DATUM)
    kap1 = _kapitelseite(arbeitsplan_an, "1")
    schulkonferenz = gremium.__class__.objects.get(name="Schulkonferenz")

    for seite, adresse in [
        (v1, reverse("arbeitsplan:vorhaben", args=[v1.pk])),
        (kap1, reverse("arbeitsplan:kapitel", args=["deutsch", "1"])),
    ]:
        eintragen = reverse("seiten:beschluss_eintragen", args=[seite.pk])
        assert f'href="{eintragen}"' in client_kollegin.get(adresse).content.decode()
        antwort = client_kollegin.post(
            eintragen, {"gremium": schulkonferenz.pk, "datum": "2026-12-14"}, follow=True
        )
        assert antwort.status_code == 200
        assert antwort.redirect_chain[-1][0] == adresse
        assert "Beschlossen · Schulkonferenz 14.12.2026" in antwort.content.decode()

    assert Beschluss.objects.filter(gremium=schulkonferenz).count() == 2
    s = siegel(arbeitsplan_an)
    assert s.beschluss == gb and s.anzahl == 0
    uebersicht = client_kollegin.get(reverse("arbeitsplan:uebersicht", args=["deutsch"]))
    text = uebersicht.content.decode()
    assert "Beschlossen · Lehrerkonferenz 10.12.2026" in text
    assert "window.print()" not in text  # gedruckt wird über die Druckansicht


def test_druck_unveraendert(client_kollegin, arbeitsplan_an):
    """Neugestaltung: Die Druckansicht bleibt ohne Kopfleiste und ohne Randspalte."""
    text = client_kollegin.get(reverse("arbeitsplan:drucken", args=["deutsch"])).content.decode()
    assert "kopf__nav" not in text
    assert "raster__rand" not in text
    assert 'class="rahmen inhalt ap-druck"' in text
    assert 'class="ap-druck__werkzeuge"' in text


def test_beschliessen_mit_randspalte(client_kollegin, arbeitsplan_an):
    """Formularfelder links, Bestätigung rechts; der Knopf gehört über form= zum Formular."""
    url = reverse("arbeitsplan:beschliessen", args=["deutsch"])
    text = client_kollegin.get(url).content.decode()
    assert '<form id="planbeschluss"' in text
    rand = text[text.index('class="raster__rand"') :]
    assert text.index('<form id="planbeschluss"') < text.index('class="raster__rand"')
    assert re.search(r'<button class="knopf" type="submit" form="planbeschluss">', rand)
    assert reverse("arbeitsplan:uebersicht", args=["deutsch"]) in rand  # Abbrechen
