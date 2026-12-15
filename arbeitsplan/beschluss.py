"""Gesamtbeschluss eines Arbeitsplans und sein Siegel auf der Übersicht."""

from __future__ import annotations

from dataclasses import dataclass, field

from django.db import transaction

from seiten.beschluesse import eintragen
from seiten.models import Seite

from .models import Arbeitsplan, Gesamtbeschluss


@dataclass
class PlanSiegel:
    beschluss: Gesamtbeschluss
    geaendert: list[Seite] = field(default_factory=list)
    neu: list[Seite] = field(default_factory=list)
    geloescht: list[Seite] = field(default_factory=list)
    endgueltig_geloescht: list[str] = field(default_factory=list)  # nur noch die Titel

    @property
    def anzahl(self) -> int:
        return (
            len(self.geaendert) + len(self.neu) + len(self.geloescht)
            + len(self.endgueltig_geloescht)
        )  # fmt: skip


def _planseiten(plan: Arbeitsplan):
    """Seiten des Plans: Kapitel in Gliederungsreihenfolge, dann die Vorhaben."""
    return Seite.objects.filter(planseite__plan=plan).order_by(
        "planseite__art", "planseite__reihenfolge", "pk"
    )  # „kapitel“ < „vorhaben“


def beschliessen(
    plan: Arbeitsplan, nutzer, *, gremium, datum, protokoll_seite=None, protokoll_link=""
) -> Gesamtbeschluss:
    """Den ganzen Plan beschließen: je Seite außerhalb des Papierkorbs ein Seitenbeschluss."""
    with transaction.atomic():
        # Gleichzeitiges Beschließen desselben Plans wartet aufeinander.
        Arbeitsplan.objects.select_for_update().filter(pk=plan.pk).first()
        gesamt = Gesamtbeschluss.objects.create(
            plan=plan,
            gremium=gremium,
            datum=datum,
            protokoll_seite=protokoll_seite,
            protokoll_link=protokoll_link,
            eingetragen_von=nutzer,
        )
        seiten = list(
            _planseiten(plan).filter(geloescht_am__isnull=True, aktueller_stand__isnull=False)
        )
        gesamt.seiten = {str(seite.pk): seite.titel for seite in seiten}
        gesamt.save(update_fields=["seiten"])
        gesamt.beschluesse.set(
            [
                eintragen(
                    seite, nutzer, gremium=gremium, datum=datum,
                    protokoll_seite=protokoll_seite, protokoll_link=protokoll_link,
                )  # fmt: skip
                for seite in seiten
            ]
        )
    return gesamt


def siegel_fuer(gesamt: Gesamtbeschluss) -> PlanSiegel:
    """Was sich seit diesem Gesamtbeschluss am Plan geändert hat."""
    s = PlanSiegel(gesamt)
    beschlossen = set()
    for b in gesamt.beschluesse.select_related("seite").order_by(
        "seite__planseite__art", "seite__planseite__reihenfolge", "seite_id"
    ):
        seite = b.seite
        beschlossen.add(seite.pk)
        if seite.geloescht_am is not None:
            s.geloescht.append(seite)
        elif seite.aktueller_stand_id != b.stand_id:
            s.geaendert.append(seite)
    s.neu = list(
        _planseiten(gesamt.plan_id).filter(geloescht_am__isnull=True).exclude(pk__in=beschlossen)
    )
    gespeichert = gesamt.seiten or {}
    noch_da = {
        str(pk)
        for pk in Seite.objects.filter(pk__in=[int(k) for k in gespeichert]).values_list(
            "pk", flat=True
        )
    }
    s.endgueltig_geloescht = [t for k, t in gespeichert.items() if k not in noch_da]
    return s


def siegel(plan: Arbeitsplan) -> PlanSiegel | None:
    """Siegel des letzten Gesamtbeschlusses oder ``None``, solange keiner gefasst ist."""
    gesamt = plan.gesamtbeschluesse.select_related("gremium", "protokoll_seite").first()
    return siegel_fuer(gesamt) if gesamt else None
