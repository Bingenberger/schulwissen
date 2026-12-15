"""Verwaltung: Personen, Listen, Zusatzfunktionen und Papierkorb (Task 14)."""

from __future__ import annotations

import datetime
import io
import os
import re

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from kern import zusatz
from kern.models import Einstellungen, Nutzer, OIDCIdentitaet
from seiten import anhaenge, beschluesse, dienste
from seiten.models import Anhang, Bereich, Gremium, Seite, Vorlage

JARGON = ("Eintrag", "Fassung", "Zugangsregel", "Dokumenttyp", "abgestimmt")
T_BETREUUNG = "Es muss mindestens eine Person die Betreuung übernehmen."


def _seiten() -> list[str]:
    return [
        reverse("verwaltung:personen"),
        reverse("verwaltung:person_neu"),
        reverse("verwaltung:bereiche"),
        reverse("verwaltung:gremien"),
        reverse("verwaltung:vorlagen"),
        reverse("verwaltung:zusatz"),
        reverse("verwaltung:papierkorb"),
    ]


def _text(antwort) -> str:
    return antwort.content.decode().replace("&amp;", "&")


def _zeilen(html: str) -> list[str]:
    """Die Karten der Liste (ohne Kopf, Navigation und Meldungen)."""
    return html.split('<li class="karte pflege__punkt')[1:]


def _zeile(html: str, name: str) -> str:
    (zeile,) = [z for z in _zeilen(html) if name in z]
    return zeile


def _meldungen(antwort) -> list[str]:
    return [str(m) for m in antwort.context["messages"]]


# --- Zugang und Wortwahl -----------------------------------------------------


def test_nur_fuer_betreuung(client_kollegin, client, kollegin):
    for url in _seiten():
        antwort = client_kollegin.get(url)
        assert antwort.status_code == 403, url
        assert "nur für die Betreuung" in antwort.content.decode()
    # Auch Änderungen kommen nicht durch.
    antwort = client_kollegin.post(
        reverse("verwaltung:person_rolle", args=[kollegin.pk]), {"betreuung": "1"}
    )
    assert antwort.status_code == 403
    kollegin.refresh_from_db()
    assert not kollegin.ist_betreuung
    assert client.get(reverse("verwaltung:personen")).status_code == 302


def test_keine_fachwoerter_und_navigation(client_betreuung, kollegin):
    seite = dienste.anlegen(kollegin, "Alt", "<p>x</p>")
    dienste.in_papierkorb(seite, kollegin)
    Gremium.objects.get_or_create(name="Lehrerkonferenz")
    basis = _text(client_betreuung.get(reverse("verwaltung:start")))
    for url in _seiten():
        antwort = client_betreuung.get(url)
        assert antwort.status_code == 200, url
        html = _text(antwort)
        for wort in JARGON:
            assert wort not in html, (url, wort)
    for url in _seiten():
        if url != reverse("verwaltung:person_neu"):
            assert f'href="{url}"' in basis, url


def test_zustandsaenderungen_nur_per_post(client_betreuung, kollegin):
    bereich = Bereich.objects.create(name="Konzepte X")
    for url in [
        reverse("verwaltung:person_rolle", args=[kollegin.pk]),
        reverse("verwaltung:person_aktiv", args=[kollegin.pk]),
        reverse("verwaltung:bereich_loeschen", args=[bereich.pk]),
        reverse("verwaltung:bereich_verschieben", args=[bereich.pk]),
        reverse("verwaltung:papierkorb_loeschen", args=[1]),
    ]:
        assert client_betreuung.get(url).status_code == 405, url


# --- Personen ---------------------------------------------------------------


