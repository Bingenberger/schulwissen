from django.apps import AppConfig


class ArbeitsplanConfig(AppConfig):
    name = "arbeitsplan"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self) -> None:
        from kern import zusatz
        from kern.zusatz import Kachel, Zusatzfunktion
        from seiten import erweiterung as seitenerweiterung

        from .erweiterung import ArbeitsplanErweiterung

        if "arbeitsplaene" not in [z.schluessel for z in zusatz.alle()]:
            zusatz.registrieren(
                Zusatzfunktion(
                    "arbeitsplaene",
                    "Arbeitspläne",
                    "Schuleigene Arbeitspläne nach QUA-LiS: Unterrichtsvorhaben, Rituale und "
                    "Kompetenzen je Fach.",
                    kachel=Kachel("Arbeitspläne", "arbeitsplan:liste", "mint", "s-buch"),
                    navigation=[("Arbeitspläne", "arbeitsplan:liste")],
                    einrichten_url="arbeitsplan:einrichten",
                )
            )
        if "arbeitsplan" not in [e.schluessel for e in seitenerweiterung.alle()]:
            seitenerweiterung.registrieren(ArbeitsplanErweiterung())
