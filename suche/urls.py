from django.urls import path

from . import views

app_name = "suche"

urlpatterns = [
    path("suche/", views.ergebnisse, name="ergebnisse"),
    path("suche/vorschlaege", views.vorschlaege, name="vorschlaege"),
]
