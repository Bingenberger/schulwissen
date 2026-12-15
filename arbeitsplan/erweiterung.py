from __future__ import annotations

from django.db.models import Q
from django.urls import reverse

from kern import zusatz
from seiten.erweiterung import Seitenerweiterung


class ArbeitsplanErweiterung(Seitenerweiterung):
    schluessel = "arbeitsplan"

    def aktiv(self) -> bool:
        return zusatz.ist_an("arbeitsplaene")

    def seiten(self) -> Q:
        return Q(planseite__isnull=False)

    def bereiche(self) -> Q:
        from .models import Arbeitsplan

        return Q(name="Arbeitspläne", eltern__isnull=True) | Q(
            pk__in=Arbeitsplan.objects.values("bereich")
        )

    def _kapitel(self, seite):
        from .models import Planseite

        return (
            Planseite.objects.filter(seite_id=seite.pk, art="kapitel")
            .select_related("plan")
            .first()
        )

    def umleitung(self, seite, aktion: str) -> str | None:
        planseite = self._kapitel(seite)
        if planseite is None:
            return None
        name = "arbeitsplan:kapitel_bearbeiten" if aktion == "bearbeiten" else "arbeitsplan:kapitel"
        return reverse(name, args=[planseite.plan.fach, planseite.kapitel])

    def bereich_umleitung(self, bereich) -> str | None:
        from .models import Arbeitsplan

        plan = Arbeitsplan.objects.filter(bereich=bereich).first()
        if plan is not None:
            return reverse("arbeitsplan:uebersicht", args=[plan.fach])
        if bereich.name == "Arbeitspläne" and bereich.eltern_id is None:
            return reverse("arbeitsplan:liste")
        return None

    def loeschbar(self, seite) -> bool:
        return self._kapitel(seite) is None
