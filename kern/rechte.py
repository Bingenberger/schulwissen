"""Alle Zugriffsentscheidungen an einer Stelle."""

from __future__ import annotations


def ist_betreuung(nutzer) -> bool:
    """Angemeldet, aktiv und Betreuung (oder Superuser)."""
    if not (nutzer and nutzer.is_authenticated and nutzer.is_active):
        return False
    return bool(nutzer.ist_betreuung or nutzer.is_superuser)
