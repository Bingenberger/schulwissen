"""Verwaltung für die Betreuung: Einrichtung mit Checkliste, Nextcloud und Suchordner."""

from __future__ import annotations

from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode
from django.views.decorators.http import require_GET, require_POST

from kern import konfig, oidc, rechte
from kern.models import Einstellungen
from nextcloud import client
from nextcloud.models import Suchordner
from verwaltung import checkliste
from verwaltung.formulare import (
    AnmeldungFormular,
    NextcloudFormular,
    OrdnerFormular,
    SchuleFormular,
    oidc_discovery,
)

T_GESPEICHERT = "Gespeichert."
T_SOFORT = "Wird beim nächsten Durchlauf aktualisiert – meist innerhalb von 15 Minuten."


def nur_betreuung(view):
    """Angemeldet und Betreuung – sonst eine freundliche Seite mit Status 403."""

    @login_required
    @wraps(view)
    def huelle(request, *args, **kwargs):
        if not rechte.ist_betreuung(request.user):
            return render(request, "verwaltung/kein_zugang.html", status=403)
        return view(request, *args, **kwargs)

    return huelle


@nur_betreuung
@require_GET
def start(request):
    schritte = checkliste.schritte(request.user)
    offen = [s for s in schritte if s.offen]
    return render(request, "verwaltung/start.html", {"schritte": schritte, "offen": offen})


@nur_betreuung
@require_POST
def ueberspringen(request, schluessel):
    try:
        checkliste.ueberspringen(schluessel)
    except ValueError as fehler:
        raise Http404 from fehler
    return redirect("verwaltung:start")


@nur_betreuung
def schule(request):
    e = Einstellungen.laden()
    if request.method == "POST":
        formular = SchuleFormular(request.POST, request.FILES)
        if formular.is_valid():
            formular.speichern(e)
            messages.success(request, T_GESPEICHERT)
            return redirect("verwaltung:start")
    else:
        formular = SchuleFormular(initial={"schulname": e.schulname})
    return render(request, "verwaltung/schule.html", {"formular": formular})


@nur_betreuung
def nextcloud(request):
    e = Einstellungen.laden()
    if request.method == "POST":
        formular = NextcloudFormular(request.POST, einstellungen=e)
        if formular.is_valid():
            formular.speichern()
            messages.success(request, "Gespeichert. Teste jetzt die Verbindung.")
            return redirect("verwaltung:nextcloud")
    else:
        formular = NextcloudFormular(einstellungen=e)
    return render(
        request,
        "verwaltung/nextcloud.html",
        {
            "formular": formular,
            "einstellungen": e,
            "eingerichtet": konfig.nextcloud() is not None,
            "passwort_fehlt": "nextcloud_passwort_geheim" in konfig.geheimnis_fehlt(),
        },
    )


@nur_betreuung
@require_POST
def nextcloud_testen(request):
    if konfig.nextcloud() is None:
        messages.error(request, "Bitte zuerst Adresse, Benutzername und App-Passwort eintragen.")
        return redirect("verwaltung:nextcloud")
    fehler = client.verbindung_pruefen()
    if fehler:
        messages.error(request, fehler)
    else:
        e = Einstellungen.laden()
        e.nextcloud_geprueft_am = timezone.now()
        e.save(update_fields=["nextcloud_geprueft_am"])
        messages.success(
            request, "Die Verbindung klappt. Schulwissen kann jetzt eure Ordner lesen."
        )
    return redirect("verwaltung:nextcloud")


