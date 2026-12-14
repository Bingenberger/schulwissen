from django.contrib import admin

from kern.models import Nutzer


@admin.register(Nutzer)
class NutzerAdmin(admin.ModelAdmin):
    list_display = ("email", "anzeigename", "kuerzel", "ist_betreuung", "is_active")
    search_fields = ("email", "anzeigename")
    exclude = ("password", "groups", "user_permissions")
