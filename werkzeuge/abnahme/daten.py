"""Beispieldaten für die Abnahme im Browser (nur Beispielnamen, keine echten Personen).

Aufruf (gegen eine eigene, leere Datenbank, nie gegen den Echtbetrieb; ``schutz.py``
bricht ab ohne SW_DEBUG=true oder wenn der Datenbankname nicht „abnahme“ enthält):

    SW_ABNAHME_PASSWORT=… python manage.py shell < werkzeuge/abnahme/daten.py

Mehrfach ausführbar: Was schon da ist, wird gefunden und nicht doppelt angelegt.
"""

import datetime
import os

from django.conf import settings
from django.contrib.postgres.search import SearchVector
from django.core.files.base import ContentFile
from django.db import connection, transaction

from arbeitsplan import dienste as ap_dienste
from arbeitsplan import lehrplan
from arbeitsplan.models import Planseite
from kern import zusatz
from kern.geheim import verschluesseln
from kern.models import Einstellungen, Nutzer
from nextcloud.models import NextcloudDatei, Suchordner
from seiten import anhaenge, beschluesse, dienste, kapitel
from seiten.models import Anhang, Bereich, Beschluss, Gremium, Seite
from werkzeuge.abnahme import schutz

schutz.pruefen(settings, connection)  # vor jedem Schreiben: nie gegen den Echtbetrieb

PASSWORT = os.environ.get("SW_ABNAHME_PASSWORT", "")
if len(PASSWORT) < 10:
    raise SystemExit("SW_ABNAHME_PASSWORT fehlt (mindestens 10 Zeichen).")

LANGER_TITEL = "Schuleingangsphasenkonzept und Jahrgangsmischungsorganisationsrichtlinien"


def konto():
    nutzer = Nutzer.objects.filter(email="abnahme@example.org").first()
    if nutzer is None:
        nutzer = Nutzer.objects.create_user(
            "abnahme@example.org", PASSWORT, anzeigename="Abnahme Beispiel", kuerzel="ABN"
        )
    nutzer.ist_betreuung = True
    nutzer.set_password(PASSWORT)
    nutzer.save()
    return nutzer


def bereich(name, eltern=None, reihenfolge=0):
    b, _ = Bereich.objects.get_or_create(
        name=name, eltern=eltern, defaults={"reihenfolge": reihenfolge}
    )
    return b


def seite(nutzer, titel, inhalt, b, **weiter):
    vorhanden = Seite.objects.filter(titel=titel, geloescht_am=None).first()
    if vorhanden:
        return vorhanden
    return dienste.anlegen(nutzer, titel, inhalt, bereich=b, **weiter)


def kapitel_seite(nutzer, oberseite, titel, inhalt):
    """Kapitel unter ``oberseite``; gefunden wird es nur dort (Titel gibt es auch anderswo)."""
    vorhanden = Seite.objects.filter(oberseite=oberseite, titel=titel, geloescht_am=None).first()
    if vorhanden:
        return vorhanden
    k = kapitel.anlegen(oberseite, nutzer, titel)
    textsetzen(nutzer, k, inhalt)
    return k


def textsetzen(nutzer, s, inhalt):
    dienste.speichern(
        s, nutzer, titel=s.titel, inhalt=inhalt, schlagworte=list(s.schlagworte), bereich=s.bereich,
        nur_betreuung=s.nur_betreuung, basis_stand_id=s.aktueller_stand_id,
    )
    s.refresh_from_db()


def text(*absaetze):
    return "".join(f"<p>{a}</p>" for a in absaetze)