def test_personenliste(client_betreuung, betreuung, kollegin):
    OIDCIdentitaet.objects.create(nutzer=kollegin, issuer="https://cloud.example.org", subject="a")
    Nutzer.objects.create_user("weg@example.org", anzeigename="Weg Gegangen", is_active=False)
    html = _text(client_betreuung.get(reverse("verwaltung:personen")))
    assert "Kollegium: alle mit Schulkonto · 2 Personen" in html
    for wert in ("Anna Kaiser", "anna@example.org", "Bernd Betreuer", "bernd@example.org"):
        assert wert in html
    zeilen = _zeilen(html)
    assert ["Anna Kaiser" in zeilen[0], "Bernd Betreuer" in zeilen[1]] == [True, True]
    assert "Weg Gegangen" in zeilen[2]  # Deaktivierte stehen unten
    assert "mit Nextcloud verbunden" in zeilen[0] and "Kollegium" in zeilen[0]
    assert "mit Nextcloud verbunden" not in zeilen[1] and "Betreuung" in zeilen[1]
    assert "deaktiviert" in zeilen[2] and "deaktiviert" not in zeilen[0]


def test_rolle_umschalten(client_betreuung, kollegin):
    url = reverse("verwaltung:person_rolle", args=[kollegin.pk])
    antwort = client_betreuung.post(url, {"betreuung": "1"}, follow=True)
    kollegin.refresh_from_db()
    assert kollegin.ist_betreuung is True
    assert "Anna Kaiser übernimmt jetzt die Betreuung." in _meldungen(antwort)
    client_betreuung.post(url, {"betreuung": "0"})
    kollegin.refresh_from_db()
    assert kollegin.ist_betreuung is False


def test_letzte_betreuung_bleibt(client_betreuung, betreuung, kollegin):
    # Zurückstufen geht nicht – auch nicht bei sich selbst.
    antwort = client_betreuung.post(
        reverse("verwaltung:person_rolle", args=[betreuung.pk]), {"betreuung": "0"}, follow=True
    )
    betreuung.refresh_from_db()
    assert betreuung.ist_betreuung is True
    assert T_BETREUUNG in _meldungen(antwort)

    # Eine zweite, aber deaktivierte Betreuung zählt nicht mit.
    kollegin.ist_betreuung = True
    kollegin.is_active = False
    kollegin.save()
    client_betreuung.post(
        reverse("verwaltung:person_rolle", args=[betreuung.pk]), {"betreuung": "0"}
    )
    betreuung.refresh_from_db()
    assert betreuung.ist_betreuung is True

    # Sich selbst deaktivieren geht hier nie.
    antwort = client_betreuung.post(
        reverse("verwaltung:person_aktiv", args=[betreuung.pk]), {"aktiv": "0"}, follow=True
    )
    betreuung.refresh_from_db()
    assert betreuung.is_active is True
    assert "Dich selbst kannst du hier nicht deaktivieren." in _meldungen(antwort)

    # Mit einer zweiten aktiven Betreuung klappt das Zurückstufen – danach ist die
    # Verwaltung zu, also geht es zur Startseite.
    kollegin.is_active = True
    kollegin.save()
    antwort = client_betreuung.post(
        reverse("verwaltung:person_rolle", args=[betreuung.pk]), {"betreuung": "0"}
    )
    assert antwort.url == reverse("kern:startseite")
    betreuung.refresh_from_db()
    assert betreuung.ist_betreuung is False


def test_letzte_betreuung_nicht_deaktivieren(betreuung, kollegin):
    from django.test import Client

    # Ein Superuser ohne Betreuungsrolle hat dieselben Rechte wie die Betreuung und
    # zählt deshalb mit: Die andere Betreuung darf er deaktivieren …
    chef = Nutzer.objects.create_superuser("chef@example.org", ist_betreuung=False)
    c = Client()
    c.force_login(chef)
    antwort = c.post(
        reverse("verwaltung:person_aktiv", args=[betreuung.pk]), {"aktiv": "0"}, follow=True
    )
    betreuung.refresh_from_db()
    assert betreuung.is_active is False
    assert "Bernd Betreuer kann sich nicht mehr anmelden." in _meldungen(antwort)

    # … sich selbst danach aber nicht zurückstufen, auch nicht mit einem gebauten Formular.
    antwort = c.post(
        reverse("verwaltung:person_rolle", args=[chef.pk]), {"betreuung": "0"}, follow=True
    )
    chef.refresh_from_db()
    assert chef.is_superuser is True
    assert T_BETREUUNG in _meldungen(antwort)

    # Andere Personen lassen sich deaktivieren und wieder aktivieren.
    antwort = c.post(
        reverse("verwaltung:person_aktiv", args=[kollegin.pk]), {"aktiv": "0"}, follow=True
    )
    kollegin.refresh_from_db()
    assert kollegin.is_active is False
    assert "Anna Kaiser kann sich nicht mehr anmelden." in _meldungen(antwort)
    c.post(reverse("verwaltung:person_aktiv", args=[kollegin.pk]), {"aktiv": "1"})
    kollegin.refresh_from_db()
    assert kollegin.is_active is True


