from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from . import dienste


@login_required
def ergebnisse(request):
    begriff = " ".join((request.GET.get("q") or "").split())[: dienste.MAX_ZEICHEN]
    gruppe = request.GET.get("gruppe") or ""
    if request.GET.get("nur") == "dateien":
        gruppe = "nextcloud"
    kontext = {"begriff": begriff, "gruppen": [], "beispiele": [], "gruppe": None, "anzahl": 0}
    if begriff:
        gruppen = dienste.suchen_gruppiert(request.user, begriff, gruppe=gruppe or None)
        kontext["gruppen"] = gruppen
        kontext["anzahl"] = sum(g.anzahl for g in gruppen)
        if gruppe and len(gruppen) == 1 and gruppen[0].schluessel == gruppe:
            kontext["gruppe"] = gruppen[0]
    else:
        kontext["beispiele"] = dienste.beispielbegriffe(request.user)
    return render(request, "suche/ergebnisse.html", kontext)


@login_required
def vorschlaege(request):
    anfang = request.GET.get("q") or ""
    return render(
        request,
        "suche/_vorschlaege.html",
        {"anfang": anfang.strip(), "gruppen": dienste.vorschlaege_gruppiert(request.user, anfang)},
    )