with transaction.atomic():
    nutzer = konto()

    # Schule und Nextcloud-Zugang (Beispieladresse; die Abnahme ruft sie nie auf).
    e = Einstellungen.laden()
    e.schulname = "Grundschule am Beispielweg"
    e.nextcloud_url = "https://cloud.example.org"
    e.nextcloud_nutzer = "schulwissen"
    e.nextcloud_passwort_geheim = verschluesseln("beispiel-app-passwort")
    e.save()
    zusatz.schalten("arbeitsplaene", True)

    # Bereiche: die mitgelieferten plus Unterbereiche mit langen Namen.
    konzepte = Bereich.objects.get(name="Konzepte", eltern=None)
    ablaeufe = Bereich.objects.get(name="Abläufe", eltern=None)
    protokolle = Bereich.objects.get(name="Beschlüsse & Protokolle", eltern=None)
    organisation = Bereich.objects.get(name="Organisation", eltern=None)
    unterricht = Bereich.objects.get(name="Unterricht", eltern=None)
    sprache = bereich("Sprachförderung", konzepte, 1)
    medien = bereich("Medienbildungskonzeptentwicklung", konzepte, 2)

    seite(nutzer, "Hausaufgabenkonzept", text(
        "Hausaufgaben sollen in der Regel selbstständig und in angemessener Zeit erledigt werden.",
        "In Klasse 1 und 2 höchstens 30 Minuten, in Klasse 3 und 4 höchstens 45 Minuten.",
    ), konzepte, schlagworte=["Hausaufgaben", "Eltern"])
    foerder = seite(nutzer, "Förderkonzept", text(
        "Wir fördern jedes Kind dort, wo es gerade steht.",
        "Die Förderpläne liegen im Klassenordner.",
    ), konzepte)
    seite(nutzer, "Lesepaten", text("Ehrenamtliche lesen dienstags mit Kindern."), sprache)
    seite(nutzer, "Tablet-Regeln", text("Tablets bleiben im Klassenraum."), medien)
    seite(nutzer, "Krankmeldung", text(
        "Bis 7:30 Uhr im Sekretariat melden.", "Die Vertretung plant die Schulleitung.",
    ), ablaeufe)
    seite(nutzer, "Regenpause", text("Bei Regen bleiben die Kinder in den Klassen."), ablaeufe)
    seite(nutzer, "Aufsichtsplan", text("Der Plan hängt im Lehrerzimmer aus."), organisation)
    seite(nutzer, "Telefonliste", text("Die Telefonliste liegt im Sekretariat."), organisation,
          nur_betreuung=True)
    seite(nutzer, "Leseförderung im Unterricht", text("Jeden Tag 15 Minuten Lesezeit."), unterricht)
    seite(nutzer, "Ausflugsziele", text("Zoo, Museum, Bauernhof und Waldschule."), unterricht)

    protokoll = seite(nutzer, "Protokoll Lehrerkonferenz Dezember", text(
        "Anwesend: das ganze Kollegium.",
        "TOP 1: Das Schuleingangsphasenkonzept wird beschlossen.",
    ), protokolle, datum=datetime.date(2026, 12, 3))
    seite(nutzer, "Protokoll Schulkonferenz November", text("TOP 1: Schulfest im Juni."),
          protokolle, datum=datetime.date(2026, 11, 12))

    # Seite mit langem Kompositum, drei Schlagworten, zwei Anhängen und einer Nextcloud-Datei.
    lang = seite(nutzer, LANGER_TITEL, text(
        "Die Schuleingangsphase umfasst die Klassen 1 und 2 und kann ein bis drei Jahre dauern.",
        "Jahrgangsgemischte Lerngruppen arbeiten mit Wochenplänen und festen Ritualen.",
        "Siehe auch das Förderkonzept und das Hausaufgabenkonzept.",
    ), konzepte, schlagworte=["Schuleingangsphase", "Jahrgangsmischung", "Organisationsrichtlinie"])
    for name, inhalt in (
        ("Elterninformationsveranstaltungsunterlagen-Schuleingangsphase-2026.txt",
         "Elternabend zur Schuleingangsphase: Ablauf, Ansprechpersonen und Termine."),
        ("Wochenplan.csv", "Tag;Fach\nMontag;Deutsch\nDienstag;Mathematik\n"),
    ):
        if not lang.anhaenge.filter(name=name).exists():
            anhaenge.hochladen(lang, nutzer, ContentFile(inhalt.encode(), name=name))
    nc_pfad = "Kollegium/Konzepte/Schuleingangsphase/Jahrgangsmischungsorganisationsrichtlinien.pdf"
    if not lang.anhaenge.filter(art="nextcloud").exists():
        Anhang.objects.create(
            seite=lang, art="nextcloud", name=nc_pfad.rsplit("/", 1)[1], nextcloud_pfad=nc_pfad,
            hochgeladen_von=nutzer,
        )
    if not Beschluss.objects.filter(seite=lang).exists():
        lang.refresh_from_db()
        beschluesse.eintragen(
            lang, nutzer, gremium=Gremium.objects.get(name="Lehrerkonferenz"),
            datum=datetime.date(2026, 12, 3), protokoll_seite=protokoll,
        )

    # Förderkonzept mit Kapiteln und Unterkapiteln, beschlossen als Ganzes; danach
    # wurde ein Unterkapitel geändert, damit das Siegel die Liste der Änderungen zeigt.
    kapitel_seite(nutzer, foerder, "Diagnose", text(
        "Zu Beginn von Klasse 1 beobachten wir jedes Kind in den ersten sechs Wochen.",
        "Die Ergebnisse besprechen wir in der Klassenkonferenz im Oktober.",
    ))
    unterricht_k = kapitel_seite(nutzer, foerder, "Förderung im Unterricht", text(
        "Förderung findet zuerst im Unterricht statt: mit differenzierten Aufgaben und Lernzeiten.",
    ))
    kapitel_seite(nutzer, unterricht_k, "Lesepaten", text(
        "Ehrenamtliche Lesepatinnen und Lesepaten lesen dienstags und donnerstags mit einzelnen "
        "Kindern aus Klasse 2 und 3.",
        "Die Klassenleitung wählt die Kinder aus und gibt den Paten ein Lesebuch mit.",
        "Treffpunkt ist die Bücherei im Erdgeschoss; die Paten tragen sich im Ordner ein.",
    ))
    rechnen = kapitel_seite(nutzer, unterricht_k, "Rechenförderung", text(
        "Kinder mit Schwierigkeiten im Zahlenraum bis 20 arbeiten mit Rechenrahmen und "
        "Zwanzigerfeld.",
    ))
    kapitel_seite(nutzer, foerder, "Zusammenarbeit mit Eltern", text(
        "Wir laden die Eltern zweimal im Jahr zum Fördergespräch ein.",
    ))
    if not Beschluss.objects.filter(seite=foerder).exists():
        foerder.refresh_from_db()
        beschluesse.eintragen(
            foerder, nutzer, gremium=Gremium.objects.get(name="Lehrerkonferenz"),
            datum=datetime.date(2026, 11, 26),
        )
        textsetzen(nutzer, rechnen, text(
            "Kinder mit Schwierigkeiten im Zahlenraum bis 20 arbeiten mit Rechenrahmen und "
            "Zwanzigerfeld.",
            "Neu: Einmal pro Woche gibt es eine Rechenwerkstatt in Kleingruppen.",
        ))

    # Freigegebener Nextcloud-Ordner mit Dateien (nur als Einträge, ohne Abruf).
    ordner, _ = Suchordner.objects.get_or_create(
        pfad="Kollegium/Konzepte", defaults={"name": "Konzepte des Kollegiums"}
    )
    for i, name in enumerate((
        "Schuleingangsphase/Jahrgangsmischungsorganisationsrichtlinien.pdf",
        "Medienkonzept.docx",
        "Vertretungskonzept_Entwurf_2026-12-01_ueberarbeitete_Fassung_nach_Lehrerkonferenz.odt",
    )):
        NextcloudDatei.objects.update_or_create(
            pfad=f"{ordner.pfad}/{name}",
            defaults={
                "ordner": ordner,
                "name": name.rsplit("/", 1)[-1],
                "geaendert": datetime.datetime(2026, 12, 10 - i, 9, 0, tzinfo=datetime.UTC),
                "suchtext": "Konzept der Schuleingangsphase an unserer Beispielschule",
            },
        )
    ordner.dateien.update(
        suchvektor=SearchVector("name", weight="A", config="german")
        + SearchVector("suchtext", weight="C", config="german")
    )
    ordner.dateizahl = ordner.dateien.count()
    ordner.save(update_fields=["dateizahl"])

    # Arbeitsplan Mathematik: Kapitel, zwei Vorhaben und zwei Rituale.
    plan, _ = ap_dienste.plan_anlegen("mathematik", nutzer)
    ids = [k.id for k in lehrplan.kompetenzen("mathematik")]
    for titel, daten in (
        ("Zahlen bis 20 entdecken", {
            "jahrgaenge": [1], "zeitumfang": 12, "quartal": "Q1", "schwerpunkt": ids[:3],
            "beruehrt": ids[3:5], "zugaenge": "<p>Mit Material zählen und bündeln.</p>",
        }),
        ("Plus und Minus bis 20", {
            "jahrgaenge": [1], "zeitumfang": 10, "quartal": "Q2", "schwerpunkt": ids[3:5],
        }),
        ("Geometrische Körper in der Umwelt", {
            "jahrgaenge": [3, 4], "zeitumfang": 8, "quartal": "Q2", "schwerpunkt": ids[5:7],
            "kooperation_faecher": ["sachunterricht"],
        }),
        ("Kopfrechenblitz", {
            "jahrgaenge": [1, 2, 3, 4], "ritual": True, "rhythmus": "täglich",
            "waechst_mit": "<p>Größere Zahlenräume je Jahrgang.</p>", "schwerpunkt": ids[7:8],
        }),
        ("Zahl des Tages", {
            "jahrgaenge": [1, 2], "ritual": True, "rhythmus": "wöchentlich",
        }),
    ):
        if not Planseite.objects.filter(plan=plan, art="vorhaben", seite__titel=titel).exists():
            ap_dienste.vorhaben_anlegen(plan, nutzer, {"titel": titel, **daten})

print("Beispieldaten bereit:", Seite.objects.filter(geloescht_am=None).count(), "Seiten")
