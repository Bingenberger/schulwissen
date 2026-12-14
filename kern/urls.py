"""URL-Zuordnung des Kerns."""

from django.urls import path

from kern import anmeldung, views

app_name = "kern"

urlpatterns = [
    path("", views.startseite, name="startseite"),
    path("anmelden", anmeldung.Anmelden.as_view(), name="anmelden"),
    path("abmelden", anmeldung.Abmelden.as_view(), name="abmelden"),
    path("konto", anmeldung.konto, name="konto"),
    path("passwort-vergessen", anmeldung.PasswortVergessen.as_view(), name="passwort_vergessen"),
    path(
        "passwort-vergessen/gesendet",
        anmeldung.PasswortGesendet.as_view(),
        name="passwort_gesendet",
    ),
    path("passwort-neu/<uidb64>/<token>", anmeldung.PasswortNeu.as_view(), name="passwort_neu"),
    path("passwort-neu/fertig", anmeldung.PasswortFertig.as_view(), name="passwort_fertig"),
    path("passwort-aendern", anmeldung.PasswortAendern.as_view(), name="passwort_aendern"),
]
