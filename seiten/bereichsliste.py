"""Oberste Bereiche mit Seitenzahl und Farbe (Startseite, Bereiche, Bereich)."""

from __future__ import annotations

from collections import Counter

from django.db.models import Prefetch

from .formulare import waehlbare_bereiche
from .rechte import sichtbare_seiten

# Reihum wie früher das {% cycle %} der Bereichskacheln.
FARBEN = ("pfirsich", "mint", "himmel", "vanille")


def bereiche_mit_anzahl(nutzer) -> list[dict]:
    """``[{"bereich", "unter", "anzahl", "farbe"}]`` für die obersten wählbaren Bereiche.

    ``anzahl`` zählt die für ``nutzer`` sichtbaren Seiten samt Unterbereichen.
    """
    waehlbar = waehlbare_bereiche()
    oben = waehlbar.filter(eltern__isnull=True).prefetch_related(
        Prefetch("unterbereiche", queryset=waehlbar)
    )
    anzahl = Counter(
        sichtbare_seiten(nutzer)
        .exclude(bereich=None)
        .filter(oberseite__isnull=True)
        .values_list("bereich_id", flat=True)
    )
    liste = []
    for i, b in enumerate(oben):
        unter = list(b.unterbereiche.all())
        liste.append(
            {
                "bereich": b,
                "unter": unter,
                "anzahl": anzahl[b.pk] + sum(anzahl[u.pk] for u in unter),
                "farbe": FARBEN[i % len(FARBEN)],
            }
        )
    return liste
