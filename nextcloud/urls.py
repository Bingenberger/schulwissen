from django.urls import path

from . import views

app_name = "nextcloud"

urlpatterns = [
    path("dateien/", views.uebersicht, name="uebersicht"),
    path("nextcloud/dialog/<int:ordner_id>/", views.dateidialog, name="dialog"),
]
