"""Beschlüsse eintragen und das Siegel einer Seite bestimmen."""

from __future__ import annotations

from dataclasses import dataclass

from .models import Beschluss, Seite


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
