"""Emisión de certificados (spec §4.4): registro inmutable con copia del contenido emitido."""

import hashlib
import json

from django.conf import settings
from django.db import models

from apps.auditoria.models import OperacionNoPermitida
from apps.core.models import nuevo_uuid

from .constantes import MOTIVOS


class EmisionQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise OperacionNoPermitida("Las emisiones no admiten actualizaciones.")

    def delete(self):
        raise OperacionNoPermitida("Las emisiones no admiten borrado.")


def calcular_hash(contenido, folio):
    """SHA-256 del contenido canónico + folio: prueba de que lo emitido no cambió."""
    canonico = json.dumps(
        {"folio": folio, "contenido": contenido},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonico.encode("utf-8")).hexdigest()


class EmisionCertificado(models.Model):
    id = models.UUIDField(primary_key=True, default=nuevo_uuid, editable=False)
    partida = models.ForeignKey(
        "sacramentos.Partida", on_delete=models.PROTECT, related_name="emisiones"
    )
    parroquia = models.ForeignKey(
        "territorial.Parroquia", on_delete=models.PROTECT, related_name="emisiones"
    )
    anio = models.PositiveSmallIntegerField()
    secuencia = models.PositiveIntegerField()
    folio_emision = models.CharField(max_length=30, unique=True)
    emitido_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+"
    )
    emitido_en = models.DateTimeField(auto_now_add=True)
    motivo = models.CharField(max_length=15, choices=MOTIVOS)
    contenido = models.JSONField()
    hash_contenido = models.CharField(max_length=64)
    es_demo = models.BooleanField(default=True)

    objects = EmisionQuerySet.as_manager()

    class Meta:
        verbose_name = "emisión de certificado"
        verbose_name_plural = "emisiones de certificados"
        ordering = ["-emitido_en"]
        constraints = [
            models.UniqueConstraint(
                fields=["parroquia", "anio", "secuencia"], name="emision_folio_correlativo"
            )
        ]

    def __str__(self):
        return self.folio_emision

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise OperacionNoPermitida("Las emisiones no admiten actualizaciones.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise OperacionNoPermitida("Las emisiones no admiten borrado.")

    def integridad_ok(self):
        return calcular_hash(self.contenido, self.folio_emision) == self.hash_contenido
