"""Validación por el párroco: cola de borradores, revisión y check (o rechazo con motivo)."""

import uuid

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.paginator import Paginator
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import registrar
from apps.core.mixins import PermisoAuditadoMixin
from apps.core.respuestas import no_encontrada

from .acceso import partida_visible
from .models import Partida, TipoSacramento
from .validacion import (
    NoValidable,
    conteo_pendientes,
    pendientes,
    rechazar,
    siguiente,
    validar,
    validar_varias,
)
from .views import META, contexto_ficha

POR_PAGINA = 25


class _Revisor(LoginRequiredMixin, PermisoAuditadoMixin, View):
    """Solo quien tiene el permiso de validar (el párroco)."""

    permission_required = "sacramentos.validar_partida"

    @staticmethod
    def _despues_de(request, tipo, anterior):
        """Pasa al siguiente pendiente del mismo sacramento; si no hay, vuelve a la cola."""
        proxima = siguiente(request.user, tipo, excluyendo=anterior)
        if proxima:
            return redirect("revisar", pk=proxima.pk)
        messages.info(request, "No quedan más registros por validar.")
        return redirect("validar")


class ColaView(_Revisor):
    def get(self, request):
        tipo = request.GET.get("tipo")
        tipo = tipo if tipo in TipoSacramento.values else None
        pagina = Paginator(pendientes(request.user, tipo), POR_PAGINA).get_page(
            request.GET.get("page")
        )
        conteos = conteo_pendientes(request.user)
        return render(
            request,
            "sacramentos/validar_cola.html",
            {
                "pagina": pagina,
                "tipo": tipo,
                "conteos": [
                    (valor, META[valor]["titulo"], conteos.get(valor, 0))
                    for valor in TipoSacramento.values
                ],
                "total": sum(conteos.values()),
                "nav_activo": "validar",
            },
        )


class RevisarView(_Revisor):
    def get(self, request, pk):
        partida = partida_visible(request, pk)
        if partida is None:
            return no_encontrada(request)
        if partida.estado != Partida.Estado.BORRADOR:
            messages.info(request, "Este registro ya está validado.")
            return redirect("ficha", pk=partida.pk)
        registrar(
            EventoAuditoria.Tipo.VER_FICHA,
            request,
            objeto_tipo="Partida",
            objeto_id=partida.pk,
            detalle={"sacramento": partida.tipo_sacramento, "revision": True},
        )
        contexto = contexto_ficha(request, partida)
        contexto.update(
            nav_activo="validar",
            origen_planilla=bool(partida.texto_transcrito),
            pendientes_mismo_tipo=pendientes(request.user, partida.tipo_sacramento).count(),
            siguiente_pendiente=siguiente(request.user, partida.tipo_sacramento, partida.pk),
        )
        return render(request, "sacramentos/validar_revisar.html", contexto)


class ConfirmarView(_Revisor):
    http_method_names = ["post"]

    def post(self, request, pk):
        partida = partida_visible(request, pk)
        if partida is None:
            return no_encontrada(request)
        try:
            validar(pk, request.user, request)
        except NoValidable:
            messages.warning(request, "Ese registro ya no estaba pendiente.")
            return redirect("validar")
        messages.success(request, "Registro validado.")
        return self._despues_de(request, partida.tipo_sacramento, partida.pk)


class RechazarView(_Revisor):
    http_method_names = ["post"]

    def post(self, request, pk):
        partida = partida_visible(request, pk)
        if partida is None:
            return no_encontrada(request)
        try:
            rechazar(pk, request.user, request.POST.get("motivo", ""), request)
        except ValueError as error:
            messages.error(request, str(error))
            return redirect("revisar", pk=pk)
        except NoValidable:
            messages.warning(request, "Ese registro ya no estaba pendiente.")
            return redirect("validar")
        messages.success(request, "Registro rechazado y anulado; quedó el motivo en el historial.")
        return self._despues_de(request, partida.tipo_sacramento, partida.pk)


class ValidarVariosView(_Revisor):
    http_method_names = ["post"]

    def post(self, request):
        destino = reverse("validar")
        if request.POST.get("tipo") in TipoSacramento.values:
            destino += f"?tipo={request.POST['tipo']}"
        if not request.POST.get("confirmo"):
            messages.error(request, "Marque la casilla para confirmar que revisó los registros.")
            return redirect(destino)
        ids = []
        for valor in request.POST.getlist("ids"):
            try:
                ids.append(uuid.UUID(valor))
            except ValueError:
                continue
        if not ids:
            messages.error(request, "Seleccione al menos un registro.")
            return redirect(destino)
        validadas, omitidas = validar_varias(ids, request.user, request)
        texto = f"Se validaron {validadas} registros."
        if omitidas:
            texto += f" {omitidas} ya no estaban pendientes."
        messages.success(request, texto)
        return redirect(destino)