def test_admin_konto_zum_kollegium(client_betreuung, betreuung):
    from django.core.management import call_command

    from kern import rechte

    call_command("admin_anlegen", "chef@example.org", "--name", "Chef Admin", stdout=io.StringIO())
    chef = Nutzer.objects.get(email="chef@example.org")
    liste = _text(client_betreuung.get(reverse("verwaltung:personen")))
    assert "Zum Kollegium" in _zeile(liste, "Chef Admin")
    antwort = client_betreuung.post(
        reverse("verwaltung:person_rolle", args=[chef.pk]), {"betreuung": "0"}, follow=True
    )
    assert "Chef Admin gehört jetzt zum Kollegium." in _meldungen(antwort)
    chef.refresh_from_db()
    assert (chef.ist_betreuung, chef.is_superuser, chef.is_staff) == (False, False, False)
    assert rechte.ist_betreuung(chef) is False


def test_admin_konto_ohne_rolle_wird_angezeigt_und_gezaehlt(kollegin):
    from django.core.management import call_command
    from django.test import Client

    call_command("admin_anlegen", "chef@example.org", "--name", "Chef Admin", stdout=io.StringIO())
    chef = Nutzer.objects.get(email="chef@example.org")
    chef.ist_betreuung = False
    chef.save()
    c = Client()
    c.force_login(chef)
    # Die Liste zeigt die Rechte, die das Konto wirklich hat.
    zeile = _zeile(_text(c.get(reverse("verwaltung:personen"))), "Chef Admin")
    assert "Zum Kollegium" in zeile
    # Er ist die einzige Betreuung: Zurückstufen geht nicht.
    antwort = c.post(
        reverse("verwaltung:person_rolle", args=[chef.pk]), {"betreuung": "0"}, follow=True
    )
    assert T_BETREUUNG in _meldungen(antwort)
    chef.refresh_from_db()
    assert chef.is_superuser is True


def test_lokales_konto_mit_startpasswort(client_betreuung, client, mailoutbox):
    antwort = client_betreuung.post(
        reverse("verwaltung:person_neu"),
        {"anzeigename": "Clara Neu", "email": " Clara.Neu@Example.org ", "kuerzel": "NEU"},
    )
    assert antwort.status_code == 200
    assert "no-store" in antwort["Cache-Control"]
    html = _text(antwort)
    neu = Nutzer.objects.get(email="clara.neu@example.org")
    assert neu.anzeigename == "Clara Neu" and neu.kuerzel == "NEU"
    assert not neu.ist_betreuung and neu.is_active
    passwort = re.search(r'data-startpasswort>([^<]+)<', html).group(1)
    assert len(passwort) >= 12
    assert neu.check_password(passwort)
    assert "Mein Konto" in html
    assert mailoutbox == []
    # Das Passwort steht nirgends sonst – auch nicht in der Personenliste.
    assert passwort not in _text(client_betreuung.get(reverse("verwaltung:personen")))
    # Anmelden klappt damit.
    assert client.login(username="clara.neu@example.org", password=passwort)


