from django.db import migrations

BEREICHE = ["Konzepte", "Abläufe", "Beschlüsse & Protokolle", "Organisation", "Unterricht"]


def _h(*titel):
    return "".join(f"<h2>{t}</h2><p></p>" for t in titel)


VORLAGEN = [
    ("Leere Seite", ""),
    ("Konzept", _h("Worum geht es?", "Ziele", "Was wir vereinbart haben", "Zuständig", "Material")),
    (
        "Ablauf",
        _h(
            "Wann?",
            "Wer ist zuständig?",
            "Schritt für Schritt",
            "Was tun, wenn …?",
            "Material &amp; Vorlagen",
        ),
    ),
    (
        "Protokoll",
        _h("Datum &amp; Anwesende", "Tagesordnung", "Beschlüsse", "Aufgaben (Wer? Was? Bis wann?)"),
    ),
    ("Elterninfo", _h("Worum geht es?", "Was Eltern tun sollen", "Ansprechpersonen")),
]


def anlegen(apps, schema_editor):
    Bereich = apps.get_model("seiten", "Bereich")
    Vorlage = apps.get_model("seiten", "Vorlage")
    for i, name in enumerate(BEREICHE):
        Bereich.objects.get_or_create(name=name, eltern=None, defaults={"reihenfolge": i})
    for i, (name, inhalt) in enumerate(VORLAGEN):
        Vorlage.objects.get_or_create(name=name, defaults={"inhalt": inhalt, "reihenfolge": i})


class Migration(migrations.Migration):
    dependencies = [("seiten", "0001_initial")]
    operations = [migrations.RunPython(anlegen, migrations.RunPython.noop)]
