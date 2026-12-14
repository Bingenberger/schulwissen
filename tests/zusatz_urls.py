"""URL-Zuordnung nur für Tests: die echte plus eine Testseite einer Zusatzfunktion."""

from django.http import HttpResponse
from django.urls import include, path

from kern.zusatz import zusatz_noetig


@zusatz_noetig("testfunktion")
def testseite(request):
    return HttpResponse("Testfunktion")


urlpatterns = [
    path("zusatz-test/", testseite, name="zusatz_test"),
    path("", include("schulwissen.urls")),
]
