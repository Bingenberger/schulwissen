"""Explizite Migration mit PostgreSQL-Advisory-Lock je Datenbank."""

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

ALTE_APPS = ("eintragstypen", "fachdaten", "deutsch")
ALT_MELDUNG = (
    "Diese Datenbank stammt aus der alten Schulwissen-Version. "
    "Bitte eine leere Datenbank verwenden (siehe README, Abschnitt Umstieg)."
)


def _ist_altes_schema(cursor) -> bool:
    cursor.execute("SELECT to_regclass('public.kern_dokument') IS NOT NULL")
    if cursor.fetchone()[0]:
        return True
    cursor.execute("SELECT to_regclass('public.django_migrations') IS NOT NULL")
    if not cursor.fetchone()[0]:
        return False
    cursor.execute("SELECT 1 FROM django_migrations WHERE app = ANY(%s) LIMIT 1", [list(ALTE_APPS)])
    return cursor.fetchone() is not None


class Command(BaseCommand):
    help = "Wendet Migrationen exklusiv an; läuft nie beim Start des Webprozesses."

    def handle(self, *args, **options):
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_try_advisory_lock(hashtext(current_database()), 1729)")
            if not cursor.fetchone()[0]:
                raise CommandError("Ein anderer Migrationslauf hält die Datenbanksperre.")
            try:
                if _ist_altes_schema(cursor):
                    raise CommandError(ALT_MELDUNG)
                call_command("migrate", interactive=False)
            finally:
                cursor.execute("SELECT pg_advisory_unlock(hashtext(current_database()), 1729)")
