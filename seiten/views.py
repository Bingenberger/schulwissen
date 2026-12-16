"""Seiten ansehen, anlegen, bearbeiten; Verlauf, Papierkorb und Bereiche."""

from __future__ import annotations

import logging
from collections import Counter

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import F
from django.http import FileResponse, Http404, HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import add_never_cache_headers
from django.utils.safestring import mark_safe
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_GET, require_POST

from kern.rechte import ist_betreuung
from nextcloud.models import NextcloudDatei, Suchordner

from . import anhaenge as anhang_dienst
from . import beschluesse as beschluss_dienst
from . import dienste, erweiterung, kapitel, vorschau
from .bereichsliste import bereiche_mit_anzahl
from .bereinigen import html_bereinigen
from .formulare import BeschlussFormular, KapitelFormular, SeitenFormular, waehlbare_bereiche
from .models import Anhang, Bereich, Gremium, Seite, Stand, Vorlage
from .rechte import darf_bearbeiten, ist_ausgeblendet, sichtbare_seiten

logger = logging.getLogger(__name__)


def _seite(request, pk) -> Seite:
    """Seite holen; „Nur Betreuung“ ist für das Kollegium nicht vorhanden (404)."""
    seite = get_object_or_404(
        Seite.objects.select_related("bereich__eltern", "aktueller_stand__autor", "geloescht_von"),
        pk=pk,
    )
    if seite.nur_betreuung and not ist_betreuung(request.user):
        raise Http404
    if ist_ausgeblendet(seite):  # Seite einer ausgeschalteten Erweiterung
        raise Http404
    return seite


def _umleitung(seite, aktion: str) -> str | None:
    """Eine Erweiterung, die diese Seite selbst zeigt oder bearbeitet."""
    for e in erweiterung.alle():
        if ziel := e.umleitung(seite, aktion):
            return ziel
    return None


def _papierkorb_hinweis(request, seite):
    antwort = render(request, "seiten/papierkorb_hinweis.html", {"seite": seite}, status=410)
    # 410 dürfen Browser von sich aus zwischenspeichern – nach dem Wiederherstellen
    # stünde dann weiter der Hinweis da.
    add_never_cache_headers(antwort)
    return antwort


def _brotkrumen(bereich) -> list[Bereich]:
    if bereich is None:
        return []
    return [bereich.eltern, bereich] if bereich.eltern_id else [bereich]


def _formular(request, daten=None, seite=None, **kw) -> SeitenFormular:
    ist_kapitel = seite is not None and seite.oberseite_id is not None
    # Hauptseiten mit Kapiteln bekommen kein Datum (wie ``kann_kapitel_bekommen`` verlangt).
    mit_kapiteln = (
        seite is not None
        and not ist_kapitel
        and Seite.objects.filter(oberseite=seite, geloescht_am__isnull=True).exists()
    )
    return SeitenFormular(
        daten,
        betreuung=ist_betreuung(request.user),
        kapitel=ist_kapitel,
        ohne_datum=mit_kapiteln,
        **kw,
    )


def _oberseiten(seite) -> list[Seite]:
    """Hauptseite und Oberkapitel eines Kapitels, von oben nach unten."""
    kette = []
    while seite.oberseite_id is not None:
        seite = seite.oberseite
        kette.insert(0, seite)
    return kette


def _konzept(request, seite, darf: bool) -> dict:
    """Navigation „Inhalt“, Blättern und „Kapitel hinzufügen“ für ``ansehen``."""
    haupt = kapitel.hauptseite(seite)
    gliederung = kapitel.gliederung(haupt)
    vorher = nachher = None
    if gliederung:
        folge = [haupt, *(e.seite for e in gliederung)]
        i = next((n for n, s in enumerate(folge) if s.pk == seite.pk), None)
        if i is not None:
            vorher = folge[i - 1] if i > 0 else None
            nachher = folge[i + 1] if i + 1 < len(folge) else None
    # Für die ↑/↓-Knöpfe: Kapitel mit ihren Unterkapiteln, erstes und letztes je Ebene.
    inhalt = []
    for e in gliederung:
        if e.ebene == 1:
            inhalt.append({"eintrag": e, "unter": []})
        else:
            inhalt[-1]["unter"].append({"eintrag": e})
    for gruppe in [inhalt, *(k["unter"] for k in inhalt)]:
        for i, punkt in enumerate(gruppe):
            punkt["erste"], punkt["letzte"] = i == 0, i == len(gruppe) - 1
    return {
        "hauptseite": haupt,
        "gliederung": gliederung,
        "inhalt": inhalt,
        "vorher": vorher,
        "nachher": nachher,
        "kann_kapitel": darf and kapitel.kann_kapitel_bekommen(seite),
        "ist_hauptseite": seite.pk == haupt.pk,
    }


