from django.urls import path

from . import views

app_name = "nextcloud"

urlpatterns = [
    path("dateien/", views.uebersicht, name="uebersicht"),
    path("dateien/<int:pk>/vorschau/", views.datei_vorschau, name="datei_vorschau"),
    path("dateien/<int:pk>/inhalt/", views.datei_inhalt, name="datei_inhalt"),
    path("nextcloud/dialog/<int:ordner_id>/", views.dateidialog, name="dialog"),
]
