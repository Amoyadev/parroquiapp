"""Carga masiva de confirmaciones y matrimonios (misma mecánica que los bautizos)."""

from dataclasses import asdict, dataclass, field
from datetime import date

from django.db import transaction

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import registrar
from apps.core.rut import normalizar_rut

from .importacion import Resultado
from .models import (
    Libro,
    Participante,
    PartidaConfirmacion,
    PartidaMatrimonio,
    Persona,
    TipoSacramento,
)


def _nombre(nombres, paterno, materno):
    return " ".join(p for p in (nombres, paterno, materno) if p)


@dataclass
class FilaConfirmacion:
    linea: int
    numero: int
    fecha: date
    nombres: str
    apellido_paterno: str
    apellido_materno: str
    rut: str
    folio: str
    obispo: str
    parroquia_bautismo: str
    padrinos: list[str]
    sacerdote: str
    texto_original: str
    advertencias: list[str] = field(default_factory=list)

    @property
    def nombre_completo(self):
        return _nombre(self.nombres, self.apellido_paterno, self.apellido_materno)

    def a_dict(self):
        return {**asdict(self), "fecha": self.fecha.isoformat()}

    @classmethod
    def de_dict(cls, d):
        return cls(**{**d, "fecha": date.fromisoformat(d["fecha"])})


@dataclass
class FilaMatrimonio:
    linea: int
    numero: int
    fecha: date
    c1_nombres: str
    c1_apellido_paterno: str
    c1_apellido_materno: str
    c1_rut: str
    c2_nombres: str
    c2_apellido_paterno: str
    c2_apellido_materno: str
    c2_rut: str
    folio: str
    testigos: list[str]
    sacerdote: str
    texto_original: str
    advertencias: list[str] = field(default_factory=list)

    @property
    def contrayente_1(self):
        return _nombre(self.c1_nombres, self.c1_apellido_paterno, self.c1_apellido_materno)

    @property
    def contrayente_2(self):
        return _nombre(self.c2_nombres, self.c2_apellido_paterno, self.c2_apellido_materno)

    def a_dict(self):
        return {**asdict(self), "fecha": self.fecha.isoformat()}

    @classmethod
    def de_dict(cls, d):
        return cls(**{**d, "fecha": date.fromisoformat(d["fecha"])})


def _persona(nombres, paterno, materno, rut, usuario, es_demo):
    """Reutiliza a la persona si ya existe con ese RUT; si no, la crea."""
    rut = normalizar_rut(rut) if rut else None
    if rut:
        existente = Persona.objects.filter(rut=rut).first()
        if existente:
            return existente
    return Persona.objects.create(
        nombres=nombres,
        apellido_paterno=paterno,
        apellido_materno=materno,
        rut=rut,
        es_demo=es_demo,
        creado_por=usuario,
    )


def _libro(parroquia, tipo, numero, filas, usuario, es_demo):
    anios = [f.fecha.year for f in filas]
    libro = Libro.objects.filter(parroquia=parroquia, tipo_sacramento=tipo, numero=numero).first()
    if libro is None:
        return Libro.objects.create(
            parroquia=parroquia,
            tipo_sacramento=tipo,
            numero=numero,
            anio_inicio=min(anios),
            anio_fin=max(anios),
            es_demo=es_demo,
            creado_por=usuario,
        )
    libro.anio_inicio = min(filter(None, [libro.anio_inicio, *anios]))
    libro.anio_fin = max(filter(None, [libro.anio_fin, *anios]))
    libro.save(update_fields=["anio_inicio", "anio_fin", "actualizado_en"])
    return libro


def _existentes(parroquia, tipo, numero_libro):
    libro = Libro.objects.filter(
        parroquia=parroquia, tipo_sacramento=tipo, numero=numero_libro
    ).first()
    return set(libro.partidas.values_list("numero_partida", flat=True)) if libro else set()