def _nur_betreuung(formular, vorher=False) -> bool:
    if "nur_betreuung" in formular.cleaned_data:
        return formular.cleaned_data["nur_betreuung"]
    return vorher


@login_required
def ansehen(request, pk):
    seite = _seite(request, pk)
    if seite.geloescht_am:
        return _papierkorb_hinweis(request, seite)
    if ziel := _umleitung(seite, "ansehen"):
        return redirect(ziel)
    darf = darf_bearbeiten(request.user, seite)
    return render(
        request,
        "seiten/ansehen.html",
        {
            "seite": seite,
            "brotkrumen": _brotkrumen(seite.bereich),
            "brotkrumen_seiten": _oberseiten(seite),
            "verwandte": dienste.verwandte(seite, request.user),
            "darf_bearbeiten": darf,
            "beschluss": (
                beschluss_dienst.kapitel_stand(seite)
                if seite.oberseite_id
                else beschluss_dienst.stand_fuer(seite)
            ),
            **_konzept(request, seite, darf),
        },
    )


@login_required
def neu(request):
    if request.method == "POST":
        formular = _formular(request, request.POST)
        if formular.is_valid():
            d = formular.cleaned_data
            seite = dienste.anlegen(
                request.user,
                d["titel"],
                d["inhalt"],
                bereich=d["bereich"],
                schlagworte=d["schlagworte"],
                nur_betreuung=_nur_betreuung(formular),
                datum=d["datum"],
            )
            for datei in request.FILES.getlist("dateien"):
                try:
                    anhang_dienst.hochladen(seite, request.user, datei)
                except ValidationError as fehler:
                    messages.error(request, f"„{datei.name}“: {fehler.messages[0]}")
                except Exception:  # noqa: BLE001 – die angelegte Seite darf nicht verloren gehen
                    logger.exception("Anhang %s konnte nicht gespeichert werden", datei.name)
                    messages.error(
                        request,
                        f"„{datei.name}“ konnte nicht gespeichert werden. "
                        "Versuch es bitte auf der Seite noch einmal.",
                    )
            for wahl in _nc_auswahl(request):
                try:
                    ordner = Suchordner.objects.get(pk=wahl["ordner_id"])
                    anhang_dienst.verknuepfen(seite, request.user, ordner, wahl["pfad"])
                except (Suchordner.DoesNotExist, PermissionDenied):
                    messages.error(
                        request, f"„{wahl['name']}“ konnte nicht verknüpft werden."
                    )
                except Exception:  # noqa: BLE001 – die angelegte Seite darf nicht verloren gehen
                    logger.exception("Nextcloud-Datei %s nicht verknüpft", wahl["pfad"][:200])
                    messages.error(
                        request, f"„{wahl['name']}“ konnte nicht verknüpft werden."
                    )
            messages.success(request, "Die Seite ist angelegt.")
            return redirect("seiten:ansehen", pk=seite.pk)
        return render(
            request,
            "seiten/neu.html",
            {"formular": formular, "nc_gewaehlt": _nc_auswahl(request)},
        )

    bereich = Bereich.objects.filter(pk=_zahl(request.GET.get("bereich"))).first()
    vorlagen = list(Vorlage.objects.all())
    if "vorlage" not in request.GET and vorlagen:
        return render(request, "seiten/neu.html", {"vorlagen": vorlagen, "bereich": bereich})
    vorlage = Vorlage.objects.filter(pk=_zahl(request.GET.get("vorlage"))).first()
    formular = _formular(
        request,
        initial={
            "inhalt": vorlage.inhalt if vorlage else "",
            "bereich": bereich,
            "datum": timezone.localdate() if vorlage and vorlage.mit_datum else None,
        },
    )
    return render(request, "seiten/neu.html", {"formular": formular, "vorlage": vorlage})


