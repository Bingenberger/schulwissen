"""Kernmodell: Nutzer mit genau zwei Rollen (Kollegium, Betreuung)."""

from __future__ import annotations

import secrets

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone


def startpasswort() -> str:
    """Zufälliges Startpasswort für ein neues lokales Konto."""
    return secrets.token_urlsafe(12)


class NutzerVerwaltung(BaseUserManager):
    """Anmeldung per E-Mail statt per Benutzername."""

    use_in_migrations = True

    def _anlegen(self, email: str, passwort: str | None, **felder):
        if not email:
            raise ValueError("Ohne E-Mail-Adresse kann kein Konto angelegt werden.")
        nutzer = self.model(email=self.normalize_email(email).lower(), **felder)
        if passwort:
            nutzer.set_password(passwort)
        else:
            nutzer.set_unusable_password()
        nutzer.save(using=self._db)
        return nutzer

    def create_user(self, email: str, password: str | None = None, **felder):
        felder.setdefault("is_staff", False)
        felder.setdefault("is_superuser", False)
        return self._anlegen(email, password, **felder)

    def create_superuser(self, email: str, password: str | None = None, **felder):
        felder["is_staff"] = True
        felder["is_superuser"] = True
        felder.setdefault("ist_betreuung", True)
        return self._anlegen(email, password, **felder)


class Nutzer(AbstractBaseUser, PermissionsMixin):
    """Konto einer Person aus dem Kollegium. Betreuung ist ein Zusatzrecht."""

    email = models.EmailField("E-Mail", unique=True)
    anzeigename = models.CharField("Anzeigename", max_length=120, blank=True)
    kuerzel = models.CharField("Kürzel", max_length=10, blank=True)
    ist_betreuung = models.BooleanField("Betreuung", default=False)
    is_active = models.BooleanField("aktiv", default=True)
    is_staff = models.BooleanField("Zugang zur Notfall-Verwaltung", default=False)
    date_joined = models.DateTimeField("angelegt am", default=timezone.now)

    objects = NutzerVerwaltung()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["anzeigename"]

    class Meta:
        verbose_name = "Nutzer"
        verbose_name_plural = "Nutzer"
        ordering = ["anzeigename"]

    def __str__(self) -> str:
        return self.anzeigename or self.email

    def get_full_name(self) -> str:
        return self.anzeigename or self.email

    def get_short_name(self) -> str:
        return self.vorname

    @property
    def vorname(self) -> str:
        wörter = self.anzeigename.split()
        return wörter[0] if wörter else self.email.split("@")[0]


class OIDCIdentitaet(models.Model):
    """Feste Zuordnung einer Nextcloud-Identität zu einem Schulkonto (nie über die E-Mail)."""

    nutzer = models.ForeignKey(
        Nutzer, on_delete=models.CASCADE, related_name="oidc_identitaeten"
    )
    issuer = models.CharField("Anbieter (Issuer)", max_length=500)
    subject = models.CharField("Kennung in der Nextcloud (sub)", max_length=255)

    class Meta:
        verbose_name = "Nextcloud-Anmeldung"
        verbose_name_plural = "Nextcloud-Anmeldungen"
        constraints = [
            models.UniqueConstraint(fields=["issuer", "subject"], name="oidc_identitaet_eindeutig"),
            models.UniqueConstraint(fields=["nutzer", "issuer"], name="oidc_konto_je_anbieter"),
        ]

    def __str__(self) -> str:
        return f"{self.nutzer} · {self.issuer}"


class Einstellungen(models.Model):
    """Einstellungen der Schule (Singleton, ``pk=1``). Geheimnisse liegen verschlüsselt."""

    schulname = models.CharField("Schulname", max_length=200, blank=True, default="")
    logo = models.FileField("Logo", upload_to="schule/", blank=True)

    nextcloud_url = models.CharField(max_length=300, blank=True, default="")
    nextcloud_nutzer = models.CharField(max_length=200, blank=True, default="")
    nextcloud_passwort_geheim = models.TextField(blank=True, default="")
    nextcloud_geprueft_am = models.DateTimeField(null=True, blank=True)

    oidc_issuer = models.CharField(max_length=300, blank=True, default="")
    oidc_discovery_url = models.CharField(max_length=300, blank=True, default="")
    oidc_client_id = models.CharField(max_length=200, blank=True, default="")
    oidc_client_secret_geheim = models.TextField(blank=True, default="")
    oidc_gruppe = models.CharField(max_length=200, blank=True, default="")
    oidc_gruppen_verfuegbar = models.BooleanField(null=True, blank=True)
    oidc_geprueft_am = models.DateTimeField(null=True, blank=True)

    zusatzfunktionen = models.JSONField(default=list, blank=True)
    uebersprungen = models.JSONField(default=list, blank=True)

    class Meta:
        verbose_name = "Einstellungen"
        verbose_name_plural = "Einstellungen"

    def __str__(self) -> str:
        return self.schulname or "Einstellungen"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def laden(cls) -> Einstellungen:
        objekt, _ = cls.objects.get_or_create(pk=1)
        return objekt