def _importar(tipo, filas, parroquia, numero_libro, crear, usuario, es_demo, origen, request):
    resultado = Resultado(leidas=len(filas))
    existentes = _existentes(parroquia, tipo, numero_libro)
    nuevas = [f for f in filas if f.numero not in existentes]
    resultado.omitidas, resultado.nuevas = len(filas) - len(nuevas), len(nuevas)
    resultado.con_advertencias = sum(1 for f in nuevas if f.advertencias)
    if not nuevas:
        return resultado
    with transaction.atomic():
        libro = _libro(parroquia, tipo, numero_libro, nuevas, usuario, es_demo)
        participantes = []
        for fila in nuevas:
            participantes.extend(crear(libro, fila, usuario, es_demo))
        Participante.objects.bulk_create(participantes)
        resultado.participantes = len(participantes)
        registrar(
            EventoAuditoria.Tipo.CAMBIO_DATOS,
            request,
            usuario=usuario,
            objeto_tipo="Libro",
            objeto_id=libro.pk,
            detalle={
                "origen": origen,
                "sacramento": tipo,
                "partidas_creadas": len(nuevas),
                "con_advertencias": resultado.con_advertencias,
                "omitidas_existentes": resultado.omitidas,
                "participantes_creados": len(participantes),
            },
        )
    return resultado


def _crear_confirmacion(libro, f, usuario, es_demo):
    persona = _persona(f.nombres, f.apellido_paterno, f.apellido_materno, f.rut, usuario, es_demo)
    partida = PartidaConfirmacion.objects.create(
        libro=libro,
        numero_partida=f.numero,
        folio=f.folio or None,
        fecha_sacramento=f.fecha,
        ministro=f.sacerdote,
        persona=persona,
        texto_transcrito=f.texto_original,
        estado=PartidaConfirmacion.Estado.BORRADOR,
        obispo=f.obispo,
        parroquia_bautismo_declarada=f.parroquia_bautismo,
        es_demo=es_demo,
        creado_por=usuario,
    )
    roles = (Participante.Rol.PADRINO, Participante.Rol.MADRINA)
    return [
        Participante(partida=partida, rol=rol, nombre_texto=n, creado_por=usuario)
        for rol, n in zip(roles, f.padrinos, strict=False)
    ]


def _crear_matrimonio(libro, f, usuario, es_demo):
    c1 = _persona(
        f.c1_nombres, f.c1_apellido_paterno, f.c1_apellido_materno, f.c1_rut, usuario, es_demo
    )
    c2 = _persona(
        f.c2_nombres, f.c2_apellido_paterno, f.c2_apellido_materno, f.c2_rut, usuario, es_demo
    )
    partida = PartidaMatrimonio.objects.create(
        libro=libro,
        numero_partida=f.numero,
        folio=f.folio or None,
        fecha_sacramento=f.fecha,
        ministro=f.sacerdote,
        persona=c1,
        contrayente_1=c1,
        contrayente_2=c2,
        texto_transcrito=f.texto_original,
        estado=PartidaMatrimonio.Estado.BORRADOR,
        es_demo=es_demo,
        creado_por=usuario,
    )
    return [
        Participante(
            partida=partida, rol=Participante.Rol.TESTIGO, nombre_texto=n, creado_por=usuario
        )
        for n in f.testigos
    ]


def importar_confirmaciones(
    filas, parroquia, numero_libro, usuario=None, es_demo=True, origen="excel", request=None
):
    return _importar(
        TipoSacramento.CONFIRMACION,
        filas,
        parroquia,
        numero_libro,
        _crear_confirmacion,
        usuario,
        es_demo,
        origen,
        request,
    )


def importar_matrimonios(
    filas, parroquia, numero_libro, usuario=None, es_demo=True, origen="excel", request=None
):
    return _importar(
        TipoSacramento.MATRIMONIO,
        filas,
        parroquia,
        numero_libro,
        _crear_matrimonio,
        usuario,
        es_demo,
        origen,
        request,
    )