def test_neues_startpasswort(client_betreuung, client, kollegin):
    url = reverse("verwaltung:person_passwort", args=[kollegin.pk])
    # Der Knopf steckt in einer Nachfrage – nur bei anderen, nicht bei einem selbst.
    liste = _text(client_betreuung.get(reverse("verwaltung:personen")))
    zeile = _zeile(liste, "Anna Kaiser")
    nachfrage = zeile[zeile.index("Neues Startpasswort"):]
    assert url in nachfrage[: nachfrage.index("</details>")]
    assert "Neues Startpasswort" not in _zeile(liste, "Bernd Betreuer")

    assert client_betreuung.get(url).status_code == 405
    antwort = client_betreuung.post(url)
    assert antwort.status_code == 200
    assert "no-store" in antwort["Cache-Control"]
    passwort = re.search(r"data-startpasswort>([^<]+)<", _text(antwort)).group(1)
    assert len(passwort) >= 12
    kollegin.refresh_from_db()
    assert kollegin.check_password(passwort)
    assert not kollegin.check_password("pw-1234567890")
    assert client.login(username="anna@example.org", password=passwort)


def test_neues_startpasswort_fuer_nextcloud_konto(client_betreuung):
    # Ein Konto aus der Nextcloud-Anmeldung hat kein Passwort. Ändert sich die
    # Nextcloud-Adresse, kommt man so trotzdem wieder hinein.
    nina = Nutzer.objects.create_user("nina@example.org", None, anzeigename="Nina Neu")
    assert not nina.has_usable_password()
    antwort = client_betreuung.post(reverse("verwaltung:person_passwort", args=[nina.pk]))
    passwort = re.search(r"data-startpasswort>([^<]+)<", _text(antwort)).group(1)
    nina.refresh_from_db()
    assert nina.check_password(passwort)


def test_neues_startpasswort_nicht_fuer_sich_selbst(client_betreuung, client_kollegin, betreuung):
    url = reverse("verwaltung:person_passwort", args=[betreuung.pk])
    antwort = client_betreuung.post(url, follow=True)
    assert "Dein eigenes Passwort änderst du unter „Mein Konto“." in _meldungen(antwort)
    betreuung.refresh_from_db()
    assert betreuung.check_password("pw-1234567890")
    assert client_kollegin.post(url).status_code == 403
    assert client_betreuung.post(
        reverse("verwaltung:person_passwort", args=[99999])
    ).status_code == 404


def test_lokales_konto_email_doppelt(client_betreuung, kollegin):
    antwort = client_betreuung.post(
        reverse("verwaltung:person_neu"), {"anzeigename": "Anna 2", "email": "ANNA@example.org"}
    )
    assert antwort.status_code == 200
    assert "Mit dieser E-Mail-Adresse gibt es schon ein Konto." in _text(antwort)
    assert Nutzer.objects.filter(email__iexact="anna@example.org").count() == 1


# --- Bereiche ---------------------------------------------------------------


def test_bereich_anlegen_umbenennen_sortieren(client_betreuung):
    Bereich.objects.all().delete()
    url = reverse("verwaltung:bereiche")
    client_betreuung.post(url, {"name": "Konzepte"})
    client_betreuung.post(url, {"name": "Abläufe"})
    oben = Bereich.objects.get(name="Konzepte")
    client_betreuung.post(url, {"name": "Lesen", "eltern": oben.pk})
    assert Bereich.objects.get(name="Lesen").eltern == oben
    # Keine zweite Unterebene.
    lesen = Bereich.objects.get(name="Lesen")
    antwort = client_betreuung.post(url, {"name": "Zu tief", "eltern": lesen.pk})
    assert antwort.status_code == 200
    assert not Bereich.objects.filter(name="Zu tief").exists()

    oben_namen = lambda: list(  # noqa: E731
        Bereich.objects.filter(eltern=None).values_list("name", flat=True)
    )
    assert oben_namen() == ["Konzepte", "Abläufe"]
    abl = Bereich.objects.get(name="Abläufe")
    client_betreuung.post(
        reverse("verwaltung:bereich_verschieben", args=[abl.pk]), {"richtung": "hoch"}
    )
    assert oben_namen() == ["Abläufe", "Konzepte"]
    # Ganz oben bleibt ganz oben.
    client_betreuung.post(
        reverse("verwaltung:bereich_verschieben", args=[abl.pk]), {"richtung": "hoch"}
    )
    assert oben_namen() == ["Abläufe", "Konzepte"]
    client_betreuung.post(
        reverse("verwaltung:bereich_verschieben", args=[abl.pk]), {"richtung": "runter"}
    )
    assert oben_namen() == ["Konzepte", "Abläufe"]

    client_betreuung.post(
        reverse("verwaltung:bereich_umbenennen", args=[abl.pk]), {"name": "  Abläufe & Pläne "}
    )
    abl.refresh_from_db()
    assert abl.name == "Abläufe & Pläne"
    zeilen = _zeilen(_text(client_betreuung.get(url)))
    assert len(zeilen) == 2  # zwei Bereiche ganz oben, „Lesen“ steckt in „Konzepte“
    assert "Konzepte" in zeilen[0] and "Lesen" in zeilen[0]
    assert "Abläufe & Pläne" in zeilen[1]


