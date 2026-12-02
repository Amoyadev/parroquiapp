"""Búsqueda de partidas por sacramento (spec §6.3, A05/A06).

Solo ORM parametrizado. El término se interpreta como RUT si contiene dígitos
y como nombre en caso contrario (comparación sin tildes ni mayúsculas, con
tolerancia a errores de tipeo mediante trigramas de PostgreSQL).
"""

from django.contrib.postgres.search import TrigramSimilarity
from django.db.models import Exists, OuterRef, Q
from django.db.models.functions import Greatest

from apps.core.rut import normalizar_rut, validar_rut
from apps.core.texto import normalizar_nombre

from .models import (
    Participante,
    Partida,
    PartidaBautismo,
    PartidaConfirmacion,
    PartidaMatrimonio,
    TipoSacramento,
)

MODELO_POR_TIPO = {
    TipoSacramento.BAUTISMO: PartidaBautismo,
    TipoSacramento.CONFIRMACION: PartidaConfirmacion,
    TipoSacramento.MATRIMONIO: PartidaMatrimonio,
}

MIN_CARACTERES = 3
POR_PAGINA = 25


class TerminoInvalido(ValueError):
    """El término de búsqueda no es utilizable (mensaje apto para el usuario)."""


def interpretar_termino(termino):
    """Devuelve ("rut", "12345678-5") o ("nombre", "jose perez")."""
    termino = (termino or "").strip()
    if any(c.isdigit() for c in termino):
        if not validar_rut(termino):
            raise TerminoInvalido("RUT inválido: revise el número y el dígito verificador.")
        return "rut", normalizar_rut(termino)
    normalizado = normalizar_nombre(termino)
    if len(normalizado.replace(" ", "")) < MIN_CARACTERES:
        raise TerminoInvalido(f"Ingrese al menos {MIN_CARACTERES} letras o un RUT.")
    return "nombre", normalizado


# Las palabras cortas solo coinciden por contenido; la tolerancia a errores de tipeo
# (similitud de trigramas por palabra) se aplica desde esta longitud.
MIN_DIFUSA = 4


def _coincide_nombre(campo, normalizado):
    """Cada palabra del término debe aparecer en el nombre, exacta o aproximada."""
    filtro = Q()
    for token in normalizado.split():
        condicion = Q(**{f"{campo}__contains": token})
        if len(token) >= MIN_DIFUSA:
            condicion |= Q(**{f"{campo}__trigram_word_similar": token})
        filtro &= condicion
    return filtro


# Columnas por las que se puede ordenar la tabla de resultados.
ORDEN = {
    "nombre": ["persona__apellido_paterno", "persona__apellido_materno", "persona__nombres"],
    "fecha": ["fecha_sacramento"],
    "libro": ["libro__numero", "numero_partida"],
    "presbitero": ["ministro"],
    "parroquia": ["libro__parroquia__nombre"],
}


def _orden(orden):
    """ "-fecha" -> ["-fecha_sacramento", ...]; ignora cualquier valor no permitido."""
    descendente = orden.startswith("-")
    columnas = ORDEN.get(orden.lstrip("-"))
    if not columnas:
        return []
    return [f"-{c}" if descendente else c for c in columnas]


def buscar(
    usuario,
    tipo,
    termino="",
    parroquia=None,
    fecha_desde=None,
    fecha_hasta=None,
    presbitero="",
    libro=None,
    partida=None,
    padres="",
    padrino="",
    testigo="",
    orden="",
):
    """Partidas visibles para ``usuario`` que cumplen todos los criterios indicados."""
    clase = MODELO_POR_TIPO[tipo]
    modo, valor = interpretar_termino(termino) if termino else (None, None)

    qs = (
        clase.objects.visibles_para(usuario)
        .exclude(estado=Partida.Estado.ANULADA)
        .select_related("persona", "libro__parroquia")
        .prefetch_related("participantes")
    )
    campos = ["persona"]
    if tipo == TipoSacramento.MATRIMONIO:
        qs = qs.select_related("contrayente_1", "contrayente_2")
        campos.append("contrayente_2")

    if modo == "rut":
        filtro = Q()
        for campo in campos:
            filtro |= Q(**{f"{campo}__rut": valor})
        qs = qs.filter(filtro)
    elif modo == "nombre":
        filtro = Q()
        for campo in campos:
            filtro |= _coincide_nombre(f"{campo}__nombre_normalizado", valor)
        similitudes = [TrigramSimilarity(f"{c}__nombre_normalizado", valor) for c in campos]
        puntaje = similitudes[0] if len(similitudes) == 1 else Greatest(*similitudes)
        qs = qs.filter(filtro).annotate(puntaje=puntaje)

    if parroquia is not None:
        qs = qs.filter(libro__parroquia=parroquia)
    if fecha_desde:
        qs = qs.filter(fecha_sacramento__gte=fecha_desde)
    if fecha_hasta:
        qs = qs.filter(fecha_sacramento__lte=fecha_hasta)
    if presbitero:
        qs = qs.filter(ministro__unaccent__icontains=normalizar_nombre(presbitero))
    if libro:
        qs = qs.filter(libro__numero=libro)
    if partida:
        qs = qs.filter(numero_partida=partida)
    if padres and tipo == TipoSacramento.BAUTISMO:
        qs = qs.filter(
            Q(nombre_padre__unaccent__icontains=padres)
            | Q(nombre_madre__unaccent__icontains=padres)
        )

    for texto, roles, aplica in (
        (
            padrino,
            (Participante.Rol.PADRINO, Participante.Rol.MADRINA),
            TipoSacramento.CONFIRMACION,
        ),
        (testigo, (Participante.Rol.TESTIGO,), TipoSacramento.MATRIMONIO),
    ):
        if texto and tipo == aplica:
            qs = qs.filter(
                Exists(
                    Participante.objects.filter(
                        partida=OuterRef("pk"),
                        rol__in=roles,
                        nombre_texto__unaccent__icontains=texto,
                    )
                )
            )

    criterio = _orden(orden) or (["-puntaje"] if modo == "nombre" else [])
    return qs.order_by(*criterio, "fecha_sacramento", "libro__numero", "numero_partida")


def ultimos_registros(usuario, tipo, cantidad=10):
    """Los últimos registros añadidos (por fecha de ingreso) que el usuario puede ver."""
    qs = (
        MODELO_POR_TIPO[tipo]
        .objects.visibles_para(usuario)
        .exclude(estado=Partida.Estado.ANULADA)
        .select_related("persona", "libro__parroquia")
    )
    if tipo == TipoSacramento.MATRIMONIO:
        qs = qs.select_related("contrayente_1", "contrayente_2")
    return qs.order_by("-creado_en")[:cantidad]
