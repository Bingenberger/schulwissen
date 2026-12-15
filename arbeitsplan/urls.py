from django.urls import path

from . import views

app_name = "arbeitsplan"

urlpatterns = [
    path("arbeitsplaene/", views.liste, name="liste"),
    path("arbeitsplaene/einrichten/", views.einrichten, name="einrichten"),
]
