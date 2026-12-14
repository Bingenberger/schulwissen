"""Gespeichertes Seiten-HTML ausgeben – beim Anzeigen noch einmal bereinigt.

Beim Speichern wird schon bereinigt. Das hier ist die zweite Sicherung, falls
doch einmal etwas an ``dienste.speichern`` vorbei in die Datenbank kommt.
"""

from __future__ import annotations

from django import template
from django.utils.safestring import mark_safe

from seiten.bereinigen import html_bereinigen

register = template.Library()


@register.filter
def bereinigt(html) -> str:
    return mark_safe(html_bereinigen(str(html or "")))  # gerade bereinigt
