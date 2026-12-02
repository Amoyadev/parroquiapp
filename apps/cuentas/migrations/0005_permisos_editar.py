"""Párroco y Secretaría pueden corregir partidas (el Digitador solo sus propios borradores)."""

from django.db import migrations

MODELOS = ("partida", "partidabautismo", "partidaconfirmacion", "partidamatrimonio", "persona", "participante")
GRUPOS = ("Párroco", "Secretaría")


def asignar(apps, schema_editor):
    from django.contrib.auth.management import create_permissions
    from django.contrib.contenttypes.management import create_contenttypes

    config = apps.get_app_config("sacramentos")
    config.models_module = True
    create_contenttypes(config, apps=apps, verbosity=0)
    create_permissions(config, apps=apps, verbosity=0)
    config.models_module = None

    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    for nombre in GRUPOS:
        grupo = Group.objects.get(name=nombre)
        for modelo in MODELOS:
            grupo.permissions.add(
                Permission.objects.get(
                    content_type__app_label="sacramentos", codename=f"change_{modelo}"
                )
            )


def quitar(apps, schema_editor):
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    for nombre in GRUPOS:
        grupo = Group.objects.get(name=nombre)
        for modelo in MODELOS:
            grupo.permissions.remove(
                Permission.objects.get(
                    content_type__app_label="sacramentos", codename=f"change_{modelo}"
                )
            )


class Migration(migrations.Migration):
    dependencies = [
        ("cuentas", "0004_permisos_sacramentos"),
        ("sacramentos", "0002_cargamasiva"),
    ]
    operations = [migrations.RunPython(asignar, quitar)]
