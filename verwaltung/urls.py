from django.urls import path

from verwaltung import views

app_name = "verwaltung"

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
]
