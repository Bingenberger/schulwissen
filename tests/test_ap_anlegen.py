import re
import threading

import pytest
from django.db import connection
from django.urls import reverse

from arbeitsplan.dienste import plan_anlegen
from arbeitsplan.gliederung import KAPITEL
from arbeitsplan.models import Arbeitsplan, Planseite
from kern import zusatz
from seiten import dienste as seiten_dienste
from seiten.models import Bereich

ALLE = ["1", "2.2", "2.3", "2.4", "2.5", "3", "4"]


def _kapitelseite(plan, schluessel):
    return Planseite.objects.select_related("seite").get(plan=plan, kapitel=schluessel).seite


def test_anlegen_legt_alle_kapitel_an(kollegin, betreuung):
    plan, neu = plan_anlegen("deutsch", betreuung)
    assert neu == ALLE
    assert plan.fach == "deutsch"
    assert plan.bereich.name == "Arbeitsplan Deutsch"
    assert plan.bereich.eltern.name == "Arbeitspläne"
    assert plan.bereich.eltern.eltern is None
    kapitel = list(plan.planseiten.order_by("reihenfolge"))
    assert [p.kapitel for p in kapitel] == ALLE
    assert all(p.art == "kapitel" for p in kapitel)
    assert [p.seite.titel for p in kapitel] == [f"{k.schluessel} {k.titel}" for k in KAPITEL]
    assert all(p.seite.bereich_id == plan.bereich_id for p in kapitel)
    assert all(p.seite.aktueller_stand_id for p in kapitel)
    assert "Wann bzw. bis wann?" in _kapitelseite(plan, "4").inhalt
    assert _kapitelseite(plan, "1").inhalt == ""
    # Ein zweites Fach nutzt denselben Oberbereich.
    mathe, _ = plan_anlegen("mathematik", kollegin)
    assert mathe.bereich.eltern_id == plan.bereich.eltern_id
    assert Bereich.objects.filter(name="Arbeitspläne").count() == 1


def test_anlegen_unbekanntes_fach(betreuung):
    with pytest.raises(ValueError):
        plan_anlegen("latein", betreuung)
    assert not Arbeitsplan.objects.exists()


def test_anlegen_ist_wiederholbar_und_repariert(betreuung):
    plan, _ = plan_anlegen("deutsch", betreuung)
    zweit, neu = plan_anlegen("deutsch", betreuung)
    assert zweit.pk == plan.pk and neu == []
    seiten_dienste.endgueltig_loeschen(_kapitelseite(plan, "2.3"))
    _, neu = plan_anlegen("deutsch", betreuung)
    assert neu == ["2.3"]
    assert Arbeitsplan.objects.count() == 1
    assert Bereich.objects.filter(name="Arbeitsplan Deutsch").count() == 1
    assert plan.planseiten.filter(art="kapitel").count() == len(ALLE)


