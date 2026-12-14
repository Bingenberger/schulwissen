from __future__ import annotations

from kern.rechte import ist_betreuung

from .models import Seite


def _aktiv(nutzer) -> bool:
    return bool(nutzer and nutzer.is_authenticated and nutzer.is_active)


def sichtbare_seiten(nutzer):
    """Nicht gelöschte Seiten, die dieser Nutzer sehen darf."""
    if not _aktiv(nutzer):
        return Seite.objects.none()
    seiten = Seite.objects.filter(geloescht_am__isnull=True)
    if not ist_betreuung(nutzer):
        seiten = seiten.filter(nur_betreuung=False)
    return seiten


def darf_bearbeiten(nutzer, seite) -> bool:
    if not _aktiv(nutzer) or seite.geloescht_am is not None:
        return False
    if seite.nur_betreuung and not ist_betreuung(nutzer):
        return False
    return True
