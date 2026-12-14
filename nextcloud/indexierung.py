"""Suchordner der Nextcloud einlesen und den Text ihrer Dateien durchsuchbar machen.

Ein Lauf hat zwei Teile:

1. **Inventur** fälliger Suchordner (alle 15 Minuten oder sofort auf Wunsch):
   vollständig auflisten, neue Dateien anlegen, geänderte (anderes ETag) zum
   Neulesen vormerken, fehlende entfernen. Ein Ausfall mittendrin löscht nichts.
2. **Text lesen** für vorgemerkte Dateien, begrenzt durch ein Dateibudget.
   Gelesen wird nur, was sich seit dem letzten Mal geändert hat (ETag).

Es werden keine Kopien der Dateien aufbewahrt, nur ihr Suchtext.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from django.contrib.postgres.search import SearchVector
from django.db import connection, transaction
from django.db.models import Case, F, IntegerField, Q, Value, When
from django.utils import timezone

from kern import konfig
from nextcloud import client
from nextcloud.client import NextcloudFehler
from nextcloud.models import NextcloudDatei, Suchordner
from seiten import extraktion

logger = logging.getLogger(__name__)

#: Schlüssel der PostgreSQL-Advisory-Lock: Es läuft immer nur eine Indexierung.
SPERRE = 724311

MAX_ORDNER = 500
MAX_DATEIEN = 10_000
MAX_SEKUNDEN = 60
FAELLIG_NACH = timedelta(minutes=15)

NUR_NAME = "Dieses Dateiformat ist nur über den Dateinamen durchsuchbar."
KEIN_TEXT = "Die Datei enthält keinen lesbaren Text."
ABGEBROCHEN = (
    "Das Auslesen dieser Datei ist abgebrochen. Sie ist nur über den Dateinamen durchsuchbar, "
    "bis sie sich in der Nextcloud ändert."
)
ZU_GROSS_ORDNER = "Der Ordner ist zu groß zum Durchsuchen. Wähl bitte einen kleineren Ordner."


@dataclass
class Laufbericht:
    ordner: int = 0
    dateien: int = 0
    fehler: int = 0

    def __str__(self) -> str:
        return (
            f"{self.ordner} Ordner geprüft, {self.dateien} Dateien gelesen, {self.fehler} Fehler."
        )


@contextmanager
def gesperrt() -> Iterator[bool]:
    """Versucht die Indexierungssperre zu bekommen; liefert ``False``, wenn sie belegt ist."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [SPERRE])
        erhalten = cursor.fetchone()[0]
    try:
        yield erhalten
    finally:
        if erhalten:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [SPERRE])


def _suchvektor(name: str, text: str):
    return SearchVector(Value(name), weight="A", config="german") + SearchVector(
        Value(text), weight="C", config="german"
    )


# --- Inventur ----------------------------------------------------------------


def inventur(ordner: Suchordner) -> tuple[dict[str, client.Eintrag], int]:
    """Alle Dateien eines Suchordners und die Zahl unzugänglicher Unterordner.

    Wirft ``NextcloudFehler``, wenn die Inventur nicht vollständig gelingt.
    """
    start = monotonic()
    wartend, besucht, dateien, unzugaenglich = [ordner.pfad], set(), {}, 0
    while wartend:
        if len(besucht) >= MAX_ORDNER or monotonic() - start > MAX_SEKUNDEN:
            raise NextcloudFehler(ZU_GROSS_ORDNER)
        pfad = wartend.pop()
        if pfad in besucht:
            continue
        besucht.add(pfad)
        try:
            kinder = client.auflisten(pfad)
        except NextcloudFehler as fehler:
            if pfad != ordner.pfad and fehler.status in (403, 404, 410):
                unzugaenglich += 1
                continue
            raise
        for eintrag in kinder:
            if (
                client.pfad_saeubern(eintrag.pfad) != eintrag.pfad
                or eintrag.pfad.rsplit("/", 1)[0] != pfad
                or len(eintrag.pfad) > 500
                or len(eintrag.name) > 300
            ):
                raise NextcloudFehler("Die Nextcloud meldet einen ungültigen Dateipfad.")
            if eintrag.ist_ordner:
                if ordner.unterordner:
                    wartend.append(eintrag.pfad)
            else:
                dateien[eintrag.pfad] = eintrag
                if len(dateien) > MAX_DATEIEN:
                    raise NextcloudFehler(ZU_GROSS_ORDNER)
    return dateien, unzugaenglich


