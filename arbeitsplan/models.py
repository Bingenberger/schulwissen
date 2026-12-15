from __future__ import annotations

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models

from . import lehrplan


class Arbeitsplan(models.Model):
    fach = models.CharField("Fach", max_length=40, unique=True)
    bereich = models.ForeignKey(
        "seiten.Bereich", on_delete=models.PROTECT, related_name="arbeitsplaene"
    )
    erstellt = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Arbeitsplan"
        verbose_name_plural = "Arbeitspläne"

    def __str__(self) -> str:
        return f"Arbeitsplan {self.fach_obj.name if self.fach_obj else self.fach}"

    @property
    def fach_obj(self) -> lehrplan.Fach | None:
        return lehrplan.fach(self.fach)


def oberbereich_ids():
    """Der gemeinsame Oberbereich „Arbeitspläne“ (als Werte-Abfrage der pk).

    Er ist der Elternbereich der Plan-Bereiche – erkannt an den eigenen Einträgen, nie am
    Namen: Ein von Hand angelegter Bereich gleichen Namens bleibt ein normaler Bereich.
    """
    return (
        Arbeitsplan.objects.filter(bereich__eltern__isnull=False)
        .values_list("bereich__eltern", flat=True)
        .distinct()
    )


class Planseite(models.Model):
    ART = [("kapitel", "Kapitel"), ("vorhaben", "Unterrichtsvorhaben")]

    seite = models.OneToOneField("seiten.Seite", on_delete=models.CASCADE, related_name="planseite")
    plan = models.ForeignKey(Arbeitsplan, on_delete=models.CASCADE, related_name="planseiten")
    art = models.CharField("Art", max_length=10, choices=ART)
    kapitel = models.CharField("Kapitel", max_length=5, blank=True)
    reihenfolge = models.PositiveIntegerField("Reihenfolge", default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["plan", "kapitel"],
                condition=models.Q(art="kapitel"),
                name="ap_kapitel_je_plan_eindeutig",
            )
        ]

    def __str__(self) -> str:
        return f"{self.plan} – {self.kapitel or self.seite}"


class Steckbrief(models.Model):
    QUARTALE = [
        ("Q1", "Q1 (Aug–Okt)"),
        ("Q2", "Q2 (Nov–Jan)"),
        ("Q3", "Q3 (Feb–Apr)"),
        ("Q4", "Q4 (Mai–Jul)"),
    ]
    TEXTFELDER = ("waechst_mit", "zugaenge", "materialien", "leistung")

    seite = models.OneToOneField(
        "seiten.Seite", on_delete=models.CASCADE, related_name="steckbrief"
    )
    jahrgaenge = ArrayField(models.PositiveSmallIntegerField(), default=list)
    zeitumfang = models.PositiveSmallIntegerField("Zeitumfang (Stunden)", null=True, blank=True)
    quartal = models.CharField("Quartal", max_length=2, blank=True, choices=QUARTALE)
    ritual = models.BooleanField("Ritual", default=False)
    rhythmus = models.CharField("Rhythmus", max_length=120, blank=True)
    waechst_mit = models.TextField("So wächst es mit", blank=True)
    schwerpunkt = ArrayField(models.CharField(max_length=20), default=list, blank=True)
    beruehrt = ArrayField(models.CharField(max_length=20), default=list, blank=True)
    zugaenge = models.TextField("Didaktische bzw. methodische Zugänge", blank=True)
    materialien = models.TextField("Materialien / Medien / außerschulische Angebote", blank=True)
    leistung = models.TextField("Lernerfolgsüberprüfung / Leistungsbewertung", blank=True)
    kooperation_faecher = ArrayField(models.CharField(max_length=40), default=list, blank=True)
    kooperation_text = models.CharField("Kooperation", max_length=300, blank=True)

    def __str__(self) -> str:
        return f"Steckbrief {self.seite}"

    FELDER = (
        "jahrgaenge",
        "zeitumfang",
        "quartal",
        "ritual",
        "rhythmus",
        "waechst_mit",
        "schwerpunkt",
        "beruehrt",
        "zugaenge",
        "materialien",
        "leistung",
        "kooperation_faecher",
        "kooperation_text",
    )

    def als_dict(self) -> dict:
        """Alle Felder als JSON-Grundtypen (Listen, Texte, Zahlen, Wahrheitswerte, None)."""
        return {
            "jahrgaenge": [int(j) for j in self.jahrgaenge or []],
            "zeitumfang": self.zeitumfang,
            "quartal": self.quartal or "",
            "ritual": bool(self.ritual),
            "rhythmus": self.rhythmus or "",
            "waechst_mit": self.waechst_mit or "",
            "schwerpunkt": [str(k) for k in self.schwerpunkt or []],
            "beruehrt": [str(k) for k in self.beruehrt or []],
            "zugaenge": self.zugaenge or "",
            "materialien": self.materialien or "",
            "leistung": self.leistung or "",
            "kooperation_faecher": [str(f) for f in self.kooperation_faecher or []],
            "kooperation_text": self.kooperation_text or "",
        }

    def anzeige(self, fach_schluessel: str) -> dict:
        """Was die Ansicht des Steckbriefs außer den Feldern braucht."""
        kooperation = [
            (lehrplan.KUERZEL.get(s, s), f.name if (f := lehrplan.fach(s)) else s)
            for s in self.kooperation_faecher or []
        ]
        from .uebersicht import jahrgang_kurz  # die Übersicht braucht dieses Modul

        return {
            "jahrgang": jahrgang_kurz(self.jahrgaenge or []),
            "quartal": dict(self.QUARTALE).get(self.quartal, ""),
            "gruppen": lehrplan.kompetenz_gruppen(fach_schluessel, self.schwerpunkt, self.beruehrt),
            "kooperation": kooperation,
            "kooperation_kuerzel": ", ".join(k for k, _ in kooperation),
        }

    def aus_dict(self, d: dict) -> None:
        """Werte zurückschreiben (ohne Speichern); fehlende Schlüssel nehmen die Vorgabe."""
        for name in self.FELDER:
            feld = self._meta.get_field(name)
            if name in d:
                wert = d[name]
                if isinstance(feld, ArrayField):
                    wert = list(wert or [])
            elif feld.has_default():
                wert = feld.get_default()
            elif feld.null:
                wert = None
            else:
                wert = ""
            setattr(self, name, wert)


class Gesamtbeschluss(models.Model):
    plan = models.ForeignKey(
        Arbeitsplan, on_delete=models.CASCADE, related_name="gesamtbeschluesse"
    )
    gremium = models.ForeignKey(
        "seiten.Gremium", on_delete=models.PROTECT, related_name="gesamtbeschluesse"
    )
    datum = models.DateField("Datum")
    protokoll_seite = models.ForeignKey(
        "seiten.Seite", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    protokoll_link = models.URLField("Link zum Protokoll", blank=True)
    eingetragen_von = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    erstellt = models.DateTimeField(auto_now_add=True)
    beschluesse = models.ManyToManyField("seiten.Beschluss", related_name="gesamtbeschluesse")
    # Beschlossene Seiten als {str(pk): Titel}: Endgültig gelöschte Seiten verlieren ihre
    # Beschlüsse, sollen aber im Siegel als „endgültig gelöscht“ weiter auffallen.
    seiten = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-datum", "-erstellt", "-id"]

    def __str__(self) -> str:
        return f"{self.plan}, {self.datum}"
