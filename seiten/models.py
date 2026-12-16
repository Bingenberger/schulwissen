from __future__ import annotations

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver


class Bereich(models.Model):
    name = models.CharField("Name", max_length=120)
    eltern = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.SET_NULL, related_name="unterbereiche"
    )
    reihenfolge = models.PositiveIntegerField("Reihenfolge", default=0)

    class Meta:
        ordering = ["reihenfolge", "name"]
        verbose_name = "Bereich"
        verbose_name_plural = "Bereiche"

    def __str__(self) -> str:
        return self.name

    def clean(self):
        if self.eltern_id:
            if self.eltern_id == self.pk:
                raise ValidationError("Ein Bereich kann nicht in sich selbst liegen.")
            if self.eltern.eltern_id:
                raise ValidationError("Bereiche haben höchstens eine Unterebene.")
        if self.pk and self.eltern_id and self.unterbereiche.exists():
            raise ValidationError(
                "Dieser Bereich hat selbst Unterbereiche und kann nicht untergeordnet werden."
            )


class Vorlage(models.Model):
    name = models.CharField("Name", max_length=120)
    inhalt = models.TextField("Inhalt (HTML)", blank=True)
    mit_datum = models.BooleanField("Datum mit heute vorbelegen", default=False)
    reihenfolge = models.PositiveIntegerField("Reihenfolge", default=0)

    class Meta:
        ordering = ["reihenfolge", "name"]
        verbose_name = "Vorlage"
        verbose_name_plural = "Vorlagen"

    def __str__(self) -> str:
        return self.name


class Seite(models.Model):
    titel = models.CharField("Titel", max_length=200)
    inhalt = models.TextField("Inhalt (HTML)", blank=True)
    schlagworte = ArrayField(models.CharField(max_length=60), default=list, blank=True)
    bereich = models.ForeignKey(
        Bereich, null=True, blank=True, on_delete=models.SET_NULL, related_name="seiten"
    )
    nur_betreuung = models.BooleanField("Nur für die Betreuung", default=False)
    # Optional, etwa das Datum einer Sitzung; wie der Bereich nicht Teil des Verlaufs.
    datum = models.DateField("Datum", null=True, blank=True)
    # Kapitel und Unterkapitel eines Konzepts: die Seite, zu der dieses Kapitel gehört.
    oberseite = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="kapitel"
    )
    kapitelstelle = models.PositiveIntegerField(default=0)
    aktueller_stand = models.ForeignKey(
        "Stand", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    geloescht_am = models.DateTimeField(null=True, blank=True)
    geloescht_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    suchvektor = SearchVectorField(null=True, editable=False)
    erstellt = models.DateTimeField(auto_now_add=True)
    geaendert = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["titel"]
        verbose_name = "Seite"
        verbose_name_plural = "Seiten"
        indexes = [GinIndex(fields=["suchvektor"], name="seite_suchvektor_gin")]

    def __str__(self) -> str:
        return self.titel


class Stand(models.Model):
    """Früherer Stand einer Seite (Verlauf)."""

    seite = models.ForeignKey(Seite, on_delete=models.CASCADE, related_name="staende")
    titel = models.CharField(max_length=200)
    inhalt = models.TextField(blank=True)
    schlagworte = ArrayField(models.CharField(max_length=60), default=list, blank=True)
    # Schnappschüsse der Seitenerweiterungen (``seiten.erweiterung``), nach Schlüssel.
    zusatzdaten = models.JSONField(default=dict, blank=True)
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    erstellt = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-erstellt", "-id"]
        verbose_name = "Stand"
        verbose_name_plural = "Stände"

    def __str__(self) -> str:
        return f"{self.titel} ({self.erstellt:%d.%m.%Y})"


class Verweis(models.Model):
    von = models.ForeignKey(Seite, on_delete=models.CASCADE, related_name="verweise_ausgehend")
    nach = models.ForeignKey(Seite, on_delete=models.CASCADE, related_name="verweise_eingehend")
    von_hand = models.BooleanField(default=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["von", "nach"], name="verweis_eindeutig")]

    def __str__(self) -> str:
        return f"{self.von_id} -> {self.nach_id}"


class Gremium(models.Model):
    name = models.CharField("Name", max_length=120, unique=True)
    reihenfolge = models.PositiveIntegerField("Reihenfolge", default=0)

    class Meta:
        ordering = ["reihenfolge", "name"]
        verbose_name = "Gremium"
        verbose_name_plural = "Gremien"

    def __str__(self) -> str:
        return self.name


class Beschluss(models.Model):
    seite = models.ForeignKey(Seite, on_delete=models.CASCADE, related_name="beschluesse")
    gremium = models.ForeignKey(Gremium, on_delete=models.PROTECT, related_name="beschluesse")
    datum = models.DateField("Datum")
    stand = models.ForeignKey(Stand, on_delete=models.PROTECT, related_name="+")
    protokoll_seite = models.ForeignKey(
        Seite, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    protokoll_link = models.URLField("Link zum Protokoll", blank=True)
    # Konzept mit Kapiteln: {str(pk): {"stand": stand_id, "titel": titel}} beim Eintragen.
    kapitel = models.JSONField(default=dict, blank=True)
    eingetragen_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    erstellt = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-datum", "-erstellt", "-id"]
        verbose_name = "Beschluss"
        verbose_name_plural = "Beschlüsse"

    def __str__(self) -> str:
        return f"{self.gremium} {self.datum:%d.%m.%Y}: {self.seite_id}"


class Anhang(models.Model):
    ART = [("upload", "Hochgeladen"), ("nextcloud", "Aus der Nextcloud")]

    seite = models.ForeignKey(Seite, on_delete=models.CASCADE, related_name="anhaenge")
    art = models.CharField(max_length=10, choices=ART, default="upload")
    name = models.CharField("Name", max_length=255)
    datei = models.FileField(upload_to="anhaenge/%Y/", blank=True)
    nextcloud_pfad = models.CharField(max_length=1000, blank=True)
    groesse = models.PositiveBigIntegerField(default=0)
    suchtext = models.TextField(blank=True)
    suchvektor = SearchVectorField(null=True, editable=False)
    hochgeladen_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    erstellt = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["erstellt", "id"]
        verbose_name = "Anhang"
        verbose_name_plural = "Anhänge"
        indexes = [GinIndex(fields=["suchvektor"], name="anhang_suchvektor_gin")]

    def __str__(self) -> str:
        return self.name


@receiver(post_delete, sender=Anhang)
def _datei_mitloeschen(sender, instance, **kwargs):
    """Die Datei verschwindet mit dem Anhang, auch beim Löschen der ganzen Seite."""
    if instance.datei:
        datei = instance.datei
        transaction.on_commit(lambda: datei.delete(save=False))
