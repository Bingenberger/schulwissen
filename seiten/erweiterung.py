"""Erweiterungspunkt für Seiten.

Eine App, deren Inhalte normale Seiten sind (etwa die Arbeitspläne), meldet in
``AppConfig.ready()`` eine ``Seitenerweiterung`` an. Der Kern fragt die
registrierten Erweiterungen beim Speichern, Wiederherstellen, im Suchvektor, bei
der Sichtbarkeit, bei den Bereichen, beim Löschen und in der Beschlussübersicht –
ohne die App selbst zu importieren. Alle Methoden haben neutrale Vorgaben.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from functools import reduce
from operator import or_

from django.db.models import Q


@dataclass(frozen=True)
class BeschlussZeile:
    """Eine Zeile der Beschlussübersicht."""

    titel: str
    url: str
    gremium: str
    datum: date
    erstellt: datetime
    geaendert: bool


class Seitenerweiterung:
    schluessel: str = ""
    # Titel einer eigenen Gruppe in der Suche; leer heißt: Treffer bleiben unter „Seiten“.
    suchgruppe: str = ""

    def aktiv(self) -> bool:
        """Ausgeschaltet sind die Seiten aus ``seiten()`` für niemanden sichtbar."""
        return True

    def seiten(self) -> Q:
        """Die Seiten dieser Erweiterung (Q über ``Seite``)."""
        return Q(pk__in=[])

    def bereiche(self) -> Q:
        """Eigene Bereiche (Q über ``Bereich``); sie erscheinen in keiner Bereichsliste."""
        return Q(pk__in=[])

    def schnappschuss(self, seite) -> dict | None:
        """Was im Stand mitgespeichert wird (JSON-fähig) oder ``None``."""
        return None

    def zurueckholen(self, seite, daten: dict) -> None:
        """Einen Schnappschuss beim Wiederherstellen zurückschreiben."""

    def suchtext(self, seite) -> tuple[str, str]:
        """Zusätzlicher Suchtext mit Gewicht B und mit Gewicht C."""
        return ("", "")

    def stand_html(self, stand) -> str:
        """Sicheres HTML für die Ansicht eines Stands (die Erweiterung verantwortet es)."""
        return ""

    def umleitung(self, seite, aktion: str) -> str | None:
        """Eigene Adresse statt ``ansehen``/``bearbeiten`` des Kerns."""
        return None

    def bereich_umleitung(self, bereich) -> str | None:
        """Eigene Adresse für einen eigenen Bereich; ``None`` heißt 404."""
        return None

    def loeschbar(self, seite) -> bool:
        return True

    def verdeckte_beschluesse(self) -> Q:
        """Beschlüsse (Q über ``Beschluss``), die die Übersicht nicht einzeln zeigt."""
        return Q(pk__in=[])

    def beschluss_zeilen(self, nutzer, gremium) -> list[BeschlussZeile]:
        """Eigene Zeilen der Beschlussübersicht; ``gremium`` ist der Filter oder ``None``."""
        return []


_REGISTER: dict[str, Seitenerweiterung] = {}


def registrieren(e: Seitenerweiterung) -> None:
    if e.schluessel in _REGISTER:
        raise ValueError(f"Seitenerweiterung {e.schluessel!r} ist schon registriert")
    _REGISTER[e.schluessel] = e


def _abmelden(schluessel: str) -> None:
    """Nur für Tests."""
    _REGISTER.pop(schluessel, None)


def alle() -> list[Seitenerweiterung]:
    return list(_REGISTER.values())


def oder(bedingungen) -> Q | None:
    """Die Bedingungen mit ODER verknüpft; ``None`` ohne Bedingung."""
    bedingungen = list(bedingungen)
    return reduce(or_, bedingungen) if bedingungen else None


def ausgeblendete_seiten() -> Q | None:
    """Seiten ausgeschalteter Erweiterungen (Q über ``Seite``) oder ``None``."""
    return oder(e.seiten() for e in alle() if not e.aktiv())


def eigene_bereiche() -> Q | None:
    """Bereiche aller Erweiterungen, ob an oder aus (Q über ``Bereich``) oder ``None``."""
    return oder(e.bereiche() for e in alle())
