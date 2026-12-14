"""„vor 3 Tagen“ – Zeitangaben in Alltagssprache."""

from __future__ import annotations

from datetime import datetime

from django import template
from django.utils import timezone

register = template.Library()

# (Sekunden je Einheit, Einzahl, Mehrzahl im Dativ)
_EINHEITEN = [
    (365 * 86400, "Jahr", "Jahren"),
    (30 * 86400, "Monat", "Monaten"),
    (7 * 86400, "Woche", "Wochen"),
    (86400, "Tag", "Tagen"),
    (3600, "Stunde", "Stunden"),
    (60, "Minute", "Minuten"),
]


@register.filter
def vor_wann(zeitpunkt: datetime | None, jetzt: datetime | None = None) -> str:
    if not zeitpunkt:
        return ""
    sekunden = ((jetzt or timezone.now()) - zeitpunkt).total_seconds()
    for laenge, eins, viele in _EINHEITEN:
        if sekunden >= laenge:
            n = int(sekunden // laenge)
            return f"vor {n} {eins if n == 1 else viele}"
    return "gerade eben"
