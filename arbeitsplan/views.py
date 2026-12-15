"""Arbeitspläne: Liste, Einrichten, Übersicht, Kapitelseiten, Vorhaben, Beschluss und Druck."""

from __future__ import annotations

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.views.decorators.http import require_POST

from kern.rechte import ist_betreuung
from kern.zusatz import zusatz_noetig
from seiten import beschluesse as beschluss_dienst
from seiten import dienste as seiten_dienste
from seiten.bereinigen import html_bereinigen
from seiten.formulare import BeschlussFormular
from seiten.models import Seite
from seiten.rechte import darf_bearbeiten, sichtbare_seiten

from . import dienste, lehrplan
from .beschluss import beschliessen as plan_beschliessen
from .beschluss import siegel
from .dienste import plan_anlegen, steckbrief_setzen, vorhaben_anlegen, vorhaben_speichern
from .formulare import KapitelFormular, SteckbriefFormular
from .gliederung import KAPITEL
from .models import Arbeitsplan, Planseite, Steckbrief
from .uebersicht import uebersicht as uebersicht_daten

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
    jahrgang = _jahrgang(request.GET.get("jahrgang"))
    daten = uebersicht_daten(plan, request.user, jahrgang)
    return render(
        request,
        "arbeitsplan/uebersicht.html",
        {
            **_kopf(plan, "2.1"),
            "u": daten,
            "jahrgang": jahrgang,
            "jahrgaenge": (1, 2, 3, 4),
            "leer": not (daten.rituale or daten.gruppen),
            "siegel": siegel(plan),
        },
    )


@login_required
@zusatz_noetig("arbeitsplaene")
def beschliessen(request, fach):
    """Den ganzen Arbeitsplan beschließen – darf das ganze Kollegium wie bei Seiten."""
    plan = _plan(fach)
    sichtbar = sichtbare_seiten(request.user)
    if request.method == "POST":
        formular = BeschlussFormular(request.POST, sichtbar=sichtbar)
        if formular.is_valid():
            d = formular.cleaned_data
            plan_beschliessen(
                plan,
                request.user,
                gremium=d["gremium"],
                datum=d["datum"],
                protokoll_seite=d["protokoll_seite"],
                protokoll_link=d["protokoll_link"],
            )
            messages.success(request, "Der Arbeitsplan ist beschlossen.")
            return redirect("arbeitsplan:uebersicht", fach=plan.fach)
    else:
        formular = BeschlussFormular(initial={"datum": timezone.localdate()}, sichtbar=sichtbar)
    anzahl = plan.planseiten.filter(
        seite__geloescht_am__isnull=True, seite__aktueller_stand__isnull=False
    ).count()
    return render(
        request,
        "arbeitsplan/beschliessen.html",
        {**_kopf(plan), "formular": formular, "anzahl": anzahl},
    )


@login_required
@zusatz_noetig("arbeitsplaene")
def drucken(request, fach):
    """Der ganze Plan auf einer Seite in QUA-LiS-Reihenfolge, zum Drucken oder als PDF."""
    plan = _plan(fach)
    kapitel = _kapitelseiten(plan)
    daten = uebersicht_daten(plan, request.user)

    def kasten(z):
        return {"seite": z.seite, **_steckbrief_kontext(z.steckbrief, plan, z.seite.titel)}

    return render(
        request,
        "arbeitsplan/drucken.html",
        {
            "plan": plan,
            "vorne": [p.seite for p in kapitel if p.kapitel == "1"],
            "zwei": [p.seite for p in kapitel if p.kapitel.startswith("2.")],
            "hinten": [p.seite for p in kapitel if p.kapitel in ("3", "4")],
            "rituale": [kasten(z) for z in daten.rituale],
            "gruppen": [(ueber, [kasten(z) for z in zeilen]) for ueber, zeilen in daten.gruppen],
            "siegel": siegel(plan),
        },
    )


def _jahrgang(wert) -> int | None:
    """Jahrgang aus dem Filter; alles andere heißt „alle“."""
    return int(wert) if wert in ("1", "2", "3", "4") else None


@login_required
@zusatz_noetig("arbeitsplaene")
@require_POST
def verschieben(request, pk):
    planseite = get_object_or_404(
        Planseite.objects.select_related("plan"), seite_id=pk, art="vorhaben"
    )
    seite = get_object_or_404(sichtbare_seiten(request.user), pk=pk)
    if not darf_bearbeiten(request.user, seite):
        raise PermissionDenied
    richtung = request.POST.get("richtung")
    if richtung not in ("hoch", "runter"):
        return HttpResponseBadRequest("Unbekannte Richtung")
    dienste.verschieben(seite, richtung)
    ziel = reverse("arbeitsplan:uebersicht", args=[planseite.plan.fach])
    jahrgang = _jahrgang(request.POST.get("jahrgang"))
    if jahrgang is not None:
        ziel += f"?jahrgang={jahrgang}"
    return redirect(ziel)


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


# --- Unterrichtsvorhaben -----------------------------------------------------


def _vorhaben(request, pk) -> tuple[Arbeitsplan, Seite, Steckbrief]:
    """Plan, Seite und Steckbrief; die Seite kommt wie beim Kapitel aus ``sichtbare_seiten``.

    Liegt sie im Papierkorb, kommt sie trotzdem zurück (der Aufrufer zeigt den Hinweis
    mit 410) – aber nur, wenn sie sonst sichtbar wäre.
    """
    planseite = get_object_or_404(
        Planseite.objects.select_related("plan__bereich__eltern"), seite_id=pk, art="vorhaben"
    )
    mit = ("aktueller_stand__autor", "geloescht_von")
    seite = sichtbare_seiten(request.user).select_related(*mit).filter(pk=pk).first()
    if seite is None:
        seite = get_object_or_404(
            Seite.objects.select_related(*mit), pk=pk, geloescht_am__isnull=False
        )
        if seite.nur_betreuung and not ist_betreuung(request.user):
            raise Http404
    steckbrief = Steckbrief.objects.filter(seite=seite).first() or Steckbrief(seite=seite)
    return planseite.plan, seite, steckbrief