def test_anlegen_gleichzeitig_ergibt_einen_plan(transactional_db, betreuung):
    start = threading.Barrier(2)
    fehler: list[BaseException] = []

    def lauf():
        try:
            start.wait()
            plan_anlegen("deutsch", betreuung)
        except BaseException as e:  # noqa: BLE001 – der Test wertet es aus
            fehler.append(e)
        finally:
            connection.close()

    threads = [threading.Thread(target=lauf) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert fehler == []
    assert Arbeitsplan.objects.count() == 1
    plan = Arbeitsplan.objects.get()
    for k in ALLE:
        assert Planseite.objects.filter(plan=plan, art="kapitel", kapitel=k).count() == 1
    assert Bereich.objects.filter(name="Arbeitspläne").count() == 1
    assert Bereich.objects.filter(name="Arbeitsplan Deutsch").count() == 1


def test_einrichten_nur_betreuung(client_kollegin, client_betreuung):
    zusatz.schalten("arbeitsplaene", True)
    url = reverse("arbeitsplan:einrichten")
    assert client_kollegin.get(url).status_code == 403
    assert client_kollegin.post(reverse("arbeitsplan:anlegen", args=["deutsch"])).status_code == 403
    assert not Arbeitsplan.objects.exists()

    inhalt = client_betreuung.get(url).content.decode()
    assert inhalt.count("Arbeitsplan anlegen") == 10
    assert "Arbeitsplan prüfen" not in inhalt

    antwort = client_betreuung.post(reverse("arbeitsplan:anlegen", args=["deutsch"]))
    assert antwort.status_code == 302
    assert Arbeitsplan.objects.filter(fach="deutsch").exists()
    inhalt = client_betreuung.get(url).content.decode()
    assert inhalt.count("Arbeitsplan prüfen") == 1
    assert inhalt.count("Arbeitsplan anlegen") == 9

    inhalt = client_betreuung.post(
        reverse("arbeitsplan:anlegen", args=["deutsch"]), follow=True
    ).content.decode()
    assert "Alles vollständig." in inhalt
    plan = Arbeitsplan.objects.get(fach="deutsch")
    seiten_dienste.endgueltig_loeschen(_kapitelseite(plan, "2.3"))
    inhalt = client_betreuung.post(
        reverse("arbeitsplan:anlegen", args=["deutsch"]), follow=True
    ).content.decode()
    assert "Ergänzt: Kapitel 2.3" in inhalt

    assert client_betreuung.get(reverse("arbeitsplan:anlegen", args=["deutsch"])).status_code == 405
    assert client_betreuung.post(reverse("arbeitsplan:anlegen", args=["latein"])).status_code == 404


def test_aus_404(client_betreuung, arbeitsplan_an):
    seite = _kapitelseite(arbeitsplan_an, "1")
    urls = [
        reverse("arbeitsplan:liste"),
        reverse("arbeitsplan:einrichten"),
        reverse("arbeitsplan:uebersicht", args=["deutsch"]),
        reverse("arbeitsplan:kapitel", args=["deutsch", "1"]),
        reverse("arbeitsplan:kapitel_bearbeiten", args=["deutsch", "1"]),
    ]
    for url in urls:
        assert client_betreuung.get(url).status_code == 200, url
    zusatz.schalten("arbeitsplaene", False)
    for url in urls:
        assert client_betreuung.get(url).status_code == 404, url
    anlegen = reverse("arbeitsplan:anlegen", args=["deutsch"])
    assert client_betreuung.post(anlegen).status_code == 404
    assert client_betreuung.get(reverse("seiten:ansehen", args=[seite.pk])).status_code == 404
    bereich = reverse("seiten:bereich", args=[arbeitsplan_an.bereich_id])
    assert client_betreuung.get(bereich).status_code == 404
    zusatz.schalten("arbeitsplaene", True)
    assert client_betreuung.get(reverse("seiten:ansehen", args=[seite.pk])).status_code == 302


def test_kapitel_ansehen_bearbeiten(client_kollegin, arbeitsplan_an):
    plan = arbeitsplan_an
    seite = _kapitelseite(plan, "2.2")
    kapitel_url = reverse("arbeitsplan:kapitel", args=["deutsch", "2.2"])
    bearbeiten_url = reverse("arbeitsplan:kapitel_bearbeiten", args=["deutsch", "2.2"])

    antwort = client_kollegin.get(reverse("seiten:ansehen", args=[seite.pk]))
    assert antwort.status_code == 302 and antwort.url == kapitel_url
    antwort = client_kollegin.get(reverse("seiten:bearbeiten", args=[seite.pk]))
    assert antwort.status_code == 302 and antwort.url == bearbeiten_url

    inhalt = client_kollegin.get(kapitel_url).content.decode()
    assert seite.titel in inhalt
    assert KAPITEL[1].hinweis[:40] in inhalt
    assert '<details class="ap-hinweis" open>' in inhalt  # leeres Kapitel: Hinweis offen
    assert "Arbeitsplan Deutsch" in inhalt
    assert reverse("seiten:verlauf", args=[seite.pk]) in inhalt
    assert bearbeiten_url in inhalt

    formular = client_kollegin.get(bearbeiten_url).content.decode()
    assert 'name="titel"' not in formular
    assert 'name="bereich"' not in formular
    assert "In den Papierkorb" not in formular

    antwort = client_kollegin.post(
        bearbeiten_url,
        {
            "inhalt": "<p>Wir arbeiten offen.</p>",
            "schlagworte": "Didaktik",
            "basis_stand_id": seite.aktueller_stand_id,
        },
    )
    assert antwort.status_code == 302 and antwort.url == kapitel_url
    seite.refresh_from_db()
    assert seite.inhalt == "<p>Wir arbeiten offen.</p>"
    assert seite.titel == f"2.2 {KAPITEL[1].titel}"
    assert seite.bereich_id == plan.bereich_id
    assert seite.schlagworte == ["Didaktik"]
    assert seite.staende.count() == 2
    inhalt = client_kollegin.get(kapitel_url).content.decode()
    assert "Wir arbeiten offen." in inhalt
    assert '<details class="ap-hinweis">' in inhalt  # mit Text: Hinweis zugeklappt

    assert client_kollegin.post(reverse("seiten:loeschen", args=[seite.pk])).status_code == 403
    seite.refresh_from_db()
    assert seite.geloescht_am is None

    bereiche = client_kollegin.get(reverse("seiten:bereiche")).content.decode()
    assert "Arbeitsplan Deutsch" not in bereiche
    assert seite.titel not in bereiche

    antwort = client_kollegin.get(reverse("seiten:bereich", args=[plan.bereich_id]))
    assert antwort.status_code == 302
    assert antwort.url == reverse("arbeitsplan:uebersicht", args=["deutsch"])
    antwort = client_kollegin.get(reverse("seiten:bereich", args=[plan.bereich.eltern_id]))
    assert antwort.status_code == 302 and antwort.url == reverse("arbeitsplan:liste")


def test_kapitel_konflikt(client_kollegin, betreuung, arbeitsplan_an):
    seite = _kapitelseite(arbeitsplan_an, "1")
    alt = seite.aktueller_stand_id
    seiten_dienste.speichern(
        seite, betreuung, titel=seite.titel, inhalt="<p>Von Bernd</p>", schlagworte=[],
        bereich=seite.bereich, nur_betreuung=False, basis_stand_id=alt,
    )  # fmt: skip
    url = reverse("arbeitsplan:kapitel_bearbeiten", args=["deutsch", "1"])
    antwort = client_kollegin.post(url, {"inhalt": "<p>Von Anna</p>", "basis_stand_id": alt})
    assert antwort.status_code == 409
    inhalt = antwort.content.decode()
    assert "Von Bernd" in inhalt and "Von Anna" in inhalt
    assert f'action="{url}"' in inhalt
    seite.refresh_from_db()
    assert seite.inhalt == "<p>Von Bernd</p>"


def test_unbekanntes_kapitel_und_fach_404(client_kollegin, arbeitsplan_an):
    for url in (
        reverse("arbeitsplan:kapitel", args=["deutsch", "9"]),
        reverse("arbeitsplan:uebersicht", args=["musik"]),
        reverse("arbeitsplan:kapitel", args=["musik", "1"]),
        reverse("arbeitsplan:uebersicht", args=["latein"]),
    ):
        assert client_kollegin.get(url).status_code == 404, url


def test_uebersicht_zeigt_kapitel(client_kollegin, arbeitsplan_an):
    url = reverse("arbeitsplan:uebersicht", args=["deutsch"])
    inhalt = client_kollegin.get(url).content.decode()
    assert "Arbeitsplan Deutsch" in inhalt
    for k in ALLE:
        assert reverse("arbeitsplan:kapitel", args=["deutsch", k]) in inhalt


def test_liste_leer_und_gefuellt(client_kollegin, kollegin):
    zusatz.schalten("arbeitsplaene", True)
    inhalt = client_kollegin.get(reverse("arbeitsplan:liste")).content.decode()
    assert "Noch kein Arbeitsplan" in inhalt
    plan_anlegen("deutsch", kollegin)
    inhalt = client_kollegin.get(reverse("arbeitsplan:liste")).content.decode()
    assert "Noch kein Arbeitsplan" not in inhalt
    assert "Deutsch" in inhalt
    assert reverse("arbeitsplan:uebersicht", args=["deutsch"]) in inhalt


def test_eigener_bereich_arbeitsplaene_bleibt_normal(client_kollegin, kollegin):
    """Ein von Hand angelegter Bereich „Arbeitspläne“ wird nie übernommen oder versteckt."""
    eigen = Bereich.objects.create(name="Arbeitspläne")
    seite = seiten_dienste.anlegen(kollegin, "Alte Pläne", "<p>x</p>", bereich=eigen)
    bereich_url = reverse("seiten:bereich", args=[eigen.pk])

    def pruefen():
        bereiche = client_kollegin.get(reverse("seiten:bereiche")).content.decode()
        assert bereich_url in bereiche
        antwort = client_kollegin.get(bereich_url)
        assert antwort.status_code == 200
        assert "Alte Pläne" in antwort.content.decode()
        formular = client_kollegin.get(reverse("seiten:bearbeiten", args=[seite.pk]))
        assert f'<option value="{eigen.pk}" selected>Arbeitspläne</option>' in (
            formular.content.decode()
        )

    pruefen()
    zusatz.schalten("arbeitsplaene", True)
    plan, _ = plan_anlegen("deutsch", kollegin)
    assert plan.bereich.eltern_id != eigen.pk
    assert Bereich.objects.filter(name="Arbeitspläne").count() == 2
    pruefen()
    antwort = client_kollegin.get(reverse("seiten:bereich", args=[plan.bereich.eltern_id]))
    assert antwort.status_code == 302 and antwort.url == reverse("arbeitsplan:liste")
    # Ein zweiter Plan nutzt den Oberbereich des ersten, nicht den eigenen.
    mathe, _ = plan_anlegen("mathematik", kollegin)
    assert mathe.bereich.eltern_id == plan.bereich.eltern_id
    zusatz.schalten("arbeitsplaene", False)
    pruefen()
    antwort = client_kollegin.get(reverse("seiten:bereich", args=[plan.bereich.eltern_id]))
    assert antwort.status_code == 404


def test_kapitel_breit_aktionen_oben(client_kollegin, arbeitsplan_an):
    """Neugestaltung: Kapitel in voller Breite, Bearbeiten und Beschluss über dem Text."""
    seite = _kapitelseite(arbeitsplan_an, "1")
    url = reverse("arbeitsplan:kapitel", args=["deutsch", "1"])
    inhalt = client_kollegin.get(url).content.decode()
    assert "raster--breit" in inhalt and "raster__rand" not in inhalt
    reihe = re.search(
        r'<div class="titelzeile">\s*<h1[^>]*>.*?</h1>\s*<div class="knopfreihe">(.*?)</div>',
        inhalt,
        re.S,
    )
    assert reihe, "Titelzeile mit Knopfreihe fehlt"
    assert reverse("arbeitsplan:kapitel_bearbeiten", args=["deutsch", "1"]) in reihe.group(1)
    assert reverse("seiten:beschluss_eintragen", args=[seite.pk]) in reihe.group(1)
    assert reihe.end() < inhalt.index("Dieses Kapitel hat noch keinen Text.")


def test_kapitel_bearbeiten_mit_randspalte(client_kollegin, arbeitsplan_an):
    """Text links; Speichern, Dateien und verwandte Seiten in der Randspalte."""
    inhalt = client_kollegin.get(
        reverse("arbeitsplan:kapitel_bearbeiten", args=["deutsch", "1"])
    ).content.decode()
    assert '<form id="kapitelformular"' in inhalt
    rand = inhalt[inhalt.index('class="raster__rand"') :]
    assert '<button class="knopf" type="submit" form="kapitelformular">' in rand
    assert 'id="anhaenge"' in rand and 'id="verwandt-hand"' in rand
