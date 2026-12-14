"""Dateidialog: Dateien aus freigegebenen Nextcloud-Ordnern an eine Seite hängen."""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET

from kern import konfig
from seiten.rechte import darf_bearbeiten, sichtbare_seiten

from . import client
from .models import Suchordner
from .zugriff import pfad_im_ordner

KEINE_ORDNER = "Die Betreuung hat noch keine Nextcloud-Ordner freigegeben."


@login_required
@require_GET
def dateidialog(request, ordner_id: int, pfad: str = ""):
    """``ordner_id`` 0 zeigt die freigegebenen Ordner; ``?seite=`` ist die Zielseite."""
    try:
        seite_id = int(request.GET.get("seite", ""))
    except ValueError:
        raise Http404 from None
    seite = get_object_or_404(sichtbare_seiten(request.user), pk=seite_id)
    if not darf_bearbeiten(request.user, seite):
        raise PermissionDenied

    kontext = {"seite": seite, "ordner_liste": [], "eintraege": []}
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
