from django.urls import path

from . import views

app_name = "arbeitsplan"

urlpatterns = [
    path("arbeitsplaene/", views.liste, name="liste"),
    path("arbeitsplaene/einrichten/", views.einrichten, name="einrichten"),
    path("arbeitsplaene/einrichten/<str:fach>/", views.anlegen, name="anlegen"),
    path("arbeitsplaene/vorhaben/<int:pk>/", views.vorhaben, name="vorhaben"),
    path(
        "arbeitsplaene/vorhaben/<int:pk>/bearbeiten/",
        views.vorhaben_bearbeiten,
        name="vorhaben_bearbeiten",
    ),
    path(
        "arbeitsplaene/vorhaben/<int:pk>/verschieben/", views.verschieben, name="verschieben"
    ),
    path("arbeitsplaene/<str:fach>/", views.uebersicht, name="uebersicht"),
    path("arbeitsplaene/<str:fach>/beschliessen/", views.beschliessen, name="beschliessen"),
    path("arbeitsplaene/<str:fach>/drucken/", views.drucken, name="drucken"),
    path("arbeitsplaene/<str:fach>/vorhaben/neu/", views.vorhaben_neu, name="vorhaben_neu"),
    path(
        "arbeitsplaene/<str:fach>/kapitel/<str:schluessel>/", views.kapitel, name="kapitel"
    ),
    path(
        "arbeitsplaene/<str:fach>/kapitel/<str:schluessel>/bearbeiten/",
        views.kapitel_bearbeiten,
        name="kapitel_bearbeiten",
    ),
]
