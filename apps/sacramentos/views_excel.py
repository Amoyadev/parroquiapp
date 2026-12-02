"""Carga masiva desde Excel (los tres sacramentos): subir -> revisar -> confirmar."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views import View

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import registrar
from apps.core.mixins import PermisoAuditadoMixin
from apps.core.respuestas import no_encontrada

from .carga import (
    CargaNoAplicable,
    aplicar_carga,
    cancelar_carga,
    existentes,
    filas_de,
    preparar_carga,
)
from .excel import ArchivoInvalido, generar_plantilla
from .forms_anadir import SubirExcelForm
from .models import CargaMasiva, TipoSacramento

FILAS_EN_VISTA_PREVIA = 50
ERRORES_EN_VISTA_PREVIA = 100
TIPO_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

META_EXCEL = {
    TipoSacramento.BAUTISMO: {
        "excel": "anadir_excel",
        "titulo": "Cargar bautizos desde Excel",
        "plural": "bautizos",
        "archivo": "plantilla_bautizos.xlsx",
        "plantilla": "anadir_excel_plantilla",
        "formulario": "anadir_bautizo",
        "buscar": "bautizos",
        "permiso": "partidabautismo",
        "ayuda": (
            "N.º, Fecha de Bautismo y Nombre del Bautizado son obligatorios.",
            "Nombre: los nombres y luego los dos apellidos. Ej.: Juan Carlos Soto Valdés.",
            "Padres y Padrinos: dos nombres separados por «y». Ej.: Manuel Soto y Rosa Valdés.",
            "Folio, RUT, nacimiento y sacerdote son opcionales.",
        ),
    },
    TipoSacramento.CONFIRMACION: {
        "excel": "anadir_excel_confirmacion",
        "titulo": "Cargar confirmaciones desde Excel",
        "plural": "confirmaciones",
        "archivo": "plantilla_confirmaciones.xlsx",
        "plantilla": "anadir_excel_plantilla_confirmacion",
        "formulario": "anadir_confirmacion",
        "buscar": "confirmacion",
        "permiso": "partidaconfirmacion",
        "ayuda": (
            "N.º, Fecha de Confirmación y Nombre del Confirmado son obligatorios.",
            "Nombre: los nombres y luego los dos apellidos. Ej.: Ana María Pérez Soto.",
            "Padrinos: dos nombres separados por «y». Ej.: Luis Soto y Carmen Díaz.",
            "Folio, RUT, obispo, parroquia de bautismo y sacerdote son opcionales.",
        ),
    },
    TipoSacramento.MATRIMONIO: {
        "excel": "anadir_excel_matrimonio",
        "titulo": "Cargar matrimonios desde Excel",
        "plural": "matrimonios",
        "archivo": "plantilla_matrimonios.xlsx",
        "plantilla": "anadir_excel_plantilla_matrimonio",
        "formulario": "anadir_matrimonio",
        "buscar": "matrimonio",
        "permiso": "partidamatrimonio",
        "ayuda": (
            "N.º, Fecha de Matrimonio y los dos contrayentes son obligatorios.",
            "Cada contrayente: los nombres y luego los dos apellidos. Ej.: Pedro Rojas Mena.",
            "Testigos: dos nombres separados por «y». Ej.: José Díaz y Ana Muñoz.",
            "Folio, RUT de cada contrayente y sacerdote son opcionales.",
        ),
    },
}  # fmt: skip


class _ExcelBase(LoginRequiredMixin, PermisoAuditadoMixin, View):
    permission_required = ("sacramentos.add_partida",)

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


class _PorTipo(_ExcelBase):
    """Vistas que dependen del sacramento (se indica con ``as_view(tipo=...)``)."""

    tipo = TipoSacramento.BAUTISMO

    def get_permission_required(self):
        return (*self.permission_required, f"sacramentos.add_{META_EXCEL[self.tipo]['permiso']}")


class SubirExcelView(_PorTipo):
    def _mostrar(self, request, form):
        return render(
            request,
            "sacramentos/anadir_excel.html",
            {"form": form, "m": META_EXCEL[self.tipo], "nav_activo": "anadir"},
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
                self.tipo,
                form.cleaned_data["libro"],
                form.cleaned_data["archivo"].name,
                form.datos_archivo,
            )
        except ArchivoInvalido as error:
            form.add_error("archivo", str(error))
            return self._mostrar(request, form)
        return redirect("anadir_excel_carga", pk=carga.pk)


class PlantillaExcelView(_PorTipo):
    def get(self, request):
        meta = META_EXCEL[self.tipo]
        respuesta = HttpResponse(generar_plantilla(self.tipo), content_type=TIPO_XLSX)
        respuesta["Content-Disposition"] = f'attachment; filename="{meta["archivo"]}"'
        return respuesta


class CargaExcelView(_ExcelBase):
    """Vista previa (pendiente) o resultado (aplicada/cancelada) de una carga."""

    def get(self, request, pk):
        carga = self.carga_propia(request, pk)
        if carga is None:
            return no_encontrada(request)
        pendiente = carga.estado == CargaMasiva.Estado.PREVISUALIZADA
        contexto = {
            "carga": carga,
            "pendiente": pendiente,
            "m": META_EXCEL[carga.tipo_sacramento],
            "tipo": carga.tipo_sacramento,
            "nav_activo": "anadir",
        }
        if pendiente:
            ya_existen, _ = existentes(carga.parroquia, carga.tipo_sacramento, carga.libro_numero)
            filas = filas_de(carga, FILAS_EN_VISTA_PREVIA)
            contexto.update(
                filas=[(f, f.numero in ya_existen) for f in filas],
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
        return redirect(META_EXCEL[carga.tipo_sacramento]["formulario"])
