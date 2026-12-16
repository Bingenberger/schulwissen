"""Konzepte mit Kapiteln: Gliederung, Reihenfolge und Anlegen von Kapiteln.

Eine Hauptseite hat Kapitel, ein Kapitel hat Unterkapitel; tiefer geht es nicht.
Kapitel sind gewöhnliche ``Seite``n mit ``oberseite``; Bereich und „Nur für die
Betreuung“ gehören der Hauptseite (``dienste.speichern`` hält sie gleich).
"""

from __future__ import annotations

from dataclasses import dataclass

from django.db import transaction
from django.db.models import Q, QuerySet

from . import erweiterung
from .models import Seite

MAX_EBENE = 2


class KapitelGesperrt(Exception):
    """Der Text der Meldung ist der Hinweis für die Oberfläche."""


@dataclass(frozen=True)
class Eintrag:
    seite: Seite
    nummer: str  # „1“, „1.2“
    ebene: int  # 1 oder 2


def hauptseite(seite: Seite) -> Seite:
    """Die Seite selbst, ihre Oberseite oder deren Oberseite."""
    while seite.oberseite_id is not None:
        seite = seite.oberseite
    return seite


def ebene(seite: Seite) -> int:
    """0 Hauptseite, 1 Kapitel, 2 Unterkapitel."""
    if seite.oberseite_id is None:
        return 0
    return 1 if seite.oberseite.oberseite_id is None else 2


def kann_kapitel_bekommen(seite: Seite) -> bool:
    if seite.geloescht_am is not None or ebene(seite) >= MAX_EBENE:
        return False
    haupt = hauptseite(seite)
    if haupt.datum is not None:
        return False
    beansprucht = erweiterung.oder(e.seiten() for e in erweiterung.alle())
    return beansprucht is None or not Seite.objects.filter(pk=haupt.pk).filter(beansprucht).exists()


@transaction.atomic
def anlegen(oberseite: Seite, autor, titel: str) -> Seite:
    from . import dienste  # dienste importiert dieses Modul

    if not kann_kapitel_bekommen(oberseite):
        raise ValueError("An dieser Seite können keine Kapitel angelegt werden.")
    # Sperre auf der Hauptseite: zwei Kapitel im selben Konzept bekommen nicht dieselbe
    # Stelle, und Bereich/Betreuung werden frisch unter der Sperre gelesen.
    haupt = Seite.objects.select_for_update().get(pk=hauptseite(oberseite).pk)
    letzte = (
        Seite.objects.filter(oberseite=oberseite)
        .order_by("-kapitelstelle")
        .values_list("kapitelstelle", flat=True)
        .first()
    )
    k = dienste.anlegen(autor, titel, "", bereich=haupt.bereich, nur_betreuung=haupt.nur_betreuung)
    k.oberseite = oberseite
    k.kapitelstelle = (letzte or 0) + 1
    k.save(update_fields=["oberseite", "kapitelstelle"])
    return k


def _geschwister(oberseite_id: int | None) -> QuerySet[Seite]:
    return Seite.objects.filter(oberseite_id=oberseite_id, geloescht_am__isnull=True).order_by(
        "kapitelstelle", "pk"
    )


def gliederung(haupt: Seite) -> list[Eintrag]:
    """Nicht gelöschte Kapitel in Lesereihenfolge (1, 1.1, 1.2, 2 …)."""
    erste = list(_geschwister(haupt.pk))
    zweite: dict[int, list[Seite]] = {}
    unterkapitel = Seite.objects.filter(oberseite__oberseite=haupt, geloescht_am__isnull=True)
    for s in unterkapitel.order_by("kapitelstelle", "pk"):
        zweite.setdefault(s.oberseite_id, []).append(s)
    eintraege: list[Eintrag] = []
    for i, k in enumerate(erste, 1):
        eintraege.append(Eintrag(k, str(i), 1))
        for j, u in enumerate(zweite.get(k.pk, []), 1):
            eintraege.append(Eintrag(u, f"{i}.{j}", 2))
    return eintraege


def lesefolge(haupt: Seite) -> list[Seite]:
    return [haupt, *(e.seite for e in gliederung(haupt))]


def nachbarn(seite: Seite) -> tuple[Seite | None, Seite | None]:
    """Vorherige und nächste Seite in der Lesefolge des Konzepts."""
    folge = lesefolge(hauptseite(seite))
    ids = [s.pk for s in folge]
    if seite.pk not in ids:
        return (None, None)
    i = ids.index(seite.pk)
    return (folge[i - 1] if i > 0 else None, folge[i + 1] if i + 1 < len(folge) else None)


@transaction.atomic
def verschieben(seite: Seite, richtung: str) -> None:
    """Tauscht die Stelle mit dem nächsten nicht gelöschten Geschwister; kein neuer Stand."""
    if richtung not in ("hoch", "runter"):
        raise ValueError(f"Unbekannte Richtung: {richtung!r}")
    if seite.oberseite_id is None:
        return
    Seite.objects.select_for_update().get(pk=seite.oberseite_id)
    ids = list(_geschwister(seite.oberseite_id).values_list("pk", flat=True))
    if seite.pk not in ids:
        return
    i = ids.index(seite.pk)
    j = i - 1 if richtung == "hoch" else i + 1
    if not 0 <= j < len(ids):
        return
    ids[i], ids[j] = ids[j], ids[i]
    # Neu durchnummerieren, damit gleiche Stellen den Tausch nicht verschlucken.
    # ``update`` fasst ``geaendert`` nicht an.
    for stelle, pk in enumerate(ids, 1):
        Seite.objects.filter(pk=pk).update(kapitelstelle=stelle)


def nachfahren(seite: Seite) -> QuerySet[Seite]:
    """Alle Kapitel und Unterkapitel unter ``seite``, gelöscht oder nicht."""
    return Seite.objects.filter(Q(oberseite=seite) | Q(oberseite__oberseite=seite))
