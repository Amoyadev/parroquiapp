"""Datos iniciales (no demo): la parroquia San Alberto de Sicilia (código SAS)."""
from django.db import migrations


def crear_sas(apps, schema_editor):
    Diocesis = apps.get_model("territorial", "Diocesis")
    Parroquia = apps.get_model("territorial", "Parroquia")
    diocesis, _ = Diocesis.objects.get_or_create(
        codigo="DIO-01", defaults={"nombre": "Diócesis de demostración"}
    )
    Parroquia.objects.get_or_create(
        codigo="SAS",
        defaults={
            "diocesis": diocesis,
            "nombre": "Parroquia San Alberto de Sicilia",
            "es_demo": False,
        },
    )


class Migration(migrations.Migration):
    dependencies = [("territorial", "0001_initial")]
    operations = [migrations.RunPython(crear_sas, migrations.RunPython.noop)]
