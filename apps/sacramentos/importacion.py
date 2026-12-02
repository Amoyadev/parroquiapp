"""Importación de partidas de bautismo desde TSV (transcripción de libros).

Formato: separado por tabuladores, con encabezado
``N.º  Fecha de Bautismo  Nombre del Bautizado  Padres  Padrinos  Sacerdote``.
Una línea física que no empieza con ``<dígitos><TAB>`` es continuación del registro anterior.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime

from django.db import transaction

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import registrar

from .models import Libro, Participante, PartidaBautismo, Persona, TipoSacramento

_INICIO_REGISTRO = re.compile(r"^\d+\t")
_SEPARADOR_Y = re.compile(r"\s+y\s+")


class ErrorFila(Exception):
    """Fila que no se puede importar (el import completo se aborta)."""


@dataclass
class FilaBautismo:
    linea: int
    numero: int
    fecha: date
    nombres: str
    apellido_paterno: str
    apellido_materno: str
    padres: list[str]
    padrinos: list[str]
    sacerdote: str
    texto_original: str
    advertencias: list[str] = field(default_factory=list)


@dataclass
class Resultado:
    leidas: int = 0
    nuevas: int = 0
    con_advertencias: int = 0
    omitidas: int = 0
    errores: list[tuple[int, str]] = field(default_factory=list)
    advertencias: list[tuple[int, int, str]] = field(default_factory=list)  # (línea, N.º, motivo)
    libro_creado: bool = False
    participantes: int = 0


def agrupar_registros(texto):
    """Une las líneas de continuación. Devuelve [(n.º de línea física inicial, registro)]."""
    registros = []
    for n, linea in enumerate(texto.replace("\r\n", "\n").split("\n"), start=1):
        if not linea.strip():
            continue
        if _INICIO_REGISTRO.match(linea):
            registros.append([n, linea.rstrip()])
        elif registros:
            registros[-1][1] += "\t" + linea.strip()
        # Una primera línea sin número es el encabezado: se descarta.
    return [(n, r) for n, r in registros]


def separar_nombre(completo):
    """Dos últimos tokens = apellidos; el resto = nombres.

    Devuelve (nombres, paterno, materno, advertencia).
    """
    tokens = completo.split()
    if len(tokens) >= 3:
        return " ".join(tokens[:-2]), tokens[-2], tokens[-1], None
    if len(tokens) == 2:
        return tokens[0], tokens[1], "", "nombre con solo un apellido"
    if len(tokens) == 1:
        return tokens[0], "", "", "nombre sin apellidos"
    return "", "", "", "nombre vacío"


def separar_pareja(texto):
    """ "A y B" -> [A, B]. Solo separa por la palabra aislada " y ". Devuelve (lista, adv)."""
    partes = [p.strip() for p in _SEPARADOR_Y.split(texto.strip()) if p.strip()]
    if len(partes) == 2:
        return partes, None
    if len(partes) == 1:
        return partes, "un solo nombre (se asigna al primer rol)"
    if not partes:
        return [], "campo vacío"
    return [partes[0], " y ".join(partes[1:])], "más de dos nombres (se asignan los dos primeros)"


def parsear_registro(linea, registro):
    """Convierte un registro en FilaBautismo. Lanza ErrorFila si es inutilizable."""
    campos = [c.strip() for c in registro.split("\t")]
    if len(campos) > 6 or len(campos) < 4:
        raise ErrorFila(f"se esperaban 6 columnas y hay {len(campos)}")
    advertencias = []
    if len(campos) < 6:
        advertencias.append(f"faltan {6 - len(campos)} columna(s) al final")
        campos += [""] * (6 - len(campos))
    numero_txt, fecha_txt, nombre, padres, padrinos, sacerdote = campos
    try:
        numero = int(numero_txt)
    except ValueError:
        raise ErrorFila("número de partida inválido") from None
    try:
        fecha = datetime.strptime(fecha_txt, "%d/%m/%Y").date()  # noqa: DTZ007
    except ValueError:
        raise ErrorFila("fecha inválida (se espera dd/mm/aaaa)") from None
    nombres, paterno, materno, adv = separar_nombre(nombre)
    if not nombres:
        raise ErrorFila("falta el nombre del bautizado")
    if adv:
        advertencias.append(adv)
    lista_padres, adv = separar_pareja(padres)
    if adv:
        advertencias.append("padres: " + adv)
    lista_padrinos, adv = separar_pareja(padrinos)
    if adv:
        advertencias.append("padrinos: " + adv)
    if not sacerdote:
        advertencias.append("sin sacerdote")
    return FilaBautismo(
        linea=linea,
        numero=numero,
        fecha=fecha,
        nombres=nombres,
        apellido_paterno=paterno,
        apellido_materno=materno,
        padres=lista_padres,
        padrinos=lista_padrinos,
        sacerdote=sacerdote,
        texto_original=" | ".join(campos),
        advertencias=advertencias,
    )


def parsear_texto(texto):
    """Devuelve (filas, errores[(línea, motivo)])."""
    filas, errores, vistos = [], [], set()
    for linea, registro in agrupar_registros(texto):
        try:
            fila = parsear_registro(linea, registro)
        except ErrorFila as e:
            errores.append((linea, str(e)))
            continue
        if fila.numero in vistos:
            errores.append((linea, f"número de partida {fila.numero} repetido en el archivo"))
            continue
        vistos.add(fila.numero)
        filas.append(fila)
    return filas, errores


def _participantes(partida, fila):
    roles_padres = (Participante.Rol.PADRE, Participante.Rol.MADRE)
    roles_padrinos = (Participante.Rol.PADRINO, Participante.Rol.MADRINA)
    pares = list(zip(roles_padres, fila.padres, strict=False)) + list(
        zip(roles_padrinos, fila.padrinos, strict=False)
    )
    return [Participante(partida=partida, rol=rol, nombre_texto=nombre) for rol, nombre in pares]


def importar_filas(filas, parroquia, numero_libro, dry_run=False):
    """Importa las filas en una sola transacción. En dry_run no escribe nada."""
    resultado = Resultado(leidas=len(filas))
    libro = Libro.objects.filter(
        parroquia=parroquia, tipo_sacramento=TipoSacramento.BAUTISMO, numero=numero_libro
    ).first()
    existentes = set(libro.partidas.values_list("numero_partida", flat=True)) if libro else set()
    nuevas = [f for f in filas if f.numero not in existentes]
    resultado.omitidas = len(filas) - len(nuevas)
    resultado.nuevas = len(nuevas)
    for f in nuevas:
        if f.advertencias:
            resultado.con_advertencias += 1
            resultado.advertencias.append((f.linea, f.numero, "; ".join(f.advertencias)))
    resultado.libro_creado = libro is None and bool(nuevas)
    resultado.participantes = sum(len(f.padres) + len(f.padrinos) for f in nuevas)
    if dry_run or not nuevas:
        return resultado

    with transaction.atomic():
        anios = [f.fecha.year for f in nuevas]
        if libro is None:
            libro = Libro.objects.create(
                parroquia=parroquia,
                tipo_sacramento=TipoSacramento.BAUTISMO,
                numero=numero_libro,
                anio_inicio=min(anios),
                anio_fin=max(anios),
                es_demo=True,
            )
        else:
            libro.anio_inicio = min(filter(None, [libro.anio_inicio, *anios]))
            libro.anio_fin = max(filter(None, [libro.anio_fin, *anios]))
            libro.save()
        participantes = []
        for f in nuevas:
            persona = Persona.objects.create(
                nombres=f.nombres,
                apellido_paterno=f.apellido_paterno,
                apellido_materno=f.apellido_materno,
                es_demo=True,
            )
            partida = PartidaBautismo.objects.create(
                libro=libro,
                numero_partida=f.numero,
                folio=None,
                fecha_sacramento=f.fecha,
                ministro=f.sacerdote,
                persona=persona,
                texto_transcrito=f.texto_original,
                # Nadie la validó: queda como borrador hasta revisión del párroco.
                estado=PartidaBautismo.Estado.BORRADOR,
                nombre_padre=f.padres[0] if f.padres else "",
                nombre_madre=f.padres[1] if len(f.padres) > 1 else "",
                es_demo=True,
            )
            participantes.extend(_participantes(partida, f))
        Participante.objects.bulk_create(participantes)
        registrar(
            EventoAuditoria.Tipo.CAMBIO_DATOS,
            objeto_tipo="Libro",
            objeto_id=libro.pk,
            detalle={
                "origen": "importar_bautizos",
                "filas_leidas": resultado.leidas,
                "partidas_creadas": resultado.nuevas,
                "con_advertencias": resultado.con_advertencias,
                "omitidas_existentes": resultado.omitidas,
                "participantes_creados": len(participantes),
            },
        )
    return resultado