def ordner_einlesen(ordner: Suchordner) -> NextcloudFehler | None:
    """Inventur eines Suchordners übernehmen. Liefert den Fehler (``None``, wenn alles gut ging)."""
    stand = (ordner.pfad, ordner.unterordner)
    jetzt = timezone.now()
    problem: NextcloudFehler | None = None
    fehler, dateien, unzugaenglich = "", None, 0
    try:
        dateien, unzugaenglich = inventur(ordner)
    except NextcloudFehler as f:
        problem = f
        fehler = client.fehler_in_worten(f)[:500]
        if f.status in (403, 404, 410):
            dateien = {}  # Der Ordner selbst ist weg: seine Dateien aus der Suche nehmen.

    with transaction.atomic():
        aktuell = Suchordner.objects.select_for_update().filter(pk=ordner.pk).first()
        if aktuell is None or (aktuell.pfad, aktuell.unterordner) != stand:
            return None  # Inzwischen geändert oder gelöscht: beim nächsten Lauf neu.
        aktuell.zuletzt_geprueft = jetzt
        aktuell.sofort = False
        aktuell.fehler = fehler
        if dateien is not None:
            _bestand_abgleichen(aktuell, dateien)
            aktuell.dateizahl = aktuell.dateien.count()
            if unzugaenglich:
                aktuell.fehler = (
                    f"{unzugaenglich} Unterordner nicht mehr zugänglich – "
                    "die Dateien darin sind aus der Suche genommen."
                )
        aktuell.save(update_fields=["zuletzt_geprueft", "sofort", "fehler", "dateizahl"])
    logger.info("Suchordner %s: %s", ordner.pfad, fehler or f"{aktuell.dateizahl} Dateien")
    return problem


def _bestand_abgleichen(ordner: Suchordner, dateien: dict[str, client.Eintrag]) -> None:
    # Pfade, die (bei sich überschneidenden Ordnern) schon zu einem anderen gehören
    fremd = set(
        NextcloudDatei.objects.filter(pfad__in=list(dateien))
        .exclude(ordner=ordner).values_list("pfad", flat=True)
    )
    bestand = {d.pfad: d for d in ordner.dateien.all()}
    neu, geaendert = [], []
    for pfad, eintrag in dateien.items():
        if pfad in fremd:
            continue
        name, etag = eintrag.name[:300], eintrag.etag[:500]
        alt = bestand.get(pfad)
        if alt is None:
            neu.append(NextcloudDatei(
                ordner=ordner, pfad=pfad, name=name, etag=etag, geaendert=eintrag.geaendert,
            ))
        elif (alt.name, alt.etag, alt.geaendert) != (name, etag, eintrag.geaendert):
            if alt.etag != etag:
                alt.geprueft_am = None  # geändert: Text neu lesen
            alt.name, alt.etag, alt.geaendert = name, etag, eintrag.geaendert
            geaendert.append(alt)
    NextcloudDatei.objects.bulk_create(neu, batch_size=500)
    NextcloudDatei.objects.bulk_update(
        geaendert, ["name", "etag", "geaendert", "geprueft_am"], batch_size=500
    )
    NextcloudDatei.objects.filter(pk__in=[d.pk for d in neu + geaendert]).update(
        suchvektor=SearchVector("name", weight="A", config="german")
        + SearchVector("suchtext", weight="C", config="german")
    )
    ordner.dateien.exclude(pfad__in=list(dateien)).delete()


# --- Text lesen --------------------------------------------------------------


