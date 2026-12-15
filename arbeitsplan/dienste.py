"""Arbeitspläne anlegen und pflegen."""

from __future__ import annotations

from django.db import connection, transaction
from django.db.models import Max

from seiten import dienste as seiten_dienste
from seiten.bereinigen import html_bereinigen
from seiten.models import Bereich, Seite, Stand

from . import lehrplan
from .gliederung import KAPITEL, KAPITEL_4_START
from .models import Arbeitsplan, Planseite, Steckbrief, oberbereich_ids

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


def steckbrief_setzen(sb: Steckbrief, daten: dict) -> None:
    """Steckbrief aus Formulardaten füllen (ohne Speichern); fehlende Angaben sind leer."""
    sb.jahrgaenge = sorted({int(j) for j in daten.get("jahrgaenge") or []})
    sb.zeitumfang = daten.get("zeitumfang") or None
    sb.ritual = bool(daten.get("ritual"))
    sb.quartal = "" if sb.ritual else (daten.get("quartal") or "")
    sb.rhythmus = (daten.get("rhythmus") or "").strip() if sb.ritual else ""
    sb.waechst_mit = html_bereinigen(daten.get("waechst_mit") or "") if sb.ritual else ""
    for name in ("zugaenge", "materialien", "leistung"):
        setattr(sb, name, html_bereinigen(daten.get(name) or ""))
    sb.schwerpunkt = list(dict.fromkeys(daten.get("schwerpunkt") or []))
    sb.beruehrt = [k for k in dict.fromkeys(daten.get("beruehrt") or []) if k not in sb.schwerpunkt]
    sb.kooperation_faecher = list(daten.get("kooperation_faecher") or [])
    sb.kooperation_text = (daten.get("kooperation_text") or "").strip()


def vorhaben_anlegen(plan: Arbeitsplan, nutzer, daten: dict) -> Seite:
    """Neues Unterrichtsvorhaben am Ende des Plans; der erste Stand trägt den Steckbrief."""
    with transaction.atomic():
        # Gleichzeitiges Anlegen im selben Plan wartet, damit die Reihenfolge eindeutig bleibt.
        Arbeitsplan.objects.select_for_update().filter(pk=plan.pk).first()

        def vermerken(seite):
            hoechste = plan.planseiten.filter(art="vorhaben").aggregate(m=Max("reihenfolge"))["m"]
            Planseite.objects.create(
                seite=seite, plan=plan, art="vorhaben", reihenfolge=(hoechste or 0) + 1
            )
            sb = Steckbrief(seite=seite)
            steckbrief_setzen(sb, daten)
            sb.save()

        return seiten_dienste.anlegen(
            nutzer,
            daten["titel"],
            daten.get("inhalt") or "",
            bereich=plan.bereich,
            schlagworte=daten.get("schlagworte") or (),
            nur_betreuung=False,
            beim_anlegen=vermerken,
        )


def vorhaben_speichern(
    seite: Seite, nutzer, daten: dict, *, basis_stand_id: int | None, trotzdem: bool
) -> Stand:
    """Vorhaben speichern; eine Änderung nur am Steckbrief ergibt einen neuen Stand.

    Wirft ``seiten.dienste.Konflikt``, wenn inzwischen jemand anderes gespeichert hat.
    """

    def schreiben(gesperrt):
        sb = Steckbrief.objects.filter(seite=gesperrt).first() or Steckbrief(seite=gesperrt)
        steckbrief_setzen(sb, daten)
        sb.save()

    with transaction.atomic():
        return seiten_dienste.speichern(
            seite,
            nutzer,
            titel=daten["titel"],
            inhalt=daten.get("inhalt") or "",
            schlagworte=daten.get("schlagworte") or [],
            bereich=seite.bereich,
            nur_betreuung=False,
            basis_stand_id=basis_stand_id,
            trotzdem=trotzdem,
            beim_speichern=schreiben,
        )
