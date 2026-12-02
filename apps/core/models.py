"""Modelos base abstractos compartidos."""

import uuid

from django.conf import settings
from django.db import models


def nuevo_uuid():
    """uuid7 si la versión de Python lo ofrece (3.14+); si no, uuid4."""
    return getattr(uuid, "uuid7", uuid.uuid4)()


class ModeloBase(models.Model):
    """UUID como clave, trazabilidad de creación y actualización (spec §4)."""

    id = models.UUIDField(primary_key=True, default=nuevo_uuid, editable=False)
    creado_en = models.DateTimeField(auto_now_add=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        editable=False,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class MarcaDemo(models.Model):
    """Marca los datos sintéticos / de demostración para poder limpiarlos."""

    es_demo = models.BooleanField(default=False, db_index=True)

    class Meta:
        abstract = True