NC_HOECHSTENS = 50  # Nextcloud-Dateien je neuer Seite


def _nc_auswahl(request) -> list[dict]:
    """Im Formular „Neue Seite“ gewählte Nextcloud-Dateien (``ordner_id|pfad``).

    Geprüft wird erst beim Verknüpfen; ``ordner_id`` ist ``None``, wenn der Wert
    kaputt ist, und führt dann zu „nicht verknüpft“.
    """
    auswahl, gesehen = [], set()
    for wert in request.POST.getlist("nextcloud")[:NC_HOECHSTENS]:
        if wert in gesehen:
            continue
        gesehen.add(wert)
        ordner_id, _, pfad = wert.partition("|")
        auswahl.append(
            {
                "wert": wert,
                "ordner_id": _zahl(ordner_id),
                "pfad": pfad,
                "name": pfad.rsplit("/", 1)[-1] or wert,
            }
        )
    return auswahl


def _zahl(wert) -> int | None:
    try:
        return int(wert)
    except (TypeError, ValueError):
        return None


@login_required
def bearbeiten(request, pk):
    seite = _seite(request, pk)
    if seite.geloescht_am:
        return _papierkorb_hinweis(request, seite)
    if ziel := _umleitung(seite, "bearbeiten"):
        return redirect(ziel)
    if not darf_bearbeiten(request.user, seite):
        raise PermissionDenied

    if request.method == "POST":
        formular = _formular(request, request.POST, seite=seite)
        if formular.is_valid():
            d = formular.cleaned_data
            try:
                dienste.speichern(
                    seite,
                    request.user,
                    titel=d["titel"],
                    inhalt=d["inhalt"],
                    schlagworte=d["schlagworte"],
                    # Kapitel haben diese Felder nicht; ``speichern`` nimmt die Hauptseite.
                    bereich=d.get("bereich", seite.bereich),
                    nur_betreuung=_nur_betreuung(formular, seite.nur_betreuung),
                    basis_stand_id=d["basis_stand_id"],
                    trotzdem=d["trotzdem"],
                    datum=d.get("datum", dienste.UNVERAENDERT),
                )
            except dienste.Konflikt as konflikt:
                return _konflikt(request, seite, formular, konflikt.aktuell)
            messages.success(request, "Gespeichert.")
            return redirect("seiten:ansehen", pk=seite.pk)
    else:
        formular = _formular(
            request,
            seite=seite,
            initial={
                "titel": seite.titel,
                "inhalt": seite.inhalt,
                "schlagworte": ", ".join(seite.schlagworte),
                "bereich": seite.bereich,
                "nur_betreuung": seite.nur_betreuung,
                "datum": seite.datum,
                "basis_stand_id": seite.aktueller_stand_id,
            },
        )
    return render(
        request,
        "seiten/bearbeiten.html",
        {
            "seite": seite,
            "formular": formular,
            "hand_verwandte": _hand_verwandte(request, seite),
            "darf_bearbeiten": True,
        },
    )


def _konflikt(request, seite, formular, aktuell: Stand):
    # Das Formular schickt beim zweiten Versuch alles noch einmal mit – jetzt
    # auf dem neuen Stand und ausdrücklich „trotzdem“.
    daten = request.POST.copy()
    daten["basis_stand_id"] = str(aktuell.pk) if aktuell else ""
    daten["trotzdem"] = "1"
    erneut = _formular(request, daten, seite=seite)
    return render(
        request,
        "seiten/konflikt.html",
        {
            "seite": seite,
            "aktuell": aktuell,
            "meine_titel": formular.cleaned_data["titel"],
            "mein_inhalt": html_bereinigen(formular.cleaned_data["inhalt"]),
            "formular": erneut,
        },
        status=409,
    )


def _hand_verwandte(request, seite) -> list[Seite]:
    return list(
        sichtbare_seiten(request.user)
        .filter(verweise_eingehend__von=seite, verweise_eingehend__von_hand=True)
        .order_by("titel")
    )


