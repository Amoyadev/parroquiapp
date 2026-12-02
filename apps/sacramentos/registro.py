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


# --- corrección de una partida --------------------------------------------------------------

# campo del formulario -> (dónde vive, atributo, etiqueta para el historial)
_COMUNES = {
    "numero_partida": ("partida", "numero_partida", "Partida N°"),
    "folio": ("partida", "folio", "Folio"),
    "fecha_sacramento": ("partida", "fecha_sacramento", "Fecha"),
    "ministro": ("partida", "ministro", "Presbítero"),
}
_PERSONA = {
    "nombres": ("persona", "nombres", "Nombres"),
    "apellido_paterno": ("persona", "apellido_paterno", "Primer apellido"),
    "apellido_materno": ("persona", "apellido_materno", "Segundo apellido"),
}
_BAUTISMO = {
    "fecha_nacimiento": ("persona", "fecha_nacimiento", "Fecha de nacimiento"),
    "lugar_nacimiento": ("persona", "lugar_nacimiento", "Lugar de nacimiento"),
}
_CONFIRMACION = {
    "obispo": ("partida", "obispo", "Obispo"),
    "parroquia_bautismo_declarada": ("partida", "parroquia_bautismo_declarada", "Bautismo en"),
}
# Los padres viven en la partida (nombre_padre/nombre_madre, fuente de verdad) y también como
# filas de Participante; ambos se mantienen iguales.
_PADRES_EN_PARTIDA = {"padre": "nombre_padre", "madre": "nombre_madre"}
_ETIQUETAS_PARTICIPANTE = {
    "padre": "Padre",
    "madre": "Madre",
    "padrino": "Padrino",
    "madrina": "Madrina",
    "testigo1": "Primer testigo",
    "testigo2": "Segundo testigo",
}


def _campos_edicion(tipo):
    mapa = {**_COMUNES}
    if tipo == TipoSacramento.MATRIMONIO:
        for prefijo, destino, etiqueta in (
            ("c1_", "contrayente_1", "Contrayente 1"),
            ("c2_", "contrayente_2", "Contrayente 2"),
        ):
            for campo, (_, attr, nombre) in _PERSONA.items():
                mapa[f"{prefijo}{campo}"] = (destino, attr, f"{nombre} ({etiqueta})")
    else:
        mapa.update(_PERSONA)
    if tipo == TipoSacramento.BAUTISMO:
        mapa.update(_BAUTISMO)
    if tipo == TipoSacramento.CONFIRMACION:
        mapa.update(_CONFIRMACION)
    return mapa


def _texto(valor):
    return "" if valor is None else str(valor)


@transaction.atomic
def actualizar_partida(partida, datos, usuario, request=None):
    """Aplica una corrección y devuelve {campo: [antes, después]} (vacío si nada cambió).

    Solo se consideran los campos presentes en ``datos``. Nunca toca el RUT, la parroquia ni
    el libro. Si una partida VALIDADA la corrige quien no puede validar, vuelve a BORRADOR.
    """
    from apps.auditoria.models import EventoAuditoria as Evento
    from apps.sacramentos.forms_anadir import FORMULARIOS
    from apps.sacramentos.forms_editar import participantes_por_campo

    from .models import CambioPartida

    tipo = partida.tipo_sacramento
    objetos = {"partida": partida, "persona": partida.persona}
    if tipo == TipoSacramento.MATRIMONIO:
        objetos["contrayente_1"] = partida.contrayente_1
        objetos["contrayente_2"] = partida.contrayente_2
    cambios, tocados = {}, set()

    for campo, (donde, atributo, etiqueta) in _campos_edicion(tipo).items():
        if campo not in datos:
            continue
        objeto = objetos[donde]
        nuevo = datos[campo]
        if atributo == "folio":
            nuevo = nuevo or None
        if _texto(getattr(objeto, atributo)) != _texto(nuevo):
            cambios[etiqueta] = [_texto(getattr(objeto, atributo)), _texto(nuevo)]
            setattr(objeto, atributo, nuevo)
            tocados.add(donde)
        # El nacimiento del bautizado vive también en la partida.
        if tipo == TipoSacramento.BAUTISMO and campo in ("fecha_nacimiento", "lugar_nacimiento"):
            setattr(partida, atributo, nuevo)
            tocados.add("partida")

    especificacion = FORMULARIOS[tipo].participantes
    existentes = participantes_por_campo(partida, especificacion)
    for campo, rol in especificacion:
        if campo not in datos:
            continue
        nuevo, actual = datos[campo] or "", existentes[campo]
        atributo = _PADRES_EN_PARTIDA.get(campo)
        antes = getattr(partida, atributo) if atributo else (actual.nombre_texto if actual else "")
        if antes != nuevo:
            cambios[_ETIQUETAS_PARTICIPANTE.get(campo, campo)] = [antes, nuevo]
            if atributo:
                setattr(partida, atributo, nuevo)
                tocados.add("partida")
        # La fila de participante siempre queda igual al valor vigente.
        if actual and nuevo:
            if actual.nombre_texto != nuevo:
                actual.nombre_texto = nuevo
                actual.save(update_fields=["nombre_texto", "actualizado_en"])
        elif actual and not nuevo:
            actual.delete()
        elif nuevo:
            Participante.objects.create(
                partida=partida, rol=rol, nombre_texto=nuevo, creado_por=usuario
            )

    if not cambios:
        return {}

    if partida.estado == Partida.Estado.VALIDADA and not usuario.has_perm(
        "sacramentos.validar_partida"
    ):
        cambios["Estado"] = ["Validada", "Sin validar"]
        partida.estado = Partida.Estado.BORRADOR
        partida.validada_por = None
        partida.validada_en = None
        tocados.add("partida")
    for donde in tocados - {"partida"}:
        objetos[donde].save()
    partida.save()
    anios = [a for a in (partida.libro.anio_inicio, partida.fecha_sacramento.year) if a]
    partida.libro.anio_inicio, partida.libro.anio_fin = (
        min(anios),
        max(partida.libro.anio_fin or 0, partida.fecha_sacramento.year),
    )
    partida.libro.save(update_fields=["anio_inicio", "anio_fin", "actualizado_en"])

    cambio = CambioPartida.objects.create(partida=partida, usuario=usuario, cambios=cambios)
    auditar(
        Evento.Tipo.CAMBIO_DATOS,
        request,
        usuario=usuario,
        objeto_tipo="Partida",
        objeto_id=partida.pk,
        detalle={
            "accion": "editar",
            "sacramento": tipo,
            "campos": sorted(cambios),  # solo los nombres de los campos, no sus valores
            "cambio": str(cambio.pk),
        },
    )
    return cambios
