"""Hochgeladene Anhänge: speichern, Text auslesen, entfernen."""

from __future__ import annotations

import logging
from pathlib import Path

from django.conf import settings
from django.contrib.postgres.search import SearchVector
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Value

from . import extraktion
from .models import Anhang
from .rechte import darf_bearbeiten

logger = logging.getLogger(__name__)


def _mb(byte: int) -> str:
    return f"{byte / (1024 * 1024):.1f}".removesuffix(".0")


def hochladen(seite, nutzer, datei) -> Anhang:
    """Speichert eine Datei als Anhang. Unlesbare Dateien bleiben ohne Suchtext."""
    if not darf_bearbeiten(nutzer, seite):
        raise PermissionDenied
    grenze = settings.ANHANG_MAX_BYTES
    if datei.size > grenze:
        raise ValidationError(
            f"Die Datei ist größer als {_mb(grenze)} MB. "
            "Lege große Dateien bitte in die Nextcloud und verknüpfe sie."
        )
    anhang = Anhang(
        seite=seite,
        art="upload",
        name=Path(datei.name).name[:255] or "Datei",
        groesse=datei.size,
        hochgeladen_von=nutzer,
    )
    anhang.datei.save(anhang.name, datei, save=False)
    try:
        suchtext = ""
        if extraktion.ist_lesbar(anhang.name):
            try:
                suchtext = extraktion.text_holen(Path(anhang.datei.path), anhang.name)
            except extraktion.NichtLesbar as grund:
                logger.info("Anhang %s ohne Suchtext: %s", anhang.name, grund)
        anhang.suchtext = suchtext
        anhang.save()
        Anhang.objects.filter(pk=anhang.pk).update(
            suchvektor=SearchVector(Value(suchtext), weight="C", config="german")
        )
    except Exception:
        anhang.datei.delete(save=False)
        raise
    return anhang


def entfernen(anhang, nutzer) -> None:
    if not darf_bearbeiten(nutzer, anhang.seite):
        raise PermissionDenied
    anhang.delete()
