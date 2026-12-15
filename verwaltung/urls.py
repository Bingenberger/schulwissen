from django.urls import path

from verwaltung import views

app_name = "verwaltung"

B, G, V = {"art": "bereiche"}, {"art": "gremien"}, {"art": "vorlagen"}

urlpatterns = [
    path("", views.start, name="start"),
    path("ueberspringen/<str:schluessel>", views.ueberspringen, name="ueberspringen"),
    path("schule", views.schule, name="schule"),
    path("nextcloud", views.nextcloud, name="nextcloud"),
    path("nextcloud/testen", views.nextcloud_testen, name="nextcloud_testen"),
    path("anmeldung", views.anmeldung, name="anmeldung"),
    path("ordner", views.ordner, name="ordner"),
    path("ordner/baum", views.ordner_baum, name="ordner_baum"),
    path("ordner/<int:pk>/aktualisieren", views.ordner_aktualisieren, name="ordner_aktualisieren"),
    path("ordner/<int:pk>/entfernen", views.ordner_entfernen, name="ordner_entfernen"),
    path("personen", views.personen, name="personen"),
    path("personen/neu", views.person_neu, name="person_neu"),
    path("personen/<int:pk>/rolle", views.person_rolle, name="person_rolle"),
    path("personen/<int:pk>/aktiv", views.person_aktiv, name="person_aktiv"),
    path("personen/<int:pk>/name", views.person_name, name="person_name"),
    path("personen/<int:pk>/passwort", views.person_passwort, name="person_passwort"),
    path("bereiche", views.liste, B, name="bereiche"),
    path("gremien", views.liste, G, name="gremien"),
    path("vorlagen", views.liste, V, name="vorlagen"),
    path("vorlagen/<int:pk>", views.vorlage, name="vorlage"),
    # Umbenennen, Sortieren und Löschen funktionieren für alle Listen gleich.
    path("bereiche/<int:pk>/umbenennen", views.umbenennen, B, name="bereich_umbenennen"),
    path("bereiche/<int:pk>/verschieben", views.verschieben, B, name="bereich_verschieben"),
    path("bereiche/<int:pk>/loeschen", views.loeschen, B, name="bereich_loeschen"),
    path("gremien/<int:pk>/umbenennen", views.umbenennen, G, name="gremium_umbenennen"),
    path("gremien/<int:pk>/verschieben", views.verschieben, G, name="gremium_verschieben"),
    path("gremien/<int:pk>/loeschen", views.loeschen, G, name="gremium_loeschen"),
    path("vorlagen/<int:pk>/verschieben", views.verschieben, V, name="vorlage_verschieben"),
    path("vorlagen/<int:pk>/loeschen", views.loeschen, V, name="vorlage_loeschen"),
    path("zusatz", views.zusatzfunktionen, name="zusatz"),
    path("zusatz/<str:schluessel>", views.zusatz_schalten, name="zusatz_schalten"),
    path("papierkorb", views.papierkorb, name="papierkorb"),
    path("papierkorb/<int:pk>/zurueck", views.papierkorb_zurueck, name="papierkorb_zurueck"),
    path("papierkorb/<int:pk>/loeschen", views.papierkorb_loeschen, name="papierkorb_loeschen"),
]