def datei_lesen(datei: NextcloudDatei) -> str:
    """Liest den Text einer Datei.

    Ergebnis: ``gelesen``, ``ohne Text``, ``entfernt``, ``Fehler`` (an dieser Datei) oder
    ``vorübergehend`` (Nextcloud bzw. Zugang hakt gerade – später neu versuchen).
    """
    text, fehler, ergebnis = "", "", "gelesen"
    if not extraktion.ist_lesbar(datei.name):
        fehler, ergebnis = NUR_NAME, "ohne Text"
    else:
        # Vorab vermerken: Bricht das Auslesen hart ab (Speichergrenze, SIGKILL), greift kein
        # except mehr. Ohne Vermerk stünde die Datei beim nächsten Lauf wieder vorn und
        # blockierte jede Datei dahinter. Neu gelesen wird sie bei neuem ETag.
        NextcloudDatei.objects.filter(pk=datei.pk, etag=datei.etag).update(
            fehler=ABGEBROCHEN, geprueft_am=timezone.now()
        )
        try:
            with TemporaryDirectory(prefix="schulwissen-nextcloud-") as verzeichnis:
                ziel = Path(verzeichnis) / "datei"
                antwort = client.herunterladen(datei.pfad, ziel)
                if antwort.status in (403, 404, 410):
                    # Gelöscht oder nicht mehr freigegeben: aus der Suche nehmen.
                    NextcloudDatei.objects.filter(pk=datei.pk, etag=datei.etag).delete()
                    return "entfernt"
                try:
                    text = extraktion.text_holen(ziel, datei.name)
                except extraktion.NichtLesbar:
                    fehler, ergebnis = KEIN_TEXT, "ohne Text"
        except NextcloudFehler as f:
            if f.art == "zu_gross":
                fehler, ergebnis = client.fehler_in_worten(f)[:500], "ohne Text"
            elif f.voruebergehend:
                # Nicht erreichbar, Passwort falsch, überlastet: später neu versuchen.
                NextcloudDatei.objects.filter(pk=datei.pk, etag=datei.etag).update(
                    fehler=client.fehler_in_worten(f)[:500], geprueft_am=None
                )
                return "vorübergehend"
            else:
                # Liegt an dieser Datei: als geprüft vermerken, damit sie die Reihe nicht
                # blockiert. Neu gelesen wird bei neuem ETag oder mit „erzwingen“.
                NextcloudDatei.objects.filter(pk=datei.pk, etag=datei.etag).update(
                    fehler=client.fehler_in_worten(f)[:500], geprueft_am=timezone.now()
                )
                return "Fehler"
    # Nur übernehmen, wenn die Inventur die Datei inzwischen nicht neu vorgemerkt hat.
    NextcloudDatei.objects.filter(pk=datei.pk, etag=datei.etag).update(
        suchtext=text, fehler=fehler, geprueft_am=timezone.now(),
        suchvektor=_suchvektor(datei.name, text),
    )
    return ergebnis


# --- Lauf --------------------------------------------------------------------


def lauf(dateibudget: int = 50, ordnerbudget: int = 10, erzwingen: bool = False) -> Laufbericht:
    """Fällige Suchordner einlesen, danach bis zu ``dateibudget`` Dateien lesen.

    ``erzwingen`` prüft alle Ordner und liest Dateien ohne Rücksicht auf ETags neu.
    """
    bericht = Laufbericht()
    if konfig.nextcloud() is None:
        return bericht

    sofort = set(Suchordner.objects.filter(sofort=True).values_list("pk", flat=True))
    faellig = Suchordner.objects.all()
    if not erzwingen:
        faellig = faellig.filter(
            Q(sofort=True)
            | Q(zuletzt_geprueft__isnull=True)
            | Q(zuletzt_geprueft__lte=timezone.now() - FAELLIG_NACH)
        )
    faellig = faellig.order_by(
        F("sofort").desc(), F("zuletzt_geprueft").asc(nulls_first=True), "pk"
    )
    for ordner in list(faellig[:ordnerbudget]):
        bericht.ordner += 1
        problem = ordner_einlesen(ordner)
        if problem is not None:
            bericht.fehler += 1
            if problem.voruebergehend:
                return bericht  # Nextcloud oder Zugang hakt: keine Dateien anfassen.

    offen = NextcloudDatei.objects.all()
    if not erzwingen:
        offen = offen.filter(geprueft_am__isnull=True)
    offen = offen.order_by(
        Case(When(ordner_id__in=sofort, then=0), default=1, output_field=IntegerField()),
        F("geprueft_am").asc(nulls_first=True),
        "pk",
    )
    entfernt_aus: set[int] = set()
    for datei in list(offen[:dateibudget]):
        bericht.dateien += 1
        ergebnis = datei_lesen(datei)
        if ergebnis == "entfernt":
            entfernt_aus.add(datei.ordner_id)
        elif ergebnis == "Fehler":
            bericht.fehler += 1
        elif ergebnis == "vorübergehend":
            bericht.fehler += 1
            break  # Die Nextcloud hakt gerade: später weiter.
    for ordner_id in entfernt_aus:
        Suchordner.objects.filter(pk=ordner_id).update(
            dateizahl=NextcloudDatei.objects.filter(ordner_id=ordner_id).count()
        )
    return bericht
