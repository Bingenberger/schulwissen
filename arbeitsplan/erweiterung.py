from __future__ import annotations

from django.db.models import Q
from django.template.loader import render_to_string
from django.urls import reverse

from kern import zusatz
from seiten.bereinigen import nur_text
from seiten.erweiterung import BeschlussZeile, Seitenerweiterung


class ArbeitsplanErweiterung(Seitenerweiterung):
    schluessel = "arbeitsplan"
    suchgruppe = "Arbeitspläne"

    def aktiv(self) -> bool:
        return zusatz.ist_an("arbeitsplaene")

    def seiten(self) -> Q:
        return Q(planseite__isnull=False)

    def bereiche(self) -> Q:
        from .models import Arbeitsplan, oberbereich_ids

        return Q(pk__in=Arbeitsplan.objects.values("bereich")) | Q(pk__in=oberbereich_ids())

    def _planseite(self, seite_id, art=None):
        from .models import Planseite

        planseiten = Planseite.objects.filter(seite_id=seite_id).select_related("plan")
        return (planseiten.filter(art=art) if art else planseiten).first()

    def _kapitel(self, seite):
        return self._planseite(seite.pk, "kapitel")

    def _steckbrief(self, seite_id):
        from .models import Steckbrief

        return Steckbrief.objects.filter(seite_id=seite_id).first()

    def schnappschuss(self, seite) -> dict | None:
        sb = self._steckbrief(seite.pk)
        return sb.als_dict() if sb else None

    def zurueckholen(self, seite, daten: dict) -> None:
        from .models import Steckbrief

        sb = self._steckbrief(seite.pk) or Steckbrief(seite_id=seite.pk)
        sb.aus_dict(daten)
        sb.save()

    def suchtext(self, seite) -> tuple[str, str]:
        from . import lehrplan

        sb = self._steckbrief(seite.pk)
        planseite = self._planseite(seite.pk, "vorhaben")
        if sb is None or planseite is None:
            return ("", "")
        b = [nur_text(getattr(sb, name)) for name in sb.TEXTFELDER]
        b += [sb.rhythmus, sb.kooperation_text]
        index = lehrplan.kompetenz_index(planseite.plan.fach)
        c = [index[k].text for k in [*sb.schwerpunkt, *sb.beruehrt] if k in index]
        return (" ".join(t for t in b if t), " ".join(c))

    def stand_html(self, stand) -> str:
        from .models import Steckbrief

        daten = (stand.zusatzdaten or {}).get(self.schluessel)
        planseite = self._planseite(stand.seite_id, "vorhaben")
        if daten is None or planseite is None:
            return ""
        sb = Steckbrief(seite_id=stand.seite_id)
        sb.aus_dict(daten)
        # Die Vorlage escapet selbst; Editor-Felder laufen durch „bereinigt“.
        return render_to_string(
            "arbeitsplan/_steckbrief.html",
            {"steckbrief": sb, "titel": stand.titel, **sb.anzeige(planseite.plan.fach)},
        )

    def umleitung(self, seite, aktion: str) -> str | None:
        planseite = self._planseite(seite.pk)
        if planseite is None:
            return None
        if planseite.art == "vorhaben":
            name = "vorhaben_bearbeiten" if aktion == "bearbeiten" else "vorhaben"
            return reverse(f"arbeitsplan:{name}", args=[seite.pk])
        name = "arbeitsplan:kapitel_bearbeiten" if aktion == "bearbeiten" else "arbeitsplan:kapitel"
        return reverse(name, args=[planseite.plan.fach, planseite.kapitel])

    def bereich_umleitung(self, bereich) -> str | None:
        from .models import Arbeitsplan, oberbereich_ids

        plan = Arbeitsplan.objects.filter(bereich=bereich).first()
        if plan is not None:
            return reverse("arbeitsplan:uebersicht", args=[plan.fach])
        if bereich.pk in set(oberbereich_ids()):
            return reverse("arbeitsplan:liste")
        return None

    def loeschbar(self, seite) -> bool:
        return self._kapitel(seite) is None

    def verdeckte_beschluesse(self) -> Q:
        from .models import Gesamtbeschluss

        return Q(pk__in=Gesamtbeschluss.beschluesse.through.objects.values("beschluss_id"))

    def beschluss_zeilen(self, nutzer, gremium) -> list[BeschlussZeile]:
        """Je Arbeitsplan eine Zeile: der neueste Gesamtbeschluss (im gewählten Gremium)."""
        from .beschluss import siegel_fuer
        from .models import Gesamtbeschluss

        gesamt = Gesamtbeschluss.objects.select_related("plan", "gremium")
        if gremium is not None:
            gesamt = gesamt.filter(gremium=gremium)
        neueste = gesamt.order_by("plan_id", "-datum", "-erstellt", "-id").distinct("plan_id")
        return [
            BeschlussZeile(
                titel=str(g.plan),  # „Arbeitsplan Deutsch“
                url=reverse("arbeitsplan:uebersicht", args=[g.plan.fach]),
                gremium=g.gremium.name,
                datum=g.datum,
                erstellt=g.erstellt,
                geaendert=siegel_fuer(g).anzahl > 0,
            )
            for g in neueste
        ]
