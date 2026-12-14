from django.urls import path

from . import views

app_name = "nextcloud"

urlpatterns = [
    path("nextcloud/dialog/<int:ordner_id>/", views.dateidialog, name="dialog"),
]
