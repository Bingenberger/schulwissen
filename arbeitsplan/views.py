from django.contrib.auth.decorators import login_required
from django.http import Http404

from kern.zusatz import zusatz_noetig


@login_required
@zusatz_noetig("arbeitsplaene")
def liste(request):
    raise Http404


@login_required
@zusatz_noetig("arbeitsplaene")
def einrichten(request):
    raise Http404
