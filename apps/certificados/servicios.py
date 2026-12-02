"""Construcción del contenido certificable y emisión con folio correlativo."""

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.core.rut import formatear_rut
from apps.sacramentos.models import Participante, TipoSacramento
from apps.territorial.models import Parroquia

from .models import EmisionCertificado, calcular_hash

TITULOS = {
    TipoSacramento.BAUTISMO: ("Certificado de Bautismo", "Bautismos", "el sacramento del Bautismo"),
    TipoSacramento.CONFIRMACION: (
        "Certificado de Confirmación",
        "Confirmaciones",
        "el sacramento de la Confirmación",
    ),
    TipoSacramento.MATRIMONIO: (
        "Certificado de Matrimonio",
        "Matrimonios",
        "el sacramento del Matrimonio",
    ),
}


def _fecha(valor):
    return valor.strftime("%d-%m-%Y") if valor else ""


def _rut(persona):
    return formatear_rut(persona.rut) if persona.rut else ""


def _nombres(participantes, roles):
    return " y ".join(p.nombre_texto for p in participantes if p.rol in roles)


def construir_contenido(partida):
    """Instantánea (solo texto) de lo que el certificado afirma.

    ``partida`` es la clase concreta (con select_related de persona, libro y parroquia).
    Lo emitido queda guardado: si la partida se corrige después, el certificado ya
    emitido no cambia.
    """
    titulo, libro_de, sacramento = TITULOS[partida.tipo_sacramento]
    parroquia = partida.libro.parroquia
    participantes = list(partida.participantes.all())
    fecha = _fecha(partida.fecha_sacramento)
    ubicacion = f"Libro N° {partida.libro.numero}"
    if partida.folio:
        ubicacion += f", folio {partida.folio}"
    ubicacion += f", partida N° {partida.numero_partida}"

    detalles = []
    if partida.tipo_sacramento == TipoSacramento.MATRIMONIO:
        sujetos = [
            {"rol": "Contrayente", "nombre": c.nombre_completo, "rut": _rut(c)}
            for c in (partida.contrayente_1, partida.contrayente_2)
        ]
        texto = f"{sujetos[0]['nombre']} y {sujetos[1]['nombre']} contrajeron matrimonio el {fecha}"
    else:
        etiqueta = (
            "Bautizado" if partida.tipo_sacramento == TipoSacramento.BAUTISMO else "Confirmado"
        )
        persona = partida.persona
        sujetos = [{"rol": etiqueta, "nombre": persona.nombre_completo, "rut": _rut(persona)}]
        texto = f"{persona.nombre_completo} recibió {sacramento} el {fecha}"
        if partida.tipo_sacramento == TipoSacramento.BAUTISMO:
            if partida.fecha_nacimiento:
                detalles.append(["Fecha de nacimiento", _fecha(partida.fecha_nacimiento)])
            if partida.lugar_nacimiento:
                detalles.append(["Lugar de nacimiento", partida.lugar_nacimiento])
        else:
            if partida.obispo:
                detalles.append(["Obispo", partida.obispo])
            if partida.parroquia_bautismo_declarada:
                detalles.append(["Bautismo en", partida.parroquia_bautismo_declarada])
    if partida.ministro:
        texto += f", ministrado por {partida.ministro}"
        detalles.append(["Ministro", partida.ministro])
    texto = (
        f"Certifico que, según consta en el {ubicacion} de los registros de {libro_de} "
        f"de esta parroquia, {texto}."
    )

    R = Participante.Rol
    for etiqueta, roles in (
        ("Padres", (R.PADRE, R.MADRE)),
        ("Padrinos", (R.PADRINO, R.MADRINA)),
        ("Testigos", (R.TESTIGO,)),
    ):
        valor = _nombres(participantes, roles)
        if valor:
            detalles.append([etiqueta, valor])

    contenido = {
        "tipo": partida.tipo_sacramento,
        "titulo": titulo,
        "diocesis": parroquia.diocesis.nombre,
        "parroquia": parroquia.nombre,
        "comuna": parroquia.comuna,
        "parroco": parroquia.parroco_actual,
        "ubicacion": ubicacion,
        "fecha_sacramento": fecha,
        "texto": texto,
        "sujetos": sujetos,
        "detalles": detalles,
        "notas": [{"fecha": _fecha(n.fecha), "texto": n.texto} for n in partida.notas.all()],
        "advertencia": (
            "Transcripción pendiente de validación por el párroco."
            if partida.estado == partida.Estado.BORRADOR
            else ""
        ),
    }
    return contenido


def emitir(partida, usuario, motivo):
    """Crea la emisión con folio correlativo por parroquia y año.

    El bloqueo de la fila de la parroquia serializa las emisiones concurrentes,
    de modo que el correlativo no se repite ni deja huecos.
    """
    with transaction.atomic():
        parroquia = Parroquia.objects.select_for_update().get(pk=partida.libro.parroquia_id)
        anio = timezone.localdate().year
        ultima = EmisionCertificado.objects.filter(parroquia=parroquia, anio=anio).aggregate(
            m=Max("secuencia")
        )["m"]
        secuencia = (ultima or 0) + 1
        folio = f"{parroquia.codigo}-{anio}-{secuencia:06d}"
        contenido = construir_contenido(partida)
        return EmisionCertificado.objects.create(
            partida=partida,
            parroquia=parroquia,
            anio=anio,
            secuencia=secuencia,
            folio_emision=folio,
            emitido_por=usuario,
            motivo=motivo,
            contenido=contenido,
            hash_contenido=calcular_hash(contenido, folio),
            es_demo=settings.CERTIFICADOS_ES_DEMO,
        )
