"""Edición en la fila de una tabla (vista "Excel") con HTMX.

Cada respuesta es un fragmento ``<tr>``. HTMX no pinta las respuestas 4xx, así que los avisos
(sin permiso, no encontrada) también se devuelven con código 200.
"""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import render
from django.views import View

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import registrar
from apps.core.mixins import PermisoAuditadoMixin

from .acceso import partida_visible
from .forms_editar import FORMULARIOS_EDICION
from .models import TipoSacramento
from .permisos import puede_editar
from .registro import actualizar_partida

_COMUNES = {"numero_partida", "folio", "fecha_sacramento", "ministro"}
_PERSONA = {"nombres", "apellido_paterno", "apellido_materno"}
# Campos editables directamente en la fila; el resto se corrige en la ficha completa.
CAMPOS_EN_FILA = {
    TipoSacramento.BAUTISMO: _COMUNES | _PERSONA,
    TipoSacramento.CONFIRMACION: _COMUNES | _PERSONA | {"obispo"},
    TipoSacramento.MATRIMONIO: _COMUNES | {f"{p}{c}" for p in ("c1_", "c2_") for c in _PERSONA},
}


def _aviso(request, mensaje):
    return render(request, "sacramentos/_fila_aviso.html", {"mensaje": mensaje})


class _FilaBase(LoginRequiredMixin, PermisoAuditadoMixin, View):
    permission_required = "sacramentos.view_partida"

    def cargar(self, request, pk, editando):
        """(partida, None) o (None, respuesta de aviso)."""
        partida = partida_visible(request, pk)
        if partida is None:
            return None, _aviso(request, "Este registro ya no está disponible.")
        partida.editable = puede_editar(request.user, partida)
        if editando and not partida.editable:
            registrar(
                EventoAuditoria.Tipo.ACCESO_DENEGADO,
                request,
                objeto_tipo="Partida",
                objeto_id=partida.pk,
                detalle={"accion": "editar_fila"},
            )
            return None, _aviso(request, "No tiene permiso para editar este registro.")
        return partida, None

    def leer(self, request, partida, guardada=False):
        return render(
            request,
            "sacramentos/_fila.html",
            {"r": partida, "tipo": partida.tipo_sacramento, "guardada": guardada},
        )

    def editar(self, request, partida, form):
        return render(
            request,
            "sacramentos/_fila_edicion.html",
            {"r": partida, "tipo": partida.tipo_sacramento, "form": form},
        )

    def formulario(self, request, partida, datos=None):
        return FORMULARIOS_EDICION[partida.tipo_sacramento](
            datos,
            instance=partida,
            usuario=request.user,
            solo=CAMPOS_EN_FILA[partida.tipo_sacramento],
            auto_id=f"fila_{partida.pk}_%s",
        )


class FilaView(_FilaBase):
    def get(self, request, pk):
        """Vuelve a mostrar la fila en modo lectura (botón Cancelar)."""
        partida, error = self.cargar(request, pk, editando=False)
        return error or self.leer(request, partida)

    def post(self, request, pk):
        """Guarda los cambios de la fila."""
        partida, error = self.cargar(request, pk, editando=True)
        if error:
            return error
        form = self.formulario(request, partida, request.POST)
        if not form.is_valid():
            return self.editar(request, partida, form)
        cambios = actualizar_partida(partida, form.cleaned_data, request.user, request)
        partida, _ = self.cargar(request, pk, editando=False)
        return self.leer(request, partida, guardada=bool(cambios))


class FilaEditarView(_FilaBase):
    def get(self, request, pk):
        partida, error = self.cargar(request, pk, editando=True)
        return error or self.editar(request, partida, self.formulario(request, partida))
