"""Werte, die jede Vorlage braucht."""

from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings
from django.urls import reverse
from django.utils.functional import SimpleLazyObject

from kern import rechte, zusatz
from kern.models import Einstellungen
from nextcloud.models import Suchordner


def _angemeldet(request) -> bool:
    nutzer = getattr(request, "user", None)
    return bool(nutzer and nutzer.is_authenticated)


@dataclass(frozen=True)
class NavEintrag:
    titel: str
    url: str
    aktiv: bool


# Hauptbereiche: (Titel, URL-Name, Ansichten, in denen der Eintrag aktiv ist)
_BEREICHE = (
    ("Start", "kern:startseite", {"kern:startseite"}),
    ("Bereiche", "seiten:bereiche", {"seiten:bereiche", "seiten:bereich"}),
    ("Beschlüsse", "seiten:beschluesse", {"seiten:beschluesse"}),
)


def _hauptnavigation(request, zusatz_navigation) -> list[NavEintrag]:
    treffer = getattr(request, "resolver_match", None)
    ansicht = treffer.view_name if treffer else ""
    eintraege = [NavEintrag(t, reverse(name), ansicht in aktiv) for t, name, aktiv in _BEREICHE]
    if Suchordner.objects.exists():
        dateien = "nextcloud:uebersicht"
        eintraege.append(NavEintrag("Dateien", reverse(dateien), ansicht == dateien))
    for titel, name in zusatz_navigation:
        url = reverse(name)
        # Eine Zusatzseite unter „/“ wäre sonst überall aktiv.
        eintraege.append(NavEintrag(titel, url, url != "/" and request.path.startswith(url)))
    return eintraege


def oberflaeche(request) -> dict:
    # Zusatzfunktionen nur für Angemeldete (und höchstens einmal je Anfrage) abfragen.
    angemeldet = _angemeldet(request)
    aktive = zusatz.aktive() if angemeldet else []
    zusatz_navigation = [eintrag for z in aktive for eintrag in z.navigation]
    return {
        # Erst laden, wenn eine Vorlage den Wert wirklich braucht.
        "schule": SimpleLazyObject(Einstellungen.laden),
        "ist_betreuung": rechte.ist_betreuung(getattr(request, "user", None)),
        "zusatz_kacheln": [z.kachel for z in aktive if z.kachel],
        "zusatz_navigation": zusatz_navigation,
        # Kopfleiste; die Abfrage nach Suchordnern läuft erst beim Anzeigen, höchstens einmal.
        "hauptnavigation": (
            SimpleLazyObject(lambda: _hauptnavigation(request, zusatz_navigation))
            if angemeldet
            else []
        ),
        # Für die Prüfung im Browser, bevor eine zu große Datei losgeschickt wird.
        "anhang_max_bytes": settings.ANHANG_MAX_BYTES,
        "anhang_max_mb": f"{settings.ANHANG_MAX_BYTES / (1024 * 1024):.1f}".removesuffix(".0"),
    }