def test_bereich_verschieben_ueberspringt_verborgene_bereiche(client_betreuung, kollegin):
    # Der Oberbereich „Arbeitspläne“ ist in der Verwaltung nicht zu sehen; er darf
    # beim Verschieben nicht als Nachbar zählen, sonst passiert scheinbar nichts.
    from arbeitsplan.dienste import plan_anlegen
    from arbeitsplan.models import oberbereich_ids
    from seiten.formulare import waehlbare_bereiche

    Bereich.objects.all().delete()
    abl = Bereich.objects.create(name="Abläufe", reihenfolge=0)
    Bereich.objects.create(name="Zeugnisse", reihenfolge=1)
    zusatz.schalten("arbeitsplaene", True)
    plan_anlegen("deutsch", kollegin)
    # Auch ein Oberbereich mit kleiner Reihenfolge (ältere Daten) stört nicht.
    Bereich.objects.filter(pk__in=oberbereich_ids()).update(reihenfolge=0)

    sichtbar = lambda: list(  # noqa: E731
        waehlbare_bereiche().filter(eltern=None).values_list("name", flat=True)
    )
    assert sichtbar() == ["Abläufe", "Zeugnisse"]
    client_betreuung.post(
        reverse("verwaltung:bereich_verschieben", args=[abl.pk]), {"richtung": "runter"}
    )
    assert sichtbar() == ["Zeugnisse", "Abläufe"]
    client_betreuung.post(
        reverse("verwaltung:bereich_verschieben", args=[abl.pk]), {"richtung": "hoch"}
    )
    assert sichtbar() == ["Abläufe", "Zeugnisse"]


def test_oberbereich_arbeitsplaene_kommt_ans_ende(kollegin):
    from arbeitsplan.dienste import plan_anlegen
    from arbeitsplan.models import oberbereich_ids

    Bereich.objects.all().delete()
    Bereich.objects.create(name="Abläufe", reihenfolge=0)
    Bereich.objects.create(name="Zeugnisse", reihenfolge=4)
    zusatz.schalten("arbeitsplaene", True)
    plan_anlegen("deutsch", kollegin)
    assert Bereich.objects.get(pk__in=oberbereich_ids()).reihenfolge == 5


