"""Schalter für Zusatzfunktionen.

Eine App meldet ihre Zusatzfunktion in ``AppConfig.ready()`` mit ``registrieren`` an.
Ob sie wirksam ist, steht in ``Einstellungen.zusatzfunktionen``. Kacheln, Navigation,
Suchquelle und Views fragen nur über ``aktive()``/``ist_an()`` danach.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from functools import wraps
from typing import Literal

from django.http import Http404

from kern.models import Einstellungen


@dataclass(frozen=True)
class Kachel:
    titel: str
    url_name: str
    farbe: Literal["pfirsich", "mint", "himmel", "vanille"]
    symbol: str


@dataclass(frozen=True)
class Zusatzfunktion:
    schluessel: str
    name: str
    beschreibung: str
    kachel: Kachel | None = None
    navigation: tuple[tuple[str, str], ...] | list[tuple[str, str]] = ()
    suchquelle: Callable | None = None
    einrichten_url: str | None = None  # URL-Name; „Einrichten“ in der Verwaltung, wenn an


_REGISTER: dict[str, Zusatzfunktion] = {}


def registrieren(z: Zusatzfunktion) -> None:
    if z.schluessel in _REGISTER:
        raise ValueError(f"Zusatzfunktion {z.schluessel!r} ist schon registriert")
    _REGISTER[z.schluessel] = z


def _abmelden(schluessel: str) -> None:
    """Nur für Tests."""
    _REGISTER.pop(schluessel, None)


def alle() -> list[Zusatzfunktion]:
    return list(_REGISTER.values())


def _eingeschaltet() -> set[str]:
    return set(Einstellungen.laden().zusatzfunktionen or [])


def ist_an(schluessel: str) -> bool:
    return schluessel in _REGISTER and schluessel in _eingeschaltet()


def aktive() -> list[Zusatzfunktion]:
    if not _REGISTER:
        return []  # ohne installierte Zusatzfunktion keine Datenbankabfrage
    an = _eingeschaltet()
    return [z for z in _REGISTER.values() if z.schluessel in an]


def schalten(schluessel: str, an: bool) -> None:
    if schluessel not in _REGISTER:
        raise ValueError(f"Unbekannte Zusatzfunktion {schluessel!r}")
    einstellungen = Einstellungen.laden()
    werte = set(einstellungen.zusatzfunktionen or [])
    if an:
        werte.add(schluessel)
    else:
        werte.discard(schluessel)
    einstellungen.zusatzfunktionen = sorted(werte)
    einstellungen.save(update_fields=["zusatzfunktionen"])


def zusatz_noetig(schluessel: str):
    """View-Decorator: 404, solange die Zusatzfunktion aus ist."""

    def dekorator(view):
        @wraps(view)
        def innen(request, *args, **kwargs):
            if not ist_an(schluessel):
                raise Http404
            return view(request, *args, **kwargs)

        return innen

    return dekorator
