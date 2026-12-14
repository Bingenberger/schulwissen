"""Werte, die jede Vorlage braucht."""

from __future__ import annotations

from django.utils.functional import SimpleLazyObject

from kern import rechte
from kern.models import Einstellungen


def oberflaeche(request) -> dict:
    return {
        # Erst laden, wenn eine Vorlage den Wert wirklich braucht.
        "schule": SimpleLazyObject(Einstellungen.laden),
        "ist_betreuung": rechte.ist_betreuung(getattr(request, "user", None)),
        # Kacheln der eingeschalteten Zusatzfunktionen (kommt mit Task 12).
        "zusatz_kacheln": [],
    }
