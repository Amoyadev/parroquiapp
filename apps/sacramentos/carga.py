"""Flujo de la carga masiva: preparar (vista previa) -> aplicar o cancelar."""

import hashlib

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.core.texto import limpiar_texto

from .excel import ArchivoInvalido, analizar_excel
from .importacion import FilaBautismo, importar_filas
from .importacion_otros import (
    FilaConfirmacion,
    FilaMatrimonio,
    importar_confirmaciones,
    importar_matrimonios,
)
from .models import CargaMasiva, Libro, TipoSacramento

FILA_POR_TIPO = {
    TipoSacramento.BAUTISMO: FilaBautismo,
    TipoSacramento.CONFIRMACION: FilaConfirmacion,
    TipoSacramento.MATRIMONIO: FilaMatrimonio,
}
IMPORTAR_POR_TIPO = {
    TipoSacramento.BAUTISMO: importar_filas,
    TipoSacramento.CONFIRMACION: importar_confirmaciones,
    TipoSacramento.MATRIMONIO: importar_matrimonios,
}


class CargaNoAplicable(Exception):
    """La carga ya no está pendiente o tiene errores."""


def existentes(parroquia, tipo, libro_numero):
    """(números de partida que ya existen en ese libro, el libro o None)."""
    libro = Libro.objects.filter(
        parroquia=parroquia, tipo_sacramento=tipo, numero=libro_numero
    ).first()
    return (set(libro.partidas.values_list("numero_partida", flat=True)) if libro else set()), libro


def filas_de(carga, limite=None):
    clase = FILA_POR_TIPO[carga.tipo_sacramento]
    return [clase.de_dict(d) for d in (carga.filas[:limite] if limite else carga.filas)]


def preparar_carga(usuario, parroquia, tipo, libro_numero, nombre_archivo, datos):
    """Lee la planilla y deja una CargaMasiva pendiente de confirmar (no escribe partidas)."""
    filas, errores = analizar_excel(datos, tipo)
    if not filas and not errores:
        raise ArchivoInvalido("La planilla no tiene filas con datos.")
    ya_existen, libro = existentes(parroquia, tipo, libro_numero)
    nuevas = [f for f in filas if f.numero not in ya_existen]
    return CargaMasiva.objects.create(
        usuario=usuario,
        parroquia=parroquia,
        tipo_sacramento=tipo,
        libro_numero=libro_numero,
        nombre_archivo=limpiar_texto(nombre_archivo)[:150],
        sha256=hashlib.sha256(datos).hexdigest(),
        filas=[f.a_dict() for f in filas],
        errores=[[n, motivo] for n, motivo in errores],
        resumen={
            "leidas": len(filas) + len(errores),
            "validas": len(filas),
            "nuevas": len(nuevas),
            "omitidas": len(filas) - len(nuevas),
            "con_advertencias": sum(1 for f in nuevas if f.advertencias),
            "errores": len(errores),
            "libro_nuevo": libro is None,
        },
    )


@transaction.atomic
def aplicar_carga(carga, usuario, request=None):
    """Crea las partidas. Todo o nada; solo si está pendiente y sin errores."""
    carga = CargaMasiva.objects.select_for_update().get(pk=carga.pk)
    if carga.estado != CargaMasiva.Estado.PREVISUALIZADA or carga.errores:
        raise CargaNoAplicable
    resultado = IMPORTAR_POR_TIPO[carga.tipo_sacramento](
        filas_de(carga),
        carga.parroquia,
        carga.libro_numero,
        usuario=usuario,
        es_demo=settings.MODO_DEMO,
        origen="excel",
        request=request,
    )
    carga.estado = CargaMasiva.Estado.APLICADA
    carga.aplicada_en = timezone.now()
    carga.filas = []
    carga.resumen = {
        **carga.resumen,
        "creadas": resultado.nuevas,
        "omitidas": resultado.omitidas,
        "participantes": resultado.participantes,
    }
    carga.save()
    return carga


@transaction.atomic
def cancelar_carga(carga):
    carga = CargaMasiva.objects.select_for_update().get(pk=carga.pk)
    if carga.estado == CargaMasiva.Estado.PREVISUALIZADA:
        carga.estado = CargaMasiva.Estado.CANCELADA
        carga.filas = []
        carga.save()
    return carga
