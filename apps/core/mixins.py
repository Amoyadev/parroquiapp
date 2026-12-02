"""Mixins de acceso: permiso explícito + auditoría de denegaciones (A01/A09)."""

from django.contrib.auth.mixins import PermissionRequiredMixin

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import registrar

from .respuestas import prohibida


class PermisoAuditadoMixin(PermissionRequiredMixin):
    """Falla cerrado: sin el permiso → 403 propio y evento ACCESO_DENEGADO."""

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            registrar(
                EventoAuditoria.Tipo.ACCESO_DENEGADO,
                self.request,
                objeto_tipo="Vista",
                detalle={"ruta": self.request.path[:200]},
            )
            return prohibida(self.request)
        return super().handle_no_permission()
