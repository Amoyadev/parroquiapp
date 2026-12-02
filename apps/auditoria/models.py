"""Bitácora de auditoría append-only (spec §4.4, A08/A09)."""

from django.conf import settings
from django.db import models

from apps.core.models import nuevo_uuid


class OperacionNoPermitida(Exception):
    """La auditoría es solo de inserción."""


class EventoAuditoriaQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise OperacionNoPermitida("La auditoría no admite actualizaciones.")

    def delete(self):
        raise OperacionNoPermitida("La auditoría no admite borrado.")


class EventoAuditoria(models.Model):
    class Tipo(models.TextChoices):
        LOGIN_OK = "LOGIN_OK", "Ingreso correcto"
        LOGIN_FALLIDO = "LOGIN_FALLIDO", "Ingreso fallido"
        LOGOUT = "LOGOUT", "Salida"
        BUSQUEDA = "BUSQUEDA", "Búsqueda"
        VER_FICHA = "VER_FICHA", "Ver ficha"
        IMPRIMIR = "IMPRIMIR", "Imprimir"
        ACCESO_DENEGADO = "ACCESO_DENEGADO", "Acceso denegado"
        CAMBIO_DATOS = "CAMBIO_DATOS", "Cambio de datos"

    id = models.UUIDField(primary_key=True, default=nuevo_uuid, editable=False)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    tipo = models.CharField(max_length=20, choices=Tipo.choices, db_index=True)
    objeto_tipo = models.CharField(max_length=60, blank=True)
    objeto_id = models.CharField(max_length=64, blank=True)
    detalle = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True, db_index=True)

    objects = EventoAuditoriaQuerySet.as_manager()

    class Meta:
        verbose_name = "evento de auditoría"
        verbose_name_plural = "eventos de auditoría"
        ordering = ["-creado_en"]

    def __str__(self):
        return f"{self.tipo} {self.creado_en:%d-%m-%Y %H:%M:%S}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise OperacionNoPermitida("La auditoría no admite actualizaciones.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise OperacionNoPermitida("La auditoría no admite borrado.")
