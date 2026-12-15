"""Oberste URL-Zuordnung."""

from django.contrib import admin
from django.urls import include, path

from kern import health

urlpatterns = [
    path("health/live", health.live),
    path("health/ready", health.ready),
    path("notfall-admin/", admin.site.urls),
    path("", include("kern.urls")),
    path("", include("seiten.urls")),
    path("", include("nextcloud.urls")),
    path("", include("suche.urls")),
    path("verwaltung/", include("verwaltung.urls")),
    path("", include("arbeitsplan.urls")),
]
