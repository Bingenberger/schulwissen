"""Werte, die jede Vorlage braucht."""

from __future__ import annotations

from django.utils.functional import SimpleLazyObject

from kern import rechte, zusatz
from kern.models import Einstellungen


def _angemeldet(request) -> bool:
    nutzer = getattr(request, "user", None)
    return bool(nutzer and nutzer.is_authenticated)


def oberflaeche(request) -> dict:
    # Zusatzfunktionen nur für Angemeldete (und höchstens einmal je Anfrage) abfragen.
    aktive = zusatz.aktive() if _angemeldet(request) else []
    return {
        # Erst laden, wenn eine Vorlage den Wert wirklich braucht.
        "schule": SimpleLazyObject(Einstellungen.laden),
        "ist_betreuung": rechte.ist_betreuung(getattr(request, "user", None)),
        "zusatz_kacheln": [z.kachel for z in aktive if z.kachel],
        "zusatz_navigation": [eintrag for z in aktive for eintrag in z.navigation],
    }
