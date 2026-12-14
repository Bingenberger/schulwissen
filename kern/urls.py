"""URL-Zuordnung des Kerns."""

from django.contrib.auth import views as auth_views
from django.urls import path

from kern import views

app_name = "kern"

urlpatterns = [
    path("", views.startseite, name="startseite"),
    path(
        "anmelden",
        auth_views.LoginView.as_view(
            template_name="anmeldung/anmelden.html", redirect_authenticated_user=True
        ),
        name="anmelden",
    ),
    path("abmelden", auth_views.LogoutView.as_view(), name="abmelden"),
]
