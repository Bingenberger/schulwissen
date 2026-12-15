"""Arbeitspläne: Liste, Einrichten, Übersicht und Kapitelseiten."""

from __future__ import annotations

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from kern.rechte import ist_betreuung
from kern.zusatz import zusatz_noetig
from seiten import beschluesse as beschluss_dienst
from seiten import dienste as seiten_dienste
from seiten.bereinigen import html_bereinigen
from seiten.models import Seite
from seiten.rechte import darf_bearbeiten, sichtbare_seiten

from . import lehrplan
from .dienste import plan_anlegen
from .formulare import KapitelFormular
from .gliederung import KAPITEL
from .models import Arbeitsplan, Planseite

_HINWEIS = {k.schluessel: k.hinweis for k in KAPITEL}


def _nur_betreuung(view):
    """Nur für die Betreuung – sonst die freundliche Seite der Verwaltung mit Status 403."""

    @wraps(view)
    def huelle(request, *args, **kwargs):
        if not ist_betreuung(request.user):
            return render(request, "verwaltung/kein_zugang.html", status=403)
        return view(request, *args, **kwargs)

    return huelle


def _plan(fach: str) -> Arbeitsplan:
    if lehrplan.fach(fach) is None:
        raise Http404
    return get_object_or_404(Arbeitsplan.objects.select_related("bereich__eltern"), fach=fach)


def _kapitelseiten(plan: Arbeitsplan) -> list[Planseite]:
    return list(
        plan.planseiten.filter(art="kapitel", seite__geloescht_am__isnull=True)
        .select_related("seite")
        .order_by("reihenfolge")
    )


def _rang(schluessel: str) -> tuple[int, ...]:
    return tuple(int(teil) for teil in schluessel.split("."))


def _kopf(plan: Arbeitsplan, aktuell: str = "") -> dict:
    """Kopf eines Arbeitsplans: Kapitel in Gliederungsreihenfolge, 2.1 ist die Übersicht."""
    kapitel = [
        (p.kapitel, p.seite.titel, reverse("arbeitsplan:kapitel", args=[plan.fach, p.kapitel]))
        for p in _kapitelseiten(plan)
    ]
    kapitel.append(
        ("2.1", "2.1 Unterrichtsvorhaben", reverse("arbeitsplan:uebersicht", args=[plan.fach]))
    )
    kapitel.sort(key=lambda k: _rang(k[0]))
    return {"plan": plan, "kapitel": kapitel, "aktuell": aktuell}


@login_required
@zusatz_noetig("arbeitsplaene")
def liste(request):
    rang = {f.schluessel: i for i, f in enumerate(lehrplan.faecher())}
    plaene = sorted(Arbeitsplan.objects.all(), key=lambda p: rang.get(p.fach, len(rang)))
    return render(
        request,
        "arbeitsplan/liste.html",
        {"plaene": plaene, "betreuung": ist_betreuung(request.user)},
    )


@login_required
@zusatz_noetig("arbeitsplaene")
@_nur_betreuung
def einrichten(request):
    vorhanden = set(Arbeitsplan.objects.values_list("fach", flat=True))
    faecher = [(f, f.schluessel in vorhanden) for f in lehrplan.faecher()]
    return render(request, "arbeitsplan/einrichten.html", {"faecher": faecher})


@login_required
@zusatz_noetig("arbeitsplaene")
@_nur_betreuung
@require_POST
def anlegen(request, fach):
    fach_obj = lehrplan.fach(fach)
    if fach_obj is None:
        raise Http404
    schon_da = Arbeitsplan.objects.filter(fach=fach).exists()
    _, neu = plan_anlegen(fach, request.user)
    if not schon_da:
        messages.success(request, f"Der Arbeitsplan {fach_obj.name} ist angelegt.")
    elif neu:
        messages.success(request, "Ergänzt: Kapitel " + ", ".join(neu))
    else:
        messages.success(request, "Alles vollständig.")
    return redirect("arbeitsplan:einrichten")


@login_required
@zusatz_noetig("arbeitsplaene")
def uebersicht(request, fach):
    plan = _plan(fach)
    return render(request, "arbeitsplan/uebersicht.html", _kopf(plan, "2.1"))


def _kapitel(request, fach, schluessel) -> tuple[Arbeitsplan, Seite]:
    plan = _plan(fach)
    planseite = get_object_or_404(
        Planseite.objects.select_related("seite__aktueller_stand__autor"),
        plan=plan,
        art="kapitel",
        kapitel=schluessel,
    )
    # Kapitelseiten lassen sich nicht löschen; liegt doch eine im Papierkorb, gibt es sie nicht.
    seite = get_object_or_404(sichtbare_seiten(request.user), pk=planseite.seite_id)
    return plan, seite


@login_required
@zusatz_noetig("arbeitsplaene")
def kapitel(request, fach, schluessel):
    plan, seite = _kapitel(request, fach, schluessel)
    return render(
        request,
        "arbeitsplan/kapitel.html",
        {
            **_kopf(plan, schluessel),
            "seite": seite,
            "hinweis": _HINWEIS.get(schluessel, ""),
            "verwandte": seiten_dienste.verwandte(seite, request.user),
            "darf_bearbeiten": darf_bearbeiten(request.user, seite),
            "beschluss": beschluss_dienst.stand_fuer(seite),
        },
    )


@login_required
@zusatz_noetig("arbeitsplaene")
def kapitel_bearbeiten(request, fach, schluessel):
    plan, seite = _kapitel(request, fach, schluessel)
    if not darf_bearbeiten(request.user, seite):
        raise PermissionDenied
    ziel = reverse("arbeitsplan:kapitel", args=[fach, schluessel])

    if request.method == "POST":
        formular = KapitelFormular(request.POST)
        if formular.is_valid():
            d = formular.cleaned_data
            try:
                seiten_dienste.speichern(
                    seite,
                    request.user,
                    titel=seite.titel,
                    inhalt=d["inhalt"],
                    schlagworte=d["schlagworte"],
                    bereich=seite.bereich,
                    nur_betreuung=False,
                    basis_stand_id=d["basis_stand_id"],
                    trotzdem=d["trotzdem"],
                )
            except seiten_dienste.Konflikt as konflikt:
                return _konflikt(request, seite, formular, konflikt.aktuell)
            messages.success(request, "Gespeichert.")
            return redirect(ziel)
    else:
        formular = KapitelFormular(
            initial={
                "inhalt": seite.inhalt,
                "schlagworte": ", ".join(seite.schlagworte),
                "basis_stand_id": seite.aktueller_stand_id,
            }
        )
    return render(
        request,
        "arbeitsplan/kapitel_bearbeiten.html",
        {
            **_kopf(plan, schluessel),
            "seite": seite,
            "formular": formular,
            "zurueck": ziel,
            "hinweis": _HINWEIS.get(schluessel, ""),
            "hand_verwandte": list(
                sichtbare_seiten(request.user)
                .filter(verweise_eingehend__von=seite, verweise_eingehend__von_hand=True)
                .order_by("titel")
            ),
            "darf_bearbeiten": True,
        },
    )


def _konflikt(request, seite, formular, aktuell):
    daten = request.POST.copy()
    daten["basis_stand_id"] = str(aktuell.pk) if aktuell else ""
    daten["trotzdem"] = "1"
    return render(
        request,
        "seiten/konflikt.html",
        {
            "seite": seite,
            "aktuell": aktuell,
            "meine_titel": seite.titel,
            "mein_inhalt": html_bereinigen(formular.cleaned_data["inhalt"]),
            "formular": KapitelFormular(daten),
            "aktion": request.path,
        },
        status=409,
    )
