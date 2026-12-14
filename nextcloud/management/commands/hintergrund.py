"""Hintergrundarbeit im App-Container: Nextcloud-Suchordner regelmäßig indexieren.

Läuft als Unterprozess des Gunicorn-Masters (``docker/gunicorn.conf.py``). Mehrere
Instanzen stören sich nicht: Jeder Durchgang holt sich zuerst die Advisory-Lock.
"""

from __future__ import annotations

import logging
import os
import signal
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from kern import konfig
from nextcloud import indexierung
from nextcloud.models import Suchordner

logger = logging.getLogger(__name__)

PAUSE = 60  # Sekunden zwischen zwei Durchgängen
ABSTAND = 15 * 60  # Sekunden zwischen zwei Läufen, außer ein Ordner soll sofort


def _beenden(signum, frame):
    # SystemExit statt sofortigem Abbruch: finally-Blöcke (Sperre, Temp-Ordner) laufen noch.
    raise SystemExit(0)


class Command(BaseCommand):
    help = "Indexiert die Nextcloud-Suchordner regelmäßig im Hintergrund."

    def add_arguments(self, parser):
        parser.add_argument("--einmal", action="store_true", help="Nur ein Durchgang.")

    def handle(self, *args, **optionen):
        if optionen["einmal"]:
            self.durchgang(None)
            return
        eltern = os.getppid()
        signal.signal(signal.SIGTERM, _beenden)
        try:
            os.nice(10)  # Webanfragen gehen vor.
        except OSError:
            pass
        letzter: float | None = None
        while os.getppid() == eltern:  # Gunicorn-Master weg: nicht verwaist weiterlaufen.
            letzter = self.durchgang(letzter)
            close_old_connections()  # Bei Datenbankausfall neu verbinden.
            time.sleep(PAUSE)
        logger.info("Gunicorn-Master beendet – Hintergrundarbeit endet auch.")

    def durchgang(self, letzter: float | None) -> float | None:
        """Ein Durchgang; liefert den Zeitpunkt (``monotonic``) des letzten Laufs."""
        try:
            if konfig.nextcloud() is None:
                return letzter
            jetzt = time.monotonic()
            if (
                letzter is not None
                and jetzt - letzter < ABSTAND
                and not Suchordner.objects.filter(sofort=True).exists()
            ):
                return letzter
            with indexierung.gesperrt() as erhalten:
                if not erhalten:
                    logger.info("Nextcloud-Indexierung läuft schon anderswo.")
                    return letzter
                bericht = indexierung.lauf()
            logger.info("Nextcloud-Indexierung: %s", bericht)
            return jetzt
        except Exception as fehler:  # Die Schleife soll weiterlaufen.
            logger.exception("Nextcloud-Indexierung fehlgeschlagen: %s", fehler)
            return time.monotonic()
