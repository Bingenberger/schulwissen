"""Ein Indexierungslauf, z. B. vom Zeitgeber der Schulplattform aufgerufen."""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from kern import konfig
from nextcloud import indexierung


class Command(BaseCommand):
    help = "Prüft fällige Nextcloud-Suchordner und liest geänderte Dateien."

    def add_arguments(self, parser):
        parser.add_argument("--anzahl", type=int, default=50, help="Höchstzahl Dateien.")
        parser.add_argument("--ordner-anzahl", type=int, default=10, help="Höchstzahl Ordner.")
        parser.add_argument("--alle", action="store_true", help="ETags ignorieren.")

    def handle(self, *args, **optionen):
        if optionen["anzahl"] < 1 or optionen["ordner_anzahl"] < 1:
            raise CommandError("--anzahl und --ordner-anzahl müssen mindestens 1 sein.")
        if konfig.nextcloud() is None:
            self.stdout.write("Keine Nextcloud-Verbindung eingerichtet – nichts zu tun.")
            return
        with indexierung.gesperrt() as erhalten:
            if not erhalten:
                self.stdout.write("Eine andere Indexierung läuft gerade – übersprungen.")
                return
            bericht = indexierung.lauf(
                dateibudget=optionen["anzahl"],
                ordnerbudget=optionen["ordner_anzahl"],
                erzwingen=optionen["alle"],
            )
        self.stdout.write(str(bericht))
