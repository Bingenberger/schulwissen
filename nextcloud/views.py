"""Dateidialog: Dateien aus freigegebenen Nextcloud-Ordnern an eine Seite hängen."""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import F
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_GET

from kern import konfig
from seiten import vorschau
from seiten.rechte import darf_bearbeiten, sichtbare_seiten

from . import client
from .models import NextcloudDatei, Suchordner
from .zugriff import pfad_im_ordner

KEINE_ORDNER = "Die Betreuung hat noch keine Nextcloud-Ordner freigegeben."


@login_required
@require_GET
def dateidialog(request, ordner_id: int, pfad: str = ""):
    """``ordner_id`` 0 zeigt die freigegebenen Ordner.

    ``?seite=`` ist die Zielseite: Dateien werden gleich angehängt. ``?neu=1`` gehört
    zum Formular „Neue Seite“: Dateien werden nur ausgewählt und beim Anlegen verknüpft.
    """
    if request.GET.get("neu") == "1" and "seite" not in request.GET:
        seite, ziel = None, "neu=1"
    else:
        try:
            seite_id = int(request.GET.get("seite", ""))
        except ValueError:
            raise Http404 from None
        seite = get_object_or_404(sichtbare_seiten(request.user), pk=seite_id)
        if not darf_bearbeiten(request.user, seite):
            raise PermissionDenied
        ziel = f"seite={seite.pk}"

    kontext = {"seite": seite, "ziel": ziel, "ordner_liste": [], "eintraege": []}
    ordner_liste = list(Suchordner.objects.all())
    if konfig.nextcloud() is None or not ordner_liste:
        kontext["hinweis"] = KEINE_ORDNER
        return render(request, "nextcloud/dateidialog.html", kontext)
    if ordner_id == 0:
        kontext["ordner_liste"] = ordner_liste
        return render(request, "nextcloud/dateidialog.html", kontext)

    ordner = get_object_or_404(Suchordner, pk=ordner_id)
    pfad = pfad or request.GET.get("pfad") or ordner.pfad.strip("/")
    pfad = pfad_im_ordner(ordner, pfad, ist_ordner=True)
    kontext.update(ordner=ordner, pfad=pfad)
    if pfad != ordner.pfad:
        eltern = pfad.rsplit("/", 1)[0]
        kontext["zurueck"] = eltern
    try:
        eintraege = client.auflisten(pfad)
    except client.NextcloudFehler as fehler:
        kontext["fehler"] = client.fehler_in_worten(fehler)
        return render(request, "nextcloud/dateidialog.html", kontext)
    if not ordner.unterordner:
        eintraege = [e for e in eintraege if not e.ist_ordner]
    kontext["eintraege"] = sorted(eintraege, key=lambda e: (not e.ist_ordner, e.name.lower()))
    return render(request, "nextcloud/dateidialog.html", kontext)


PRO_ORDNER = 5


@login_required
@require_GET
def uebersicht(request):
    """Je freigegebenem Ordner die zuletzt geänderten Dateien mit Link in die Nextcloud."""
    ordner_liste = list(Suchordner.objects.all())
    ordner = []
    try:
        basis = client.weblink_basis() if ordner_liste else ""
    except client.NextcloudFehler:
        basis = ""  # ohne Zugang nur die Namen
    for o in ordner_liste:
        dateien = list(
            o.dateien.order_by(F("geaendert").desc(nulls_last=True), "name", "pk")[:PRO_ORDNER]
        )
        eintraege = [
            {"pk": d.pk, "name": d.name, "link": client.weblink(d.pfad, basis) if basis else ""}
            for d in dateien
        ]
        ordner.append({"ordner": o, "dateien": eintraege})
    return render(
        request, "nextcloud/uebersicht.html", {"ordner": ordner, "keine_ordner": not ordner_liste}
    )


def _datei(pk) -> NextcloudDatei:
    """Indexierte Nextcloud-Datei, deren Pfad (noch) im freigegebenen Ordner liegt – sonst 404."""
    datei = get_object_or_404(NextcloudDatei.objects.select_related("ordner"), pk=pk)
    datei.pfad = vorschau.nextcloud_pruefen(datei.ordner, datei.pfad)
    return datei


@login_required
@require_GET
def datei_vorschau(request, pk: int):
    """HTML-Teil für das Vorschaufenster einer Nextcloud-Datei aus der Suche."""
    datei = _datei(pk)
    kontext = vorschau.nextcloud_kontext(
        datei.pfad, datei.name, reverse("nextcloud:datei_inhalt", args=[datei.pk]), datei.suchtext
    )
    return render(request, "seiten/_vorschau.html", kontext)


@login_required
@require_GET
@xframe_options_sameorigin
def datei_inhalt(request, pk: int):
    """Datei über WebDAV holen und sicher ausliefern (inline nur PDF und Bilder)."""
    datei = _datei(pk)
    return vorschau.nextcloud_ausliefern(datei.pfad, datei.name)
