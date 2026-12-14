from django.db import migrations

GREMIEN = [
    "Lehrerkonferenz",
    "Schulkonferenz",
    "Fachkonferenz Deutsch",
    "Fachkonferenz Mathematik",
    "Fachkonferenz Sachunterricht",
    "Fachkonferenz Englisch",
    "Fachkonferenz Sport",
    "Fachkonferenz Kunst",
    "Fachkonferenz Musik",
    "Fachkonferenz Religion",
]


def anlegen(apps, schema_editor):
    Gremium = apps.get_model("seiten", "Gremium")
    for i, name in enumerate(GREMIEN):
        Gremium.objects.get_or_create(name=name, defaults={"reihenfolge": i})


class Migration(migrations.Migration):
    dependencies = [("seiten", "0003_beschluesse")]
    operations = [migrations.RunPython(anlegen, migrations.RunPython.noop)]