def test_bereich_loeschen_seiten_bleiben(client_betreuung, kollegin):
    bereich = Bereich.objects.create(name="Pausenaufsicht")
    seite = dienste.anlegen(kollegin, "Aufsichtsplan", "<p>x</p>", bereich=bereich)
    zweite = dienste.anlegen(kollegin, "Regenpause", "<p>x</p>", bereich=bereich)
    dienste.in_papierkorb(zweite, kollegin)
    url = reverse("verwaltung:bereich_loeschen", args=[bereich.pk])
    antwort = client_betreuung.post(url, follow=True)
    assert Bereich.objects.filter(pk=bereich.pk).exists()
    assert _meldungen(antwort) == [
        "„Pausenaufsicht“ enthält noch 2 Seiten. Verschiebe sie zuerst in einen anderen Bereich."
        " 1 davon liegt im Papierkorb."
    ]
    seite.refresh_from_db()
    assert seite.bereich == bereich

    # Ohne Seiten (und ohne Unterbereiche) lässt er sich löschen.
    leer = Bereich.objects.create(name="Leer")
    unter = Bereich.objects.create(name="Unter", eltern=leer)
    antwort = client_betreuung.post(
        reverse("verwaltung:bereich_loeschen", args=[leer.pk]), follow=True
    )
    assert Bereich.objects.filter(pk=leer.pk).exists()
    assert "„Leer“ hat noch 1 Unterbereich. Lösche ihn zuerst." in _meldungen(antwort)
    client_betreuung.post(reverse("verwaltung:bereich_loeschen", args=[unter.pk]))
    antwort = client_betreuung.post(
        reverse("verwaltung:bereich_loeschen", args=[leer.pk]), follow=True
    )
    assert not Bereich.objects.filter(pk__in=[leer.pk, unter.pk]).exists()
    assert "„Leer“ ist gelöscht." in _meldungen(antwort)


# --- Gremien ----------------------------------------------------------------


def test_gremium_in_benutzung_meldung(client_betreuung, kollegin):
    gremium = Gremium.objects.create(name="Schulkonferenz X")
    seite = dienste.anlegen(kollegin, "Handyregel", "<p>x</p>")
    beschluesse.eintragen(seite, kollegin, gremium=gremium, datum=datetime.date(2026, 3, 1))
    beschluesse.eintragen(seite, kollegin, gremium=gremium, datum=datetime.date(2026, 4, 1))
    antwort = client_betreuung.post(
        reverse("verwaltung:gremium_loeschen", args=[gremium.pk]), follow=True
    )
    assert Gremium.objects.filter(pk=gremium.pk).exists()
    assert "Wird von 2 Beschlüssen verwendet." in " ".join(_meldungen(antwort))

    frei = Gremium.objects.create(name="Steuergruppe X")
    client_betreuung.post(reverse("verwaltung:gremium_loeschen", args=[frei.pk]))
    assert not Gremium.objects.filter(pk=frei.pk).exists()


def test_gremium_anlegen_doppelt_und_sortieren(client_betreuung):
    Gremium.objects.all().delete()
    url = reverse("verwaltung:gremien")
    client_betreuung.post(url, {"name": "Lehrerkonferenz"})
    client_betreuung.post(url, {"name": "Schulkonferenz"})
    antwort = client_betreuung.post(url, {"name": "Lehrerkonferenz"})
    assert "Dieses Gremium gibt es schon." in _text(antwort)
    assert Gremium.objects.count() == 2
    sk = Gremium.objects.get(name="Schulkonferenz")
    client_betreuung.post(
        reverse("verwaltung:gremium_verschieben", args=[sk.pk]), {"richtung": "hoch"}
    )
    assert list(Gremium.objects.values_list("name", flat=True)) == [
        "Schulkonferenz", "Lehrerkonferenz",
    ]
    client_betreuung.post(reverse("verwaltung:gremium_umbenennen", args=[sk.pk]), {"name": ""})
    sk.refresh_from_db()
    assert sk.name == "Schulkonferenz"
    client_betreuung.post(
        reverse("verwaltung:gremium_umbenennen", args=[sk.pk]), {"name": "Schulkonferenz (SK)"}
    )
    sk.refresh_from_db()
    assert sk.name == "Schulkonferenz (SK)"


# --- Vorlagen ---------------------------------------------------------------


def test_vorlagen_mit_editor(client_betreuung):
    url = reverse("verwaltung:vorlagen")
    antwort = client_betreuung.post(url, {"name": "Elternabend"}, follow=True)
    vorlage = Vorlage.objects.get(name="Elternabend")
    assert antwort.redirect_chain[-1][0] == reverse("verwaltung:vorlage", args=[vorlage.pk])
    html = _text(antwort)
    assert 'data-editor="richtext"' in html
    assert "vendor/editor.js" in html
    client_betreuung.post(
        reverse("verwaltung:vorlage", args=[vorlage.pk]),
        {"name": "Elternabend", "inhalt": "<h2>Ablauf</h2><script>alert(1)</script>"},
    )
    vorlage.refresh_from_db()
    assert "<h2>Ablauf</h2>" in vorlage.inhalt
    assert "script" not in vorlage.inhalt
    # Die Vorlage taucht beim Anlegen einer Seite auf.
    assert "Elternabend" in _text(client_betreuung.get(reverse("seiten:neu")))

    client_betreuung.post(reverse("verwaltung:vorlage_loeschen", args=[vorlage.pk]))
    assert not Vorlage.objects.filter(pk=vorlage.pk).exists()


