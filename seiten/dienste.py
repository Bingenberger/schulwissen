from __future__ import annotations

import re
from collections.abc import Callable

from django.contrib.postgres.search import SearchVector
from django.db import transaction
from django.db.models import Q, Value
from django.utils import timezone

from . import kapitel
from .bereinigen import html_bereinigen, nur_text
from .erweiterung import alle as erweiterungen
from .models import Anhang, Beschluss, Seite, Stand, Verweis
from .rechte import sichtbare_seiten

_LINK = re.compile(r"""href\s*=\s*["']/seiten/(\d+)/""")


class Konflikt(Exception):
    """Die Seite wurde inzwischen von jemand anderem geändert."""

    def __init__(self, aktuell: Stand):
        super().__init__("Die Seite wurde inzwischen geändert.")
        self.aktuell = aktuell


def _schlagworte(werte) -> list[str]:
    sauber: list[str] = []
    for w in werte or ():
        w = " ".join(str(w).split())
        if w and w not in sauber:
            sauber.append(w)
    return sauber


def zusatzdaten(seite: Seite) -> dict:
    """Die Schnappschüsse aller Seitenerweiterungen für den nächsten Stand."""
    return {e.schluessel: d for e in erweiterungen() if (d := e.schnappschuss(seite)) is not None}


def suchvektor_aktualisieren(seite: Seite) -> None:
    """Suchvektor aus Titel und Schlagworten (A), Inhalt (B) und Text hochgeladener Anhänge (C).

    Seitenerweiterungen steuern eigenen Text mit Gewicht B und C bei.

    Liest die gespeicherten Werte frisch aus der Datenbank, damit es keine Rolle
    spielt, wie aktuell das übergebene Objekt ist.
    """
    titel, inhalt, schlagworte = Seite.objects.values_list("titel", "inhalt", "schlagworte").get(
        pk=seite.pk
    )
    anhangstext = " ".join(
        Anhang.objects.filter(seite_id=seite.pk, art="upload").values_list("suchtext", flat=True)
    )
    text_b, text_c = [nur_text(inhalt)], [anhangstext]
    for e in erweiterungen():
        b, c = e.suchtext(seite)
        text_b.append(b)
        text_c.append(c)
    vektor = (
        SearchVector(Value(titel), weight="A", config="german")
        + SearchVector(Value(" ".join(schlagworte)), weight="A", config="german")
        + SearchVector(Value(" ".join(t for t in text_b if t)), weight="B", config="german")
        + SearchVector(Value(" ".join(t for t in text_c if t)), weight="C", config="german")
    )
    Seite.objects.filter(pk=seite.pk).update(suchvektor=vektor)


def _neuer_stand(seite: Seite, autor) -> Stand:
    stand = Stand.objects.create(
        seite=seite,
        titel=seite.titel,
        inhalt=seite.inhalt,
        schlagworte=list(seite.schlagworte),
        zusatzdaten=zusatzdaten(seite),
        autor=autor,
    )
    seite.aktueller_stand = stand
    seite.save(update_fields=["aktueller_stand", "geaendert"])
    return stand


@transaction.atomic
def anlegen(
    autor, titel, inhalt, *, bereich=None, schlagworte=(), nur_betreuung=False, datum=None,
    beim_anlegen: Callable[[Seite], None] | None = None,
) -> Seite:  # fmt: skip
    """Neue Seite mit erstem Stand. ``beim_anlegen`` läuft vor dem ersten Stand,
    etwa damit eine Erweiterung ihre Daten anlegt, die der Stand mitspeichert."""
    seite = Seite.objects.create(
        titel=titel.strip(),
        inhalt=html_bereinigen(inhalt),
        schlagworte=_schlagworte(schlagworte),
        bereich=bereich,
        nur_betreuung=nur_betreuung,
        datum=datum,
    )
    if beim_anlegen:
        beim_anlegen(seite)
    _neuer_stand(seite, autor)
    suchvektor_aktualisieren(seite)
    verweise_aktualisieren(seite)
    return seite


UNVERAENDERT = object()  # ``speichern(datum=…)`` nicht angegeben: Datum bleibt


@transaction.atomic
def speichern(
    seite, autor, *, titel, inhalt, schlagworte, bereich, nur_betreuung,
    basis_stand_id: int | None, trotzdem: bool = False, datum=UNVERAENDERT,
    beim_speichern: Callable[[Seite], None] | None = None,
) -> Stand:  # fmt: skip
    """Seite speichern; ein neuer Stand entsteht nur bei einer Änderung.

    ``beim_speichern`` läuft nach Sperre und Konfliktprüfung: Was es an den Daten
    einer Erweiterung ändert, zählt als Änderung der Seite.
    """
    seite = Seite.objects.select_for_update().get(pk=seite.pk)
    if basis_stand_id != seite.aktueller_stand_id and not trotzdem:
        raise Konflikt(seite.aktueller_stand)
    if beim_speichern:
        beim_speichern(seite)

    titel = titel.strip()
    inhalt = html_bereinigen(inhalt)
    schlagworte = _schlagworte(schlagworte)
    vorher = seite.aktueller_stand.zusatzdaten if seite.aktueller_stand else {}
    geaendert = (
        titel != seite.titel
        or inhalt != seite.inhalt
        or schlagworte != list(seite.schlagworte)
        or zusatzdaten(seite) != vorher
    )
    seite.titel, seite.inhalt, seite.schlagworte = titel, inhalt, schlagworte
    if seite.oberseite_id is not None:  # Kapitel: Bereich und Betreuung gehören der Hauptseite
        haupt = kapitel.hauptseite(seite)
        bereich, nur_betreuung = haupt.bereich, haupt.nur_betreuung
    seite.bereich, seite.nur_betreuung = bereich, nur_betreuung
    if datum is not UNVERAENDERT:
        seite.datum = datum  # wie der Bereich: kein neuer Stand
    seite.save()
    kapitel.nachfahren(seite).update(bereich=bereich, nur_betreuung=nur_betreuung)
    if geaendert or seite.aktueller_stand_id is None:
        stand = _neuer_stand(seite, autor)
        suchvektor_aktualisieren(seite)
        verweise_aktualisieren(seite)
        return stand
    return seite.aktueller_stand