def _verwandt_antwort(request, seite, fehler: str = ""):
    if request.headers.get("HX-Request"):
        return render(
            request,
            "seiten/_verwandt_hand.html",
            {"seite": seite, "hand_verwandte": _hand_verwandte(request, seite), "fehler": fehler},
        )
    if fehler:
        messages.error(request, fehler)
    return redirect("seiten:bearbeiten", pk=seite.pk)


def _bearbeitbare_seite(request, pk):
    """(Seite, None) oder (None, Antwort) für gelöschte Seiten."""
    seite = _seite(request, pk)
    if seite.geloescht_am:
        return None, _papierkorb_hinweis(request, seite)
    if not darf_bearbeiten(request.user, seite):
        raise PermissionDenied
    return seite, None


@login_required
@require_POST
def verwandt_hinzufuegen(request, pk):
    seite, antwort = _bearbeitbare_seite(request, pk)
    if antwort:
        return antwort
    kandidaten = sichtbare_seiten(request.user).exclude(pk=seite.pk)
    ziel = None
    if nach := _zahl(request.POST.get("nach")):
        ziel = kandidaten.filter(pk=nach).first()
    elif suche := " ".join((request.POST.get("suche") or "").split()):
        # Ohne JavaScript: genau passender Titel, sonst ein eindeutiger Treffer.
        ziel = kandidaten.filter(titel__iexact=suche).first()
        if ziel is None:
            treffer = list(kandidaten.filter(titel__icontains=suche)[:2])
            ziel = treffer[0] if len(treffer) == 1 else None
    if ziel is None:
        return _verwandt_antwort(
            request, seite, "Diese Seite habe ich nicht gefunden. Wähl sie bitte aus der Liste."
        )
    dienste.verwandt_hinzufuegen(seite, ziel)
    return _verwandt_antwort(request, seite)


@login_required
@require_POST
def verwandt_entfernen(request, pk, nach_id):
    seite, antwort = _bearbeitbare_seite(request, pk)
    if antwort:
        return antwort
    dienste.verwandt_entfernen(seite, nach_id)
    return _verwandt_antwort(request, seite)


@login_required
def seitensuche(request):
    """Seiten zum Verbinden, nach Titel gesucht."""
    suche = " ".join((request.GET.get("q") or "").split())
    seiten = sichtbare_seiten(request.user).order_by("titel")
    if suche:
        seiten = seiten.filter(titel__icontains=suche)
    if ohne := _zahl(request.GET.get("ohne")):
        seiten = seiten.exclude(pk=ohne)
    return JsonResponse({"seiten": [{"id": s.pk, "titel": s.titel} for s in seiten[:10]]})


@login_required
def verlauf(request, pk):
    seite = _seite(request, pk)
    if seite.geloescht_am:
        return _papierkorb_hinweis(request, seite)
    staende = seite.staende.select_related("autor")
    return render(request, "seiten/verlauf.html", {"seite": seite, "staende": staende})


@login_required
def stand(request, pk, stand_id):
    seite = _seite(request, pk)
    if seite.geloescht_am:
        return _papierkorb_hinweis(request, seite)
    stand = get_object_or_404(Stand.objects.select_related("autor"), pk=stand_id, seite=seite)
    # Die Erweiterungen liefern sicheres HTML; sie verantworten das Escaping.
    zusatz_html = mark_safe("".join(e.stand_html(stand) for e in erweiterung.alle()))
    return render(
        request,
        "seiten/stand.html",
        {
            "seite": seite,
            "stand": stand,
            "zusatz_html": zusatz_html,
            "ist_aktuell": stand.pk == seite.aktueller_stand_id,
            "darf_bearbeiten": darf_bearbeiten(request.user, seite),
        },
    )


@login_required
@require_POST
def wiederherstellen(request, pk, stand_id):
    seite = _seite(request, pk)
    if seite.geloescht_am:
        return _papierkorb_hinweis(request, seite)
    if not darf_bearbeiten(request.user, seite):
        raise PermissionDenied
    stand = get_object_or_404(Stand, pk=stand_id, seite=seite)
    dienste.wiederherstellen(seite, stand, request.user)
    messages.success(request, f"Der Stand vom {stand.erstellt:%d.%m.%Y} ist wieder aktuell.")
    return redirect("seiten:ansehen", pk=seite.pk)


