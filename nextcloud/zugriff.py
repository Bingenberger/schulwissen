"""Prüft, welche Nextcloud-Pfade über einen freigegebenen Suchordner erreichbar sind."""

from __future__ import annotations

import posixpath

from django.core.exceptions import PermissionDenied


def pfad_im_ordner(ordner, pfad: str, *, ist_ordner: bool = False) -> str:
    """Gibt den normalisierten Pfad zurück oder wirft ``PermissionDenied``.

    Erlaubt ist nur, was im Suchordner liegt (Vergleich nach Pfadteilen). Ist
    ``unterordner`` aus, sind nur der Ordner selbst und seine Dateien erlaubt.
    ``ist_ordner=True`` markiert einen Pfad, dessen Inhalt aufgelistet werden soll:
    ohne Unterordner darf dann nur der Suchordner selbst gelistet werden, während
    eine Datei direkt darin (``ist_ordner=False``) erlaubt ist.
    """
    pfad = pfad or ""
    if (
        not pfad
        or pfad.startswith("/")
        or "\\" in pfad
        or "\x00" in pfad
        or ".." in pfad.split("/")
    ):
        raise PermissionDenied
    sauber = posixpath.normpath(pfad)
    wurzel = posixpath.normpath(ordner.pfad.strip("/"))
    teile, wurzel_teile = sauber.split("/"), wurzel.split("/")
    if teile[: len(wurzel_teile)] != wurzel_teile:
        raise PermissionDenied
    tiefe = len(teile) - len(wurzel_teile)
    if not ordner.unterordner and (tiefe > 1 or (tiefe == 1 and ist_ordner)):
        raise PermissionDenied
    return sauber