@transaction.atomic
def wiederherstellen(seite, stand, autor) -> Stand:
    if stand.seite_id != seite.pk:
        raise ValueError("Dieser Stand gehört zu einer anderen Seite.")
    seite = Seite.objects.select_for_update().get(pk=seite.pk)
    seite.titel = stand.titel
    seite.inhalt = html_bereinigen(stand.inhalt)
    seite.schlagworte = list(stand.schlagworte)
    seite.save()
    for e in erweiterungen():
        if e.schluessel in stand.zusatzdaten:
            e.zurueckholen(seite, stand.zusatzdaten[e.schluessel])
    neu = _neuer_stand(seite, autor)
    suchvektor_aktualisieren(seite)
    verweise_aktualisieren(seite)
    return neu


@transaction.atomic
def in_papierkorb(seite, nutzer) -> None:
    """Seite samt ihren noch nicht gelöschten Kapiteln, mit demselben Zeitstempel."""
    jetzt = timezone.now()
    Seite.objects.filter(pk=seite.pk).update(geloescht_am=jetzt, geloescht_von=nutzer)
    kapitel.nachfahren(seite).filter(geloescht_am__isnull=True).update(
        geloescht_am=jetzt, geloescht_von=nutzer
    )
    seite.geloescht_am, seite.geloescht_von = jetzt, nutzer


@transaction.atomic
def aus_papierkorb(seite) -> None:
    """Seite zurückholen, dazu die Kapitel, die mit ihr zusammen gelöscht wurden."""
    oberseite = seite.oberseite
    while oberseite is not None:
        if oberseite.geloescht_am is not None:
            raise kapitel.KapitelGesperrt(f"Hole zuerst „{oberseite.titel}“ aus dem Papierkorb.")
        oberseite = oberseite.oberseite
    stempel = Seite.objects.values_list("geloescht_am", flat=True).get(pk=seite.pk)
    if stempel is not None:
        kapitel.nachfahren(seite).filter(geloescht_am=stempel).update(
            geloescht_am=None, geloescht_von=None
        )
    Seite.objects.filter(pk=seite.pk).update(geloescht_am=None, geloescht_von=None)
    seite.geloescht_am, seite.geloescht_von = None, None


@transaction.atomic
def endgueltig_loeschen(seite) -> None:
    # Kapitel zuerst, die tiefsten voran (``oberseite`` schützt vor dem Löschen).
    unter = list(kapitel.nachfahren(seite))
    for s in sorted(unter, key=kapitel.ebene, reverse=True) + [seite]:
        # Beschlüsse schützen ihren Stand (PROTECT); mit der Seite gehen sie zuerst.
        Beschluss.objects.filter(Q(seite=s) | Q(stand__seite=s)).delete()
        Seite.objects.filter(pk=s.pk).update(aktueller_stand=None)
        s.delete()


@transaction.atomic
def verweise_aktualisieren(seite) -> None:
    ziele = {int(i) for i in _LINK.findall(seite.inhalt or "")}
    ziele.discard(seite.pk)
    vorhanden = set(Seite.objects.filter(pk__in=ziele).values_list("pk", flat=True))
    seite.verweise_ausgehend.filter(von_hand=False).exclude(nach_id__in=vorhanden).delete()
    bestehend = set(seite.verweise_ausgehend.values_list("nach_id", flat=True))
    Verweis.objects.bulk_create(
        [Verweis(von=seite, nach_id=i, von_hand=False) for i in vorhanden - bestehend]
    )


def verwandt_hinzufuegen(seite, ziel) -> None:
    """Verbindung von Hand; bleibt auch, wenn der Link aus dem Text verschwindet."""
    if ziel.pk == seite.pk:
        raise ValueError("Eine Seite kann nicht mit sich selbst verwandt sein.")
    Verweis.objects.update_or_create(von=seite, nach=ziel, defaults={"von_hand": True})


@transaction.atomic
def verwandt_entfernen(seite, ziel_id: int) -> None:
    """Hand-Verbindung lösen; ein Link im Text bleibt als automatische Verbindung."""
    Verweis.objects.filter(von=seite, nach_id=ziel_id, von_hand=True).delete()
    verweise_aktualisieren(seite)


def verwandte(seite, nutzer) -> list[Seite]:
    return list(
        sichtbare_seiten(nutzer)
        .filter(Q(verweise_eingehend__von=seite) | Q(verweise_ausgehend__nach=seite))
        .exclude(pk=seite.pk)
        .distinct()
        .order_by("titel")
    )