@login_required
@require_POST
def loeschen(request, pk):
    seite = _seite(request, pk)
    if seite.geloescht_am:
        return _papierkorb_hinweis(request, seite)
    if not darf_bearbeiten(request.user, seite):
        raise PermissionDenied
    if not all(e.loeschbar(seite) for e in erweiterung.alle()):
        raise PermissionDenied
    dienste.in_papierkorb(seite, request.user)
    messages.success(request, f"„{seite.titel}“ liegt jetzt im Papierkorb.")
    if seite.oberseite_id:
        return redirect("seiten:ansehen", pk=seite.oberseite_id)
    if seite.bereich_id:
        return redirect("seiten:bereich", pk=seite.bereich_id)
    return redirect("seiten:bereiche")


@login_required
@require_POST
def aus_papierkorb(request, pk):
    if not ist_betreuung(request.user):
        raise PermissionDenied
    seite = _seite(request, pk)
    try:
        dienste.aus_papierkorb(seite)
    except kapitel.KapitelGesperrt as gesperrt:
        messages.error(request, str(gesperrt))
    else:
        messages.success(request, "Die Seite ist wieder da.")
    return redirect("seiten:ansehen", pk=seite.pk)


def _kapitelseite(request, pk) -> Seite:
    """Sichtbare Seite, die der Nutzer bearbeiten darf (sonst 404 oder 403)."""
    seite = get_object_or_404(sichtbare_seiten(request.user), pk=pk)
    if not darf_bearbeiten(request.user, seite):
        raise PermissionDenied
    return seite


@login_required
def kapitel_neu(request, pk):
    oberseite = _kapitelseite(request, pk)
    if not kapitel.kann_kapitel_bekommen(oberseite):
        raise Http404
    formular = KapitelFormular(request.POST if request.method == "POST" else None)
    if request.method == "POST" and formular.is_valid():
        neu = kapitel.anlegen(oberseite, request.user, formular.cleaned_data["titel"].strip())
        messages.success(request, f"„{neu.titel}“ ist angelegt. Schreib jetzt den Text.")
        return redirect("seiten:bearbeiten", pk=neu.pk)
    return render(
        request,
        "seiten/kapitel_neu.html",
        {
            "oberseite": oberseite,
            "formular": formular,
            "unterkapitel": kapitel.ebene(oberseite) > 0,
        },
    )


@login_required
@require_POST
def kapitel_verschieben(request, pk):
    seite = _kapitelseite(request, pk)
    richtung = request.POST.get("richtung")
    if richtung not in ("hoch", "runter"):
        return HttpResponseBadRequest("Unbekannte Richtung.")
    kapitel.verschieben(seite, richtung)
    haupt = kapitel.hauptseite(seite)
    # Zurück zur Seite, auf der ↑/↓ gedrückt wurde – nur innerhalb desselben Konzepts.
    ziel = haupt.pk
    zurueck = _zahl(request.POST.get("zurueck"))
    sichtbar = kapitel.nachfahren(haupt).filter(geloescht_am__isnull=True)
    if zurueck is not None and sichtbar.filter(pk=zurueck).exists():
        ziel = zurueck
    return redirect("seiten:ansehen", pk=ziel)


@login_required
def konzept_drucken(request, pk):
    """Hauptseite und alle Kapitel in Lesereihenfolge auf einer Seite, zum Drucken."""
    seite = _seite(request, pk)
    if seite.geloescht_am:
        raise Http404
    haupt = kapitel.hauptseite(seite)
    if haupt.pk != seite.pk:
        return redirect("seiten:konzept_drucken", pk=haupt.pk)
    gliederung = kapitel.gliederung(haupt)
    if not gliederung:
        raise Http404
    return render(
        request,
        "seiten/konzept_drucken.html",
        {
            "seite": haupt,
            "gliederung": gliederung,
            "beschluss": beschluss_dienst.stand_fuer(haupt),
        },
    )


@login_required
def bereiche(request):
    return render(
        request,
        "seiten/bereiche.html",
        {
            "bereiche": bereiche_mit_anzahl(request.user),
            "ohne_bereich": sichtbare_seiten(request.user).filter(
                bereich=None, oberseite__isnull=True
            ),
        },
    )


