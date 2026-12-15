from __future__ import annotations

from kern.rechte import ist_betreuung

from .erweiterung import ausgeblendete_seiten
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
    return ohne_ausgeblendete(seiten)


def ohne_ausgeblendete(seiten):
    """Ohne die Seiten ausgeschalteter Seitenerweiterungen – für alle, auch die Betreuung."""
    verborgen = ausgeblendete_seiten()
    return seiten if verborgen is None else seiten.exclude(verborgen)


def ist_ausgeblendet(seite) -> bool:
    """Gehört die Seite zu einer ausgeschalteten Seitenerweiterung?"""
    verborgen = ausgeblendete_seiten()
    return verborgen is not None and Seite.objects.filter(verborgen, pk=seite.pk).exists()


def darf_bearbeiten(nutzer, seite) -> bool:
    if not _aktiv(nutzer) or seite.geloescht_am is not None:
        return False
    if seite.nur_betreuung and not ist_betreuung(nutzer):
        return False
    return True
