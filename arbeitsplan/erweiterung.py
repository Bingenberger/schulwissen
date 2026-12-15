from __future__ import annotations

from django.db.models import Q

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
