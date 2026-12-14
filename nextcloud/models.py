from __future__ import annotations

from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVectorField
from django.core.exceptions import ValidationError
from django.db import models


class Suchordner(models.Model):
    """Ein Nextcloud-Ordner, dessen Dateien das ganze Kollegium durchsuchen kann."""

    name = models.CharField("Name", max_length=200)
    pfad = models.CharField(
        "Ordner in der Nextcloud", max_length=500, unique=True,
        help_text="Relativ zum technischen Konto, z. B. Kollegium/Konzepte.",
    )
    unterordner = models.BooleanField("Unterordner einbeziehen", default=True)
    sofort = models.BooleanField("Beim nächsten Lauf zuerst", default=False)
    zuletzt_geprueft = models.DateTimeField("Zuletzt geprüft", null=True, blank=True)
    fehler = models.CharField("Problem", max_length=500, blank=True)
    dateizahl = models.PositiveIntegerField("Dateien", default=0)

    class Meta:
        ordering = ["name", "pk"]
        verbose_name = "Suchordner"
        verbose_name_plural = "Suchordner"

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        self.pfad = (self.pfad or "").strip().strip("/")
        teile = self.pfad.split("/")
        if not self.pfad or "://" in self.pfad or any(t in ("", ".", "..") for t in teile):
            raise ValidationError(
                {"pfad": "Gib bitte einen Ordnerpfad ohne Adresse, „.“ oder „..“ an."}
            )
        for anderer in type(self).objects.exclude(pk=self.pk):
            if (
                self.pfad == anderer.pfad
                or (anderer.unterordner and self.pfad.startswith(anderer.pfad + "/"))
                or (self.unterordner and anderer.pfad.startswith(self.pfad + "/"))
            ):
                raise ValidationError(
                    {"pfad": f"Dieser Ordner überschneidet sich mit „{anderer.name}“."}
                )


class NextcloudDatei(models.Model):
    """Eine Datei aus einem Suchordner mit ihrem Suchtext (keine Kopie der Datei)."""

    ordner = models.ForeignKey(Suchordner, on_delete=models.CASCADE, related_name="dateien")
    pfad = models.CharField(max_length=500, unique=True)
    name = models.CharField(max_length=300)
    etag = models.CharField(max_length=500, blank=True)
    geaendert = models.DateTimeField("Geändert in der Nextcloud", null=True, blank=True)
    suchtext = models.TextField(blank=True)
    suchvektor = SearchVectorField(null=True, editable=False)
    geprueft_am = models.DateTimeField(null=True, blank=True)
    fehler = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["pfad"]
        verbose_name = "Nextcloud-Datei"
        verbose_name_plural = "Nextcloud-Dateien"
        indexes = [GinIndex(fields=["suchvektor"], name="nextclouddatei_suchvektor_gin")]

    def __str__(self) -> str:
        return self.pfad
