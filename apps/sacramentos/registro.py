"""Alta de una partida desde un formulario validado (todo o nada)."""

from django.conf import settings
from django.db import transaction

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import registrar as auditar
from apps.core.rut import normalizar_rut

from .models import (
    Libro,
    Participante,
    Partida,
    PartidaBautismo,
    PartidaConfirmacion,
    PartidaMatrimonio,
    Persona,
    TipoSacramento,
)


def _persona(datos, prefijo, usuario, extra=None):
    """Reutiliza a la persona si ya existe con ese RUT; si no, la crea."""
    rut = normalizar_rut(datos[f"{prefijo}rut"]) if datos.get(f"{prefijo}rut") else None
    if rut:
        existente = Persona.objects.filter(rut=rut).first()
        if existente:
            return existente
    return Persona.objects.create(
        nombres=datos[f"{prefijo}nombres"],
        apellido_paterno=datos[f"{prefijo}apellido_paterno"],
        apellido_materno=datos.get(f"{prefijo}apellido_materno", ""),
        rut=rut,
        es_demo=settings.MODO_DEMO,
        creado_por=usuario,
        **(extra or {}),
    )


@transaction.atomic
def registrar_partida(tipo, datos, usuario, request=None):
    """Crea libro (si falta), persona(s), partida y participantes. Estado: BORRADOR."""
    demo = settings.MODO_DEMO
    anio = datos["fecha_sacramento"].year
    libro = (
        Libro.objects.select_for_update()
        .filter(parroquia=datos["parroquia"], tipo_sacramento=tipo, numero=datos["libro"])
        .first()
    )
    if libro is None:
        libro = Libro.objects.create(
            parroquia=datos["parroquia"],
            tipo_sacramento=tipo,
            numero=datos["libro"],
            anio_inicio=anio,
            anio_fin=anio,
            es_demo=demo,
            creado_por=usuario,
        )
    else:
        libro.anio_inicio = min(filter(None, [libro.anio_inicio, anio]))
        libro.anio_fin = max(filter(None, [libro.anio_fin, anio]))
        libro.save(update_fields=["anio_inicio", "anio_fin", "actualizado_en"])

    comunes = {
        "libro": libro,
        "numero_partida": datos["numero_partida"],
        "folio": datos.get("folio") or None,
        "fecha_sacramento": datos["fecha_sacramento"],
        "ministro": datos.get("ministro", ""),
        "estado": Partida.Estado.BORRADOR,  # el párroco la valida después
        "es_demo": demo,
        "creado_por": usuario,
    }
    if tipo == TipoSacramento.BAUTISMO:
        persona = _persona(
            datos,
            "",
            usuario,
            {
                "fecha_nacimiento": datos.get("fecha_nacimiento"),
                "lugar_nacimiento": datos.get("lugar_nacimiento", ""),
            },
        )
        partida = PartidaBautismo.objects.create(
            persona=persona,
            fecha_nacimiento=datos.get("fecha_nacimiento"),
            lugar_nacimiento=datos.get("lugar_nacimiento", ""),
            nombre_padre=datos.get("padre", ""),
            nombre_madre=datos.get("madre", ""),
            **comunes,
        )
    elif tipo == TipoSacramento.CONFIRMACION:
        persona = _persona(datos, "", usuario)
        partida = PartidaConfirmacion.objects.create(
            persona=persona,
            obispo=datos.get("obispo", ""),
            parroquia_bautismo_declarada=datos.get("parroquia_bautismo_declarada", ""),
            **comunes,
        )
    else:
        c1, c2 = _persona(datos, "c1_", usuario), _persona(datos, "c2_", usuario)
        partida = PartidaMatrimonio.objects.create(
            persona=c1, contrayente_1=c1, contrayente_2=c2, **comunes
        )

    Participante.objects.bulk_create(
        [
            Participante(partida=partida, rol=rol, nombre_texto=datos[campo], creado_por=usuario)
            for campo, rol in _participantes(tipo)
            if datos.get(campo)
        ]
    )
    auditar(
        EventoAuditoria.Tipo.CAMBIO_DATOS,
        request,
        usuario=usuario,
        objeto_tipo="Partida",
        objeto_id=partida.pk,
        detalle={"accion": "crear", "sacramento": tipo, "origen": "formulario"},
    )
    return partida


def _participantes(tipo):
    from .forms_anadir import FORMULARIOS

    return FORMULARIOS[tipo].participantes