@login_required
def bereich(request, pk):
    bereich = get_object_or_404(Bereich.objects.select_related("eltern"), pk=pk)
    for e in erweiterung.alle():
        if Bereich.objects.filter(e.bereiche(), pk=bereich.pk).exists():
            ziel = e.bereich_umleitung(bereich) if e.aktiv() else None
            if ziel is None:
                raise Http404
            return redirect(ziel)
    # Datierte Seiten (etwa Protokolle) zuerst, die neueste oben; dann nach Titel.
    seiten = list(
        sichtbare_seiten(request.user)
        .filter(bereich=bereich, oberseite__isnull=True)
        .select_related("aktueller_stand__autor")
        .order_by(F("datum").desc(nulls_last=True), "titel")
    )
    return render(
        request,
        "seiten/bereich.html",
        {
            "bereich": bereich,
            "brotkrumen": _brotkrumen(bereich.eltern),
            "unterbereiche": waehlbare_bereiche().filter(eltern=bereich),
            "seiten": seiten,
            "mit_datum": any(s.datum for s in seiten),
            "bereiche": bereiche_mit_anzahl(request.user),
        },
    )


@login_required
def schlagworte(request):
    """Vorschläge für die Schlagwort-Eingabe, die häufigsten zuerst."""
    suche = (request.GET.get("q") or "").strip().casefold()
    zaehler: Counter[str] = Counter()
    for werte in sichtbare_seiten(request.user).values_list("schlagworte", flat=True):
        zaehler.update(w for w in werte if suche in w.casefold())
    vorschlaege = [w for w, _ in sorted(zaehler.items(), key=lambda p: (-p[1], p[0].casefold()))]
    return JsonResponse({"vorschlaege": vorschlaege[:10]})


@login_required
def beschluss_eintragen(request, pk):
    sichtbar = sichtbare_seiten(request.user)
    seite = get_object_or_404(sichtbar, pk=pk)
    if not darf_bearbeiten(request.user, seite):
        raise PermissionDenied
    if seite.oberseite_id is not None:  # ein Beschluss gilt für das ganze Konzept
        return redirect("seiten:beschluss_eintragen", pk=kapitel.hauptseite(seite).pk)
    if request.method == "POST":
        formular = BeschlussFormular(request.POST, sichtbar=sichtbar)
        if formular.is_valid():
            beschluss_dienst.eintragen(
                seite,
                request.user,
                gremium=formular.cleaned_data["gremium"],
                datum=formular.cleaned_data["datum"],
                protokoll_seite=formular.cleaned_data["protokoll_seite"],
                protokoll_link=formular.cleaned_data["protokoll_link"],
            )
            messages.success(request, "Der Beschluss ist eingetragen.")
            return redirect("seiten:ansehen", pk=seite.pk)
    else:
        formular = BeschlussFormular(initial={"datum": timezone.localdate()}, sichtbar=sichtbar)
    return render(request, "seiten/beschluss_formular.html", {"seite": seite, "formular": formular})


@login_required
def beschluesse(request):
    """Jüngster Beschluss je sichtbarer Seite, optional nach Gremium gefiltert.

    Seitenerweiterungen verdecken eigene Beschlüsse und steuern eigene Zeilen bei.
    """
    gremien = Gremium.objects.all()
    gewaehlt = None
    wert = request.GET.get("gremium", "")
    if wert.isdigit():
        gewaehlt = gremien.filter(pk=int(wert)).first()
    zeilen = beschluss_dienst.zeilen_fuer(request.user, gewaehlt)
    return render(
        request,
        "seiten/beschluesse.html",
        {"zeilen": zeilen, "gremien": gremien, "gewaehlt": gewaehlt},
    )


# Nur diese Arten dürfen im Browser direkt angezeigt werden (Liste in ``vorschau``).
_INLINE = vorschau.INLINE


def _anhaenge_antwort(request, seite, fehler: str = ""):
    if request.headers.get("HX-Request"):
        return render(
            request,
            "seiten/_anhaenge.html",
            {"seite": seite, "darf_bearbeiten": True, "fehler": fehler},
        )
    if fehler:
        messages.error(request, fehler)
    return redirect("seiten:ansehen", pk=seite.pk)


