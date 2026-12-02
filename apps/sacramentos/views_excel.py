"""Carga masiva desde Excel: subir -> revisar -> confirmar (Sprint "Añadir")."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views import View

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import registrar
from apps.core.mixins import PermisoAuditadoMixin
from apps.core.respuestas import no_encontrada

from .carga import CargaNoAplicable, _existentes, aplicar_carga, cancelar_carga, preparar_carga
from .excel import ArchivoInvalido, generar_plantilla
from .forms_anadir import SubirExcelForm
from .importacion import FilaBautismo
from .models import CargaMasiva

FILAS_EN_VISTA_PREVIA = 50
ERRORES_EN_VISTA_PREVIA = 100
TIPO_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class _ExcelBase(LoginRequiredMixin, PermisoAuditadoMixin, View):
    permission_required = ("sacramentos.add_partida", "sacramentos.add_partidabautismo")

    def carga_propia(self, request, pk):
        """La carga solo es de quien la subió y de una parroquia que sigue siendo suya (A01)."""
        carga = CargaMasiva.objects.select_related("parroquia").filter(pk=pk).first()
        if carga is None:
            return None
        if (
            carga.usuario_id != request.user.pk
            or not request.user.parroquias.filter(pk=carga.parroquia_id).exists()
        ):
            registrar(
                EventoAuditoria.Tipo.ACCESO_DENEGADO,
                request,
                objeto_tipo="CargaMasiva",
                objeto_id=carga.pk,
            )
            return None
        return carga


class SubirExcelView(_ExcelBase):
    def _mostrar(self, request, form):
        return render(
            request, "sacramentos/anadir_excel.html", {"form": form, "nav_activo": "anadir"}
        )

    def get(self, request):
        return self._mostrar(request, SubirExcelForm(usuario=request.user))

    def post(self, request):
        form = SubirExcelForm(request.POST, request.FILES, usuario=request.user)
        if form.sin_parroquia or not form.is_valid():
            return self._mostrar(request, form)
        try:
            carga = preparar_carga(
                request.user,
                form.cleaned_data["parroquia"],
                form.cleaned_data["libro"],
                form.cleaned_data["archivo"].name,
                form.datos_archivo,
            )
        except ArchivoInvalido as error:
            form.add_error("archivo", str(error))
            return self._mostrar(request, form)
        return redirect("anadir_excel_carga", pk=carga.pk)


class PlantillaExcelView(_ExcelBase):
    def get(self, request):
        respuesta = HttpResponse(generar_plantilla(), content_type=TIPO_XLSX)
        respuesta["Content-Disposition"] = 'attachment; filename="plantilla_bautizos.xlsx"'
        return respuesta


class CargaExcelView(_ExcelBase):
    """Vista previa (pendiente) o resultado (aplicada/cancelada) de una carga."""

    def get(self, request, pk):
        carga = self.carga_propia(request, pk)
        if carga is None:
            return no_encontrada(request)
        pendiente = carga.estado == CargaMasiva.Estado.PREVISUALIZADA
        contexto = {"carga": carga, "pendiente": pendiente, "nav_activo": "anadir"}
        if pendiente:
            existentes, _ = _existentes(carga.parroquia, carga.libro_numero)
            filas = [FilaBautismo.de_dict(d) for d in carga.filas[:FILAS_EN_VISTA_PREVIA]]
            contexto.update(
                filas=[(f, f.numero in existentes) for f in filas],
                hay_mas_filas=len(carga.filas) > FILAS_EN_VISTA_PREVIA,
                errores=carga.errores[:ERRORES_EN_VISTA_PREVIA],
                hay_mas_errores=len(carga.errores) > ERRORES_EN_VISTA_PREVIA,
                puede_aplicar=not carga.errores and carga.resumen.get("nuevas", 0) > 0,
            )
        return render(request, "sacramentos/anadir_excel_carga.html", contexto)


class ConfirmarExcelView(_ExcelBase):
    http_method_names = ["post"]

    def post(self, request, pk):
        carga = self.carga_propia(request, pk)
        if carga is None:
            return no_encontrada(request)
        try:
            carga = aplicar_carga(carga, request.user, request)
        except CargaNoAplicable:
            messages.error(
                request, "Esta carga ya no se puede aplicar (ya se aplicó o tiene errores)."
            )
            return redirect("anadir_excel_carga", pk=carga.pk)
        messages.success(
            request, f"Listo: se guardaron {carga.resumen['creadas']} registros como borrador."
        )
        return redirect("anadir_excel_carga", pk=carga.pk)


class CancelarExcelView(_ExcelBase):
    http_method_names = ["post"]

    def post(self, request, pk):
        carga = self.carga_propia(request, pk)
        if carga is None:
            return no_encontrada(request)
        cancelar_carga(carga)
        messages.info(request, "Carga cancelada: no se guardó ningún registro.")
        return redirect("anadir_excel")
