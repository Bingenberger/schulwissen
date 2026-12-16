"""URL-Zuordnung der Seiten."""

from django.urls import path

from . import views

app_name = "seiten"

urlpatterns = [
    path("seiten/neu", views.neu, name="neu"),
    path("seiten/schlagworte", views.schlagworte, name="schlagworte"),
    path("seiten/seitensuche", views.seitensuche, name="seitensuche"),
    path("seiten/<int:pk>/", views.ansehen, name="ansehen"),
    path("seiten/<int:pk>/bearbeiten/", views.bearbeiten, name="bearbeiten"),
    path("seiten/<int:pk>/loeschen/", views.loeschen, name="loeschen"),
    path("seiten/<int:pk>/aus-papierkorb/", views.aus_papierkorb, name="aus_papierkorb"),
    path("seiten/<int:pk>/kapitel/neu/", views.kapitel_neu, name="kapitel_neu"),
    path("seiten/<int:pk>/verschieben/", views.kapitel_verschieben, name="kapitel_verschieben"),
    path("seiten/<int:pk>/drucken/", views.konzept_drucken, name="konzept_drucken"),
    path("seiten/<int:pk>/verwandt/", views.verwandt_hinzufuegen, name="verwandt_hinzufuegen"),
    path(
        "seiten/<int:pk>/verwandt/<int:nach_id>/entfernen/",
        views.verwandt_entfernen,
        name="verwandt_entfernen",
    ),
    path("seiten/<int:pk>/verlauf/", views.verlauf, name="verlauf"),
    path("seiten/<int:pk>/verlauf/<int:stand_id>/", views.stand, name="stand"),
    path(
        "seiten/<int:pk>/verlauf/<int:stand_id>/wiederherstellen/",
        views.wiederherstellen,
        name="wiederherstellen",
    ),
    path("seiten/<int:pk>/beschluss", views.beschluss_eintragen, name="beschluss_eintragen"),
    path("seiten/<int:pk>/anhaenge/", views.anhang_hochladen, name="anhang_hochladen"),
    path("seiten/<int:pk>/nextcloud/", views.anhang_verknuepfen, name="anhang_verknuepfen"),
    path("anhaenge/<int:pk>/", views.anhang_laden, name="anhang_laden"),
    path("anhaenge/<int:pk>/vorschau/", views.anhang_vorschau, name="anhang_vorschau"),
    path("anhaenge/<int:pk>/inhalt/", views.anhang_inhalt, name="anhang_inhalt"),
    path("anhaenge/<int:pk>/entfernen/", views.anhang_entfernen, name="anhang_entfernen"),
    path("beschluesse/", views.beschluesse, name="beschluesse"),
    path("bereiche/", views.bereiche, name="bereiche"),
    path("bereiche/<int:pk>/", views.bereich, name="bereich"),
]
