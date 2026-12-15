"""Arbeitspläne anlegen und pflegen."""

from __future__ import annotations

from django.db import connection, transaction

from seiten import dienste as seiten_dienste
from seiten.models import Bereich

from . import lehrplan
from .gliederung import KAPITEL, KAPITEL_4_START
from .models import Arbeitsplan, Planseite, oberbereich_ids

OBERBEREICH = "Arbeitspläne"
# Schlüssel der Datenbanksperre beim Anlegen; gleichzeitige Klicks warten aufeinander.
SPERRE_ANLEGEN = 7_315_001


def plan_anlegen(fach_schluessel: str, nutzer) -> tuple[Arbeitsplan, list[str]]:
    """Arbeitsplan eines Fachs anlegen oder vervollständigen.

    Wiederholbar: Legt nur an, was fehlt (Oberbereich, Bereich, Plan, Kapitel), und
    gibt die Schlüssel der neu angelegten Kapitel zurück.
    """
    fach = lehrplan.fach(fach_schluessel)
    if fach is None:
        raise ValueError(f"Unbekanntes Fach {fach_schluessel!r}")
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_xact_lock(%s)", [SPERRE_ANLEGEN])
        plan = Arbeitsplan.objects.select_related("bereich").filter(fach=fach.schluessel).first()
        if plan is None:
            # Nie einen Bereich nach dem Namen übernehmen: Ohne Plan entsteht ein neuer.
            ober = Bereich.objects.filter(pk__in=oberbereich_ids()).first()
            if ober is None:
                ober = Bereich.objects.create(name=OBERBEREICH)
            bereich = Bereich.objects.create(name=f"Arbeitsplan {fach.name}", eltern=ober)
            plan = Arbeitsplan.objects.create(fach=fach.schluessel, bereich=bereich)
        vorhanden = set(plan.planseiten.filter(art="kapitel").values_list("kapitel", flat=True))
        neu: list[str] = []
        for nummer, kapitel in enumerate(KAPITEL):
            if kapitel.schluessel in vorhanden:
                continue

            def vermerken(seite, kapitel=kapitel, nummer=nummer):
                Planseite.objects.create(
                    seite=seite, plan=plan, art="kapitel", kapitel=kapitel.schluessel,
                    reihenfolge=nummer,
                )  # fmt: skip

            seiten_dienste.anlegen(
                nutzer,
                f"{kapitel.schluessel} {kapitel.titel}",
                KAPITEL_4_START if kapitel.schluessel == "4" else "",
                bereich=plan.bereich,
                beim_anlegen=vermerken,
            )
            neu.append(kapitel.schluessel)
    return plan, neu