def test_vorlagen_sortieren(client_betreuung):
    namen = lambda: list(Vorlage.objects.values_list("name", flat=True))  # noqa: E731
    vorher = namen()
    letzte = Vorlage.objects.get(name=vorher[-1])
    client_betreuung.post(
        reverse("verwaltung:vorlage_verschieben", args=[letzte.pk]), {"richtung": "hoch"}
    )
    assert namen() == [*vorher[:-2], vorher[-1], vorher[-2]]


# --- Zusatzfunktionen -------------------------------------------------------


def test_zusatz_leer(client_betreuung, monkeypatch):
    monkeypatch.setattr(zusatz, "_REGISTER", {})
    assert zusatz.alle() == []
    html = _text(client_betreuung.get(reverse("verwaltung:zusatz")))
    assert "Zurzeit gibt es keine Zusatzfunktionen." in html


def test_zusatz_schalten(client_betreuung, test_zusatz):
    url = reverse("verwaltung:zusatz")
    html = _text(client_betreuung.get(url))
    assert "Testfunktion" in html and "Nur für Tests." in html
    schalter = reverse("verwaltung:zusatz_schalten", args=["testfunktion"])
    assert client_betreuung.get(schalter).status_code == 405
    antwort = client_betreuung.post(schalter, {"an": "1"}, follow=True)
    assert zusatz.ist_an("testfunktion")
    assert "„Testfunktion“ ist jetzt eingeschaltet." in _meldungen(antwort)
    client_betreuung.post(schalter, {"an": "0"})
    assert not zusatz.ist_an("testfunktion")
    assert Einstellungen.laden().zusatzfunktionen == []
    unbekannt = reverse("verwaltung:zusatz_schalten", args=["gibt-es-nicht"])
    assert client_betreuung.post(unbekannt, {"an": "1"}).status_code == 404


# --- Papierkorb -------------------------------------------------------------


