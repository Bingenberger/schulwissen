"""Kernmodell: Nutzer mit genau zwei Rollen (Kollegium, Betreuung)."""

from __future__ import annotations

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone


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