@nur_betreuung
def anmeldung(request):
    e = Einstellungen.laden()
    if request.method == "POST":
        formular = AnmeldungFormular(request.POST, einstellungen=e)
        if formular.is_valid():
            formular.speichern()
            messages.success(request, T_GESPEICHERT)
            return redirect("verwaltung:anmeldung")
    else:
        formular = AnmeldungFormular(einstellungen=e)
    zugang = konfig.oidc()
    return render(
        request,
        "verwaltung/anmeldung.html",
        {
            "formular": formular,
            "einstellungen": e,
            "redirect_uri": oidc.redirect_uri(),
            "eingerichtet": zugang is not None,
            "verbunden": bool(
                zugang and request.user.oidc_identitaeten.filter(issuer=zugang.issuer).exists()
            ),
            "geheimnis_fehlt": "oidc_client_secret_geheim" in konfig.geheimnis_fehlt(),
            "discovery_beispiel": oidc_discovery("https://cloud.eure-schule.de"),
        },
    )


def _ordner_gibt_es(pfad: str) -> bool:
    """Gibt es diesen Ordner wirklich (als Ordner, nicht als Datei)?"""
    eltern = pfad.rsplit("/", 1)[0] if "/" in pfad else ""
    return any(e.ist_ordner and e.pfad == pfad for e in client.auflisten(eltern))


@nur_betreuung
def ordner(request):
    if request.method == "POST":
        formular = OrdnerFormular(request.POST)
        if formular.is_valid():
            neu = formular.instance
            try:
                vorhanden = _ordner_gibt_es(neu.pfad)
            except client.NextcloudFehler as f:
                formular.add_error("pfad", client.fehler_in_worten(f))
            else:
                if not vorhanden:
                    formular.add_error("pfad", client.ORDNER_FEHLT)
                else:
                    neu.sofort = True
                    neu.save()
                    messages.success(
                        request, f"„{neu.name}“ ist jetzt durchsuchbar. {T_SOFORT}"
                    )
                    return redirect("verwaltung:ordner")
    else:
        wahl = client.pfad_saeubern(request.GET.get("wahl", ""))
        formular = OrdnerFormular(
            initial={"pfad": wahl, "name": wahl.rsplit("/", 1)[-1], "unterordner": True}
        )
    kontext = {
        "formular": formular,
        "liste": Suchordner.objects.all(),
        "eingerichtet": konfig.nextcloud() is not None,
    }
    # Ohne JavaScript: der Baum einer Ebene direkt in der Seite (?offen=Pfad).
    if "offen" in request.GET:
        kontext["baum"] = _baum(request.GET["offen"])
    return render(request, "verwaltung/ordner.html", kontext)


def _baum(pfad: str) -> dict:
    """Die Unterordner eines Ordners (eine Ebene), für den Baum."""
    pfad = client.pfad_saeubern(pfad)
    baum = {
        "pfad": pfad,
        "oben": pfad.rsplit("/", 1)[0] if "/" in pfad else "",
        "ordner": [],
        "fehler": "",
        "gewaehlt": set(Suchordner.objects.values_list("pfad", flat=True)),
    }
    try:
        baum["ordner"] = [e for e in client.auflisten(pfad) if e.ist_ordner]
    except client.NextcloudFehler as f:
        baum["fehler"] = client.fehler_in_worten(f)
    return baum


@nur_betreuung
@require_GET
def ordner_baum(request):
    """HTMX: eine Ebene des Baums nachladen."""
    pfad = request.GET.get("pfad", "")
    if not request.headers.get("HX-Request"):
        return redirect(f"{reverse('verwaltung:ordner')}?{urlencode({'offen': pfad})}")
    return render(request, "verwaltung/_ordnerbaum.html", {"baum": _baum(pfad)})


@nur_betreuung
@require_POST
def ordner_aktualisieren(request, pk):
    suchordner = get_object_or_404(Suchordner, pk=pk)
    suchordner.sofort = True
    suchordner.save(update_fields=["sofort"])
    messages.success(request, T_SOFORT)
    return redirect("verwaltung:ordner")


@nur_betreuung
@require_POST
def ordner_entfernen(request, pk):
    suchordner = get_object_or_404(Suchordner, pk=pk)
    name = suchordner.name
    suchordner.delete()  # Die gefundenen Dateien verschwinden mit (CASCADE).
    messages.success(request, f"„{name}“ ist nicht mehr durchsuchbar.")
    return redirect("verwaltung:ordner")
