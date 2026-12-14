from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from . import dienste


@login_required
def ergebnisse(request):
    begriff = " ".join((request.GET.get("q") or "").split())[: dienste.MAX_ZEICHEN]
    nur = "dateien" if request.GET.get("nur") == "dateien" else None
    kontext = {"begriff": begriff, "treffer": [], "beispiele": [], "nur": nur}
    if begriff:
        kontext["treffer"] = dienste.suchen(request.user, begriff, nur=nur)
    else:
        kontext["beispiele"] = dienste.beispielbegriffe(request.user)
    return render(request, "suche/ergebnisse.html", kontext)


@login_required
def vorschlaege(request):
    anfang = request.GET.get("q") or ""
    return render(
        request,
        "suche/_vorschlaege.html",
        {"anfang": anfang.strip(), "treffer": dienste.vorschlaege(request.user, anfang)},
    )
