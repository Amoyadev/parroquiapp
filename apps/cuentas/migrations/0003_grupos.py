"""Crea los 4 grupos de roles con sus permisos (spec §3). Sprint 2 agrega los de sacramentos."""
from django.db import migrations

ACCIONES = ("add", "change", "view")

GRUPOS = {
    "Administrador del sistema": [
        *[f"cuentas.{a}_usuario" for a in ACCIONES],
        *[f"territorial.{a}_diocesis" for a in ACCIONES],
        *[f"territorial.{a}_parroquia" for a in ACCIONES],
        "auditoria.view_eventoauditoria",
        "auth.view_group",
    ],
    "Párroco": ["auditoria.view_eventoauditoria"],
    "Secretaría": [],
    "Digitador": [],
}


def crear_permisos(apps):
    from django.contrib.auth.management import create_permissions
    from django.contrib.contenttypes.management import create_contenttypes

    for etiqueta in ("auth", "cuentas", "territorial", "auditoria"):
        config = apps.get_app_config(etiqueta)
        config.models_module = True
        create_contenttypes(config, apps=apps, verbosity=0)
        create_permissions(config, apps=apps, verbosity=0)
        config.models_module = None


def crear_grupos(apps, schema_editor):
    crear_permisos(apps)
    Group = apps.get_model("auth", "Group")
    Permission = apps.get_model("auth", "Permission")
    for nombre, permisos in GRUPOS.items():
        grupo, _ = Group.objects.get_or_create(name=nombre)
        for permiso in permisos:
            app, codigo = permiso.split(".")
            grupo.permissions.add(
                Permission.objects.get(content_type__app_label=app, codename=codigo)
            )


class Migration(migrations.Migration):
    dependencies = [
        ("cuentas", "0002_usuario_parroquias"),
        ("territorial", "0001_initial"),
        ("auditoria", "0001_initial"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]
    operations = [migrations.RunPython(crear_grupos, migrations.RunPython.noop)]
