"""Asigna a los grupos los permisos sobre datos sacramentales (spec §3).

El administrador del sistema NO recibe ninguno (separación de funciones).
"""
from django.db import migrations

MODELOS_PARTIDA = ("partida", "partidabautismo", "partidaconfirmacion", "partidamatrimonio")
MODELOS_VER = (*MODELOS_PARTIDA, "libro", "persona", "participante", "notamarginal")
MODELOS_CREAR = (*MODELOS_PARTIDA, "persona", "participante", "notamarginal")

VER = [f"sacramentos.view_{m}" for m in MODELOS_VER]
CREAR = [f"sacramentos.add_{m}" for m in MODELOS_CREAR]

PERMISOS = {
    "Párroco": [*VER, *CREAR, "sacramentos.validar_partida", "sacramentos.emitir_certificado"],
    "Secretaría": [*VER, *CREAR, "sacramentos.emitir_certificado"],
    "Digitador": [*VER, *CREAR],
}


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
    for nombre, permisos in PERMISOS.items():
        grupo = Group.objects.get(name=nombre)
        for permiso in permisos:
            app, codigo = permiso.split(".")
            grupo.permissions.add(
                Permission.objects.get(content_type__app_label=app, codename=codigo)
            )


class Migration(migrations.Migration):
    dependencies = [
        ("cuentas", "0003_grupos"),
        ("sacramentos", "0001_initial"),
    ]
    operations = [migrations.RunPython(asignar, migrations.RunPython.noop)]
