from django.urls import path

from . import views

app_name = "arbeitsplan"

urlpatterns = [
    path("arbeitsplaene/", views.liste, name="liste"),
    path("arbeitsplaene/einrichten/", views.einrichten, name="einrichten"),
    path("arbeitsplaene/einrichten/<str:fach>/", views.anlegen, name="anlegen"),
    path("arbeitsplaene/<str:fach>/", views.uebersicht, name="uebersicht"),
    path(
        "arbeitsplaene/<str:fach>/kapitel/<str:schluessel>/", views.kapitel, name="kapitel"
    ),
    path(
        "arbeitsplaene/<str:fach>/kapitel/<str:schluessel>/bearbeiten/",
        views.kapitel_bearbeiten,
        name="kapitel_bearbeiten",
    ),
]
