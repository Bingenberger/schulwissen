"""Ein Konto mit Betreuungsrechten anlegen."""

from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from kern.models import Nutzer, startpasswort


class Command(BaseCommand):
    help = (
        "Legt ein Konto mit Betreuungsrechten an und gibt ein Startpasswort aus. "
        "Ist das Konto vorhanden, werden die Rechte ergänzt, das Konto wieder aktiviert "
        "und – nur mit --passwort – das Passwort neu gesetzt."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument("email")
        parser.add_argument("--name", default="", help="Anzeigename, z. B. „Florian Förster“.")
        parser.add_argument("--kuerzel", default="")
        parser.add_argument(
            "--passwort", default="", help="Wird sonst zufällig erzeugt und hier ausgegeben."
        )

    def handle(self, *args, **optionen) -> None:
        email = optionen["email"].strip().lower()
        if "@" not in email:
            raise CommandError(f"„{email}“ sieht nicht wie eine E-Mail-Adresse aus.")

        passwort = optionen["passwort"] or startpasswort()
        nutzer = Nutzer.objects.filter(email=email).first()

        if nutzer is None:
            Nutzer.objects.create_user(
                email=email,
                password=passwort,
                anzeigename=optionen["name"] or email.split("@")[0],
                kuerzel=optionen["kuerzel"],
                ist_betreuung=True,
                is_staff=True,
                is_superuser=True,
            )
            self.stdout.write(self.style.SUCCESS(f"Konto {email} angelegt."))
            if not optionen["passwort"]:
                self.stdout.write(f"Startpasswort: {passwort}")
                self.stdout.write("Ändere es bitte nach der ersten Anmeldung.")
        else:
            war_aus = not nutzer.is_active
            nutzer.ist_betreuung = nutzer.is_staff = nutzer.is_superuser = True
            nutzer.is_active = True
            felder = ["ist_betreuung", "is_staff", "is_superuser", "is_active"]
            if optionen["passwort"]:
                nutzer.set_password(optionen["passwort"])
                felder.append("password")
            nutzer.save(update_fields=felder)
            self.stdout.write(f"Konto {email} war vorhanden – Rechte ergänzt.")
            if war_aus:
                self.stdout.write("Das Konto war deaktiviert und ist jetzt wieder aktiviert.")
            if optionen["passwort"]:
                self.stdout.write("Passwort neu gesetzt.")
            else:
                self.stdout.write(
                    "Passwort bleibt unverändert. Mit --passwort setzt du ein neues."
                )
