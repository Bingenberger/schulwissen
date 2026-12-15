"""Beschlüsse eintragen und das Siegel einer Seite bestimmen."""

from __future__ import annotations

from dataclasses import dataclass

from django.urls import reverse

from . import erweiterung
from .models import Beschluss, Seite
from .rechte import sichtbare_seiten


@dataclass(frozen=True)
class BeschlussStand:
    beschluss: Beschluss
    seitdem_geaendert: bool


def eintragen(
    seite, nutzer, *, gremium, datum, protokoll_seite=None, protokoll_link=""
) -> Beschluss:
    if seite.aktueller_stand_id is None:
        raise ValueError("Die Seite hat noch keinen Stand.")
    return Beschluss.objects.create(
        seite=seite,
        gremium=gremium,
        datum=datum,
        stand_id=seite.aktueller_stand_id,
        protokoll_seite=protokoll_seite,
        protokoll_link=protokoll_link,
        eingetragen_von=nutzer,
    )


def stand_fuer(seite: Seite) -> BeschlussStand | None:
    beschluss = seite.beschluesse.select_related("gremium", "protokoll_seite").first()
    if beschluss is None:
        return None
    return BeschlussStand(beschluss, beschluss.stand_id != seite.aktueller_stand_id)


def zeilen_fuer(nutzer, gremium=None) -> list[erweiterung.BeschlussZeile]:
    """Jüngster Beschluss je sichtbarer Seite, die neuesten zuerst.

    ``gremium`` filtert (oder ``None`` für alle). Seitenerweiterungen verdecken
    eigene Beschlüsse und steuern eigene Zeilen bei.
    """
    alle = list(
        Beschluss.objects.filter(seite__in=sichtbare_seiten(nutzer))
        .select_related("seite", "gremium")
        .order_by("seite_id", "-datum", "-erstellt", "-id")
        .distinct("seite_id")
    )
    verdeckt = erweiterung.oder(e.verdeckte_beschluesse() for e in erweiterung.alle())
    if verdeckt is not None and alle:
        weg = set(
            Beschluss.objects.filter(verdeckt, pk__in=[b.pk for b in alle]).values_list(
                "pk", flat=True
            )
        )
        alle = [b for b in alle if b.pk not in weg]
    if gremium:
        alle = [b for b in alle if b.gremium_id == gremium.pk]
    zeilen = [
        erweiterung.BeschlussZeile(
            titel=b.seite.titel,
            url=reverse("seiten:ansehen", args=[b.seite_id]),
            gremium=b.gremium.name,
            datum=b.datum,
            erstellt=b.erstellt,
            geaendert=b.stand_id != b.seite.aktueller_stand_id,
        )
        for b in alle
    ]
    for e in erweiterung.alle():
        if e.aktiv():
            zeilen += e.beschluss_zeilen(nutzer, gremium)
    zeilen.sort(key=lambda z: (z.datum, z.erstellt), reverse=True)
    return zeilen