@pytest.fixture
def medien(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def test_papierkorb_wiederherstellen_und_endgueltig(
    client_betreuung, kollegin, medien, django_capture_on_commit_callbacks
):
    leer = _text(client_betreuung.get(reverse("verwaltung:papierkorb")))
    assert "Der Papierkorb ist leer." in leer

    a = dienste.anlegen(kollegin, "Alter Ausflug", "<p>x</p>")
    b = dienste.anlegen(kollegin, "Verirrte Seite", "<p>x</p>")
    bleibt = dienste.anlegen(kollegin, "Bleibt da", "<p>x</p>")
    anhang = anhaenge.hochladen(
        a, kollegin, SimpleUploadedFile("plan.txt", b"Plan", content_type="text/plain")
    )
    pfad = anhang.datei.path
    dienste.in_papierkorb(a, kollegin)
    dienste.in_papierkorb(b, kollegin)

    html = _text(client_betreuung.get(reverse("verwaltung:papierkorb")))
    assert "Alter Ausflug" in html and "Verirrte Seite" in html
    assert "Bleibt da" not in html
    assert "Anna Kaiser" in html
    assert a.geloescht_am.strftime("%d.%m.%Y") in html

    # Wiederherstellen
    antwort = client_betreuung.post(
        reverse("verwaltung:papierkorb_zurueck", args=[b.pk]), follow=True
    )
    b.refresh_from_db()
    assert b.geloescht_am is None and b.geloescht_von is None
    assert "„Verirrte Seite“ ist wieder da." in _meldungen(antwort)

    # Endgültig löschen – nur, was im Papierkorb liegt.
    nicht = client_betreuung.post(reverse("verwaltung:papierkorb_loeschen", args=[bleibt.pk]))
    assert nicht.status_code == 404
    assert Seite.objects.filter(pk=bleibt.pk).exists()
    with django_capture_on_commit_callbacks(execute=True):
        antwort = client_betreuung.post(
            reverse("verwaltung:papierkorb_loeschen", args=[a.pk]), follow=True
        )
    assert not Seite.objects.filter(pk=a.pk).exists()
    assert not Anhang.objects.filter(pk=anhang.pk).exists()
    assert not os.path.exists(pfad)
    assert "„Alter Ausflug“ ist endgültig gelöscht." in _meldungen(antwort)


def test_papierkorb_loescht_beschlossene_seite(
    client_betreuung, kollegin, django_capture_on_commit_callbacks
):
    a = dienste.anlegen(kollegin, "Handyregel", "<p>a</p>")
    beschluesse.eintragen(
        a, kollegin, gremium=Gremium.objects.first(), datum=datetime.date(2026, 11, 2)
    )
    anhang = anhaenge.hochladen(a, kollegin, SimpleUploadedFile("r.txt", b"regel"))
    pfad = anhang.datei.path
    dienste.in_papierkorb(a, kollegin)
    with django_capture_on_commit_callbacks(execute=True):
        antwort = client_betreuung.post(
            reverse("verwaltung:papierkorb_loeschen", args=[a.pk]), follow=True
        )
    assert antwort.status_code == 200
    assert not Seite.objects.filter(pk=a.pk).exists()
    assert not os.path.exists(pfad)
    assert "„Handyregel“ ist endgültig gelöscht." in _meldungen(antwort)


def test_papierkorb_fragt_nach(client_betreuung, kollegin):
    a = dienste.anlegen(kollegin, "Alter Ausflug", "<p>x</p>")
    dienste.in_papierkorb(a, kollegin)
    html = _text(client_betreuung.get(reverse("verwaltung:papierkorb")))
    loeschen = reverse("verwaltung:papierkorb_loeschen", args=[a.pk])
    # Der Knopf zum endgültigen Löschen steckt in einer Nachfrage.
    zeile = _zeile(html, "Alter Ausflug")
    nachfrage = zeile[zeile.index("<details"):zeile.index("</details>")]
    assert loeschen in nachfrage
    assert "kann man nicht rückgängig machen" in nachfrage


# --- Neugestaltung: Navigation im Rand, Knopfgruppen -------------------------


def test_verwaltung_nav_im_rand(client_betreuung):
    html = client_betreuung.get(reverse("verwaltung:personen")).content.decode()
    haupt, rand = html.split('<aside class="raster__rand"', 1)
    nav = re.search(r'<nav class="verwaltung-nav.*?</nav>', rand, re.S)
    assert nav, "Verwaltungsnavigation fehlt im Rand"
    assert 'class="verwaltung-nav' not in haupt.split("<main", 1)[1]
    for name in ("start", "schule", "nextcloud", "anmeldung", "ordner", "personen",
                 "bereiche", "gremien", "vorlagen", "zusatz", "papierkorb"):
        assert f'href="{reverse("verwaltung:" + name)}"' in nav.group(0), name
    assert re.search(r'aria-current="page"[^>]*>\s*Personen\s*</a>', nav.group(0))
    assert nav.group(0).count('aria-current="page"') == 1
    # Am Handy steht der Rand unter dem Inhalt: ein Sprunglink führt hin.
    assert 'href="#verwaltung-nav"' in haupt


def test_pflege_knoepfe_in_knopfreihe(client_betreuung, kollegin):
    Bereich.objects.create(name="Konzepte")
    for url in (reverse("verwaltung:personen"), reverse("verwaltung:bereiche")):
        html = client_betreuung.get(url).content.decode()
        for tag in re.findall(r'<div class="[^"]*pflege__knoepfe[^"]*"', html):
            assert "knopfreihe" in tag, (url, tag)
