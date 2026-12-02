"""A08: en producción el rol de BD de la app no puede UPDATE/DELETE sobre la auditoría.

Se aplica solo si AUDITORIA_ROL_BD_APP está definido (rol distinto del dueño de las tablas).
"""
from django.conf import settings
from django.db import migrations


def revocar(apps, schema_editor):
    rol = settings.AUDITORIA_ROL_BD_APP
    if not rol or schema_editor.connection.vendor != "postgresql":
        return
    ops = schema_editor.connection.ops
    schema_editor.execute(
        "REVOKE UPDATE, DELETE, TRUNCATE ON %s FROM %s"
        % (ops.quote_name("auditoria_eventoauditoria"), ops.quote_name(rol))
    )


class Migration(migrations.Migration):
    dependencies = [("auditoria", "0001_initial")]
    operations = [migrations.RunPython(revocar, migrations.RunPython.noop)]
