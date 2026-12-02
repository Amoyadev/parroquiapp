"""Emisión e impresión de certificados (Sprint 4)."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.views import View

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import registrar
from apps.core.mixins import PermisoAuditadoMixin
from apps.core.respuestas import no_encontrada
from apps.sacramentos.acceso import partida_visible
from apps.sacramentos.models import Partida

from .forms import EmitirForm
from .models import EmisionCertificado
from .servicios import emitir


class EmitirView(LoginRequiredMixin, PermisoAuditadoMixin, View):
    """POST desde la ficha: crea la emisión (con CSRF) y redirige a la vista de impresión."""

    permission_required = "sacramentos.emitir_certificado"
    http_method_names = ["post"]

    def post(self, request, pk):
        partida = partida_visible(request, pk)
        if partida is None:
            return no_encontrada(request)
        if settings.CERTIFICADOS_EXIGEN_VALIDACION and partida.estado != Partida.Estado.VALIDADA:
            messages.error(
                request, "Solo se pueden emitir certificados de partidas validadas por el párroco."
            )
            return redirect("ficha", pk=partida.pk)
        form = EmitirForm(request.POST)
        if not form.is_valid():
            return render(request, "errores/400.html", status=400)
        emision = emitir(partida, request.user, form.cleaned_data["motivo"])
        registrar(
            EventoAuditoria.Tipo.IMPRIMIR,
            request,
            objeto_tipo="EmisionCertificado",
            objeto_id=emision.pk,
            detalle={
                "folio": emision.folio_emision,
                "partida": str(partida.pk),
                "motivo": emision.motivo,
            },
        )
        return redirect("certificado", pk=emision.pk)


class CertificadoView(LoginRequiredMixin, PermisoAuditadoMixin, View):
    """Hoja imprimible: se arma solo con la copia guardada en la emisión."""

    permission_required = "sacramentos.emitir_certificado"

    def get(self, request, pk):
        emision = (
            EmisionCertificado.objects.select_related("partida", "emitido_por")
            .filter(pk=pk)
            .first()
        )
        if emision is None:
            return no_encontrada(request)
        en_alcance = Partida.objects.visibles_para(request.user).filter(pk=emision.partida_id)
        if not en_alcance.exists():
            registrar(
                EventoAuditoria.Tipo.ACCESO_DENEGADO,
                request,
                objeto_tipo="EmisionCertificado",
                objeto_id=emision.pk,
            )
            return no_encontrada(request)
        return render(
            request,
            "certificados/imprimir.html",
            {
                "emision": emision,
                "c": emision.contenido,
                "integridad_ok": emision.integridad_ok(),
            },
        )