def _papierkorb_hinweis(request, seite):
    antwort = render(request, "seiten/papierkorb_hinweis.html", {"seite": seite}, status=410)
    add_never_cache_headers(antwort)  # sonst bliebe der Hinweis nach dem Zurückholen stehen
    return antwort


def _steckbrief_kontext(steckbrief, plan, titel) -> dict:
    return {"steckbrief": steckbrief, "titel": titel, **steckbrief.anzeige(plan.fach)}


def _formular_kontext(plan, formular, **mehr) -> dict:
    return {
        **_kopf(plan),
        "formular": formular,
        "auswahl": formular.kompetenz_auswahl(),
        **mehr,
    }


@login_required
@zusatz_noetig("arbeitsplaene")
def vorhaben_neu(request, fach):
    plan = _plan(fach)
    if request.method == "POST":
        formular = SteckbriefFormular(plan, request.POST)
        if formular.is_valid():
            seite = vorhaben_anlegen(plan, request.user, formular.cleaned_data)
            messages.success(request, f"„{seite.titel}“ ist angelegt.")
            return redirect("arbeitsplan:vorhaben", pk=seite.pk)
    else:
        formular = SteckbriefFormular(plan)
    return render(
        request,
        "arbeitsplan/vorhaben_formular.html",
        _formular_kontext(
            plan, formular,
            seite=None, zurueck=reverse("arbeitsplan:uebersicht", args=[plan.fach]),
        ),
    )  # fmt: skip


@login_required
@zusatz_noetig("arbeitsplaene")
def vorhaben(request, pk):
    plan, seite, steckbrief = _vorhaben(request, pk)
    if seite.geloescht_am:
        return _papierkorb_hinweis(request, seite)
    return render(
        request,
        "arbeitsplan/vorhaben.html",
        {
            **_kopf(plan),
            **_steckbrief_kontext(steckbrief, plan, seite.titel),
            "seite": seite,
            "verwandte": seiten_dienste.verwandte(seite, request.user),
            "darf_bearbeiten": darf_bearbeiten(request.user, seite),
            "beschluss": beschluss_dienst.stand_fuer(seite),
        },
    )


@login_required
@zusatz_noetig("arbeitsplaene")
def vorhaben_bearbeiten(request, pk):
    plan, seite, steckbrief = _vorhaben(request, pk)
    if seite.geloescht_am:
        return _papierkorb_hinweis(request, seite)
    if not darf_bearbeiten(request.user, seite):
        raise PermissionDenied
    ziel = reverse("arbeitsplan:vorhaben", args=[seite.pk])

    if request.method == "POST":
        formular = SteckbriefFormular(plan, request.POST, vorhanden=steckbrief)
        if formular.is_valid():
            d = formular.cleaned_data
            try:
                vorhaben_speichern(
                    seite, request.user, d,
                    basis_stand_id=d["basis_stand_id"], trotzdem=d["trotzdem"],
                )  # fmt: skip
            except seiten_dienste.Konflikt as konflikt:
                return _vorhaben_konflikt(request, plan, seite, formular, konflikt.aktuell)
            messages.success(request, "Gespeichert.")
            return redirect(ziel)
    else:
        formular = SteckbriefFormular(
            plan,
            initial={
                **steckbrief.als_dict(),
                "titel": seite.titel,
                "inhalt": seite.inhalt,
                "schlagworte": ", ".join(seite.schlagworte),
                "basis_stand_id": seite.aktueller_stand_id,
            },
            vorhanden=steckbrief,
        )
    return render(
        request,
        "arbeitsplan/vorhaben_formular.html",
        _formular_kontext(
            plan, formular,
            seite=seite,
            zurueck=ziel,
            hand_verwandte=list(
                sichtbare_seiten(request.user)
                .filter(verweise_eingehend__von=seite, verweise_eingehend__von_hand=True)
                .order_by("titel")
            ),
            darf_bearbeiten=True,
        ),
    )  # fmt: skip


def _vorhaben_konflikt(request, plan, seite, formular, aktuell):
    """Beide Stände nebeneinander; „trotzdem speichern“ schickt alle Felder noch einmal."""
    daten = request.POST.copy()
    daten["basis_stand_id"] = str(aktuell.pk) if aktuell else ""
    daten["trotzdem"] = "1"
    andere = Steckbrief(seite=seite)
    andere.aus_dict((aktuell.zusatzdaten or {}).get("arbeitsplan", {}) if aktuell else {})
    meins = Steckbrief(seite=seite)
    steckbrief_setzen(meins, formular.cleaned_data)
    d = formular.cleaned_data
    return render(
        request,
        "arbeitsplan/vorhaben_konflikt.html",
        {
            "seite": seite,
            "aktuell": aktuell,
            "andere": _steckbrief_kontext(andere, plan, aktuell.titel if aktuell else seite.titel),
            "meins": _steckbrief_kontext(meins, plan, d["titel"]),
            "anderer_inhalt": aktuell.inhalt if aktuell else "",
            "mein_inhalt": html_bereinigen(d["inhalt"]),
            "formular": SteckbriefFormular(plan, daten, vorhanden=formular.vorhanden),
            "kompetenzen": [(k, v) for k, v in daten.items() if k.startswith("k_")],
            "aktion": reverse("arbeitsplan:vorhaben_bearbeiten", args=[seite.pk]),
        },
        status=409,
    )