@login_required
@require_POST
def anhang_hochladen(request, pk):
    seite = get_object_or_404(sichtbare_seiten(request.user), pk=pk)
    if not darf_bearbeiten(request.user, seite):
        raise PermissionDenied
    dateien = request.FILES.getlist("dateien")
    fehler = [] if dateien else ["Wähl bitte erst eine Datei aus."]
    for datei in dateien:
        try:
            anhang_dienst.hochladen(seite, request.user, datei)
        except ValidationError as grund:
            fehler.append(f"„{datei.name}“: {grund.messages[0]}")
    return _anhaenge_antwort(request, seite, " ".join(fehler))


@login_required
@require_POST
def anhang_verknuepfen(request, pk):
    seite = get_object_or_404(sichtbare_seiten(request.user), pk=pk)
    if not darf_bearbeiten(request.user, seite):
        raise PermissionDenied
    ordner = get_object_or_404(Suchordner, pk=_zahl(request.POST.get("ordner_id")))
    anhang_dienst.verknuepfen(seite, request.user, ordner, request.POST.get("pfad", ""))
    return _anhaenge_antwort(request, seite)


@login_required
@require_POST
def anhang_entfernen(request, pk):
    anhang = get_object_or_404(Anhang.objects.select_related("seite"), pk=pk)
    seite = get_object_or_404(sichtbare_seiten(request.user), pk=anhang.seite_id)
    if not darf_bearbeiten(request.user, seite):
        raise PermissionDenied
    anhang_dienst.entfernen(anhang, request.user)
    return _anhaenge_antwort(request, seite)


@login_required
@xframe_options_sameorigin  # damit die Vorschau PDF und Bilder im Rahmen zeigen kann
def anhang_laden(request, pk):
    anhang = _sichtbarer_anhang(request, pk)
    if anhang.art != "upload" or not anhang.datei:
        raise Http404
    try:
        datei = anhang.datei.open("rb")
    except FileNotFoundError:
        raise Http404 from None
    typ = vorschau.typ(anhang.name) or "application/octet-stream"
    return vorschau.sicher_ausliefern(FileResponse(datei, content_type=typ), anhang.name)


def _sichtbarer_anhang(request, pk) -> Anhang:
    """Anhang einer Seite, die der Nutzer sehen darf – sonst 404."""
    anhang = get_object_or_404(Anhang.objects.select_related("seite"), pk=pk)
    get_object_or_404(sichtbare_seiten(request.user), pk=anhang.seite_id)
    return anhang


def _nextcloud_pfad(anhang) -> str:
    """Pfad eines Nextcloud-Anhangs, wenn er in einem freigegebenen Suchordner liegt – sonst 404."""
    pfad = anhang.nextcloud_pfad
    return vorschau.nextcloud_pruefen(vorschau.ordner_zum_pfad(pfad), pfad)


@login_required
@require_GET
def anhang_vorschau(request, pk):
    """HTML-Teil für das Vorschaufenster – für hochgeladene und Nextcloud-Anhänge."""
    anhang = _sichtbarer_anhang(request, pk)
    if anhang.art == "nextcloud":
        pfad = _nextcloud_pfad(anhang)
        suchtext = (
            NextcloudDatei.objects.filter(pfad=pfad).values_list("suchtext", flat=True).first()
            or ""
        )
        kontext = vorschau.nextcloud_kontext(
            pfad, anhang.name, reverse("seiten:anhang_inhalt", args=[anhang.pk]), suchtext
        )
    else:
        laden = reverse("seiten:anhang_laden", args=[anhang.pk])
        text, gekuerzt = vorschau.text_kurz(anhang.suchtext)
        kontext = {
            "name": anhang.name,
            "art": vorschau.art(anhang.name),
            "inhalt_url": laden,
            "text": text,
            "gekuerzt": gekuerzt,
            "herunterladen_url": laden,
            "nextcloud_url": "",
            "fehler": "",
        }
    return render(request, "seiten/_vorschau.html", kontext)


@login_required
@require_GET
@xframe_options_sameorigin
def anhang_inhalt(request, pk):
    """Datei eines Nextcloud-Anhangs über WebDAV holen und sicher ausliefern."""
    anhang = _sichtbarer_anhang(request, pk)
    if anhang.art != "nextcloud":
        raise Http404  # hochgeladene Dateien liefert ``anhang_laden``
    return vorschau.nextcloud_ausliefern(_nextcloud_pfad(anhang), anhang.name)
