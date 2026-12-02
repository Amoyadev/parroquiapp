"""Validación de partidas por el párroco: confirmar que el sacramento se realizó."""

from django.db import transaction
from django.utils import timezone

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import registrar

from .models import CambioPartida, Partida

MIN_MOTIVO = 5


class NoValidable(Exception):
    """La partida ya no está pendiente (la validó o la rechazó otra persona)."""


def pendientes(usuario, tipo=None):
    """Borradores del alcance del usuario, los más antiguos primero."""
    qs = (
        Partida.objects.visibles_para(usuario)
        .filter(estado=Partida.Estado.BORRADOR)
        .select_related(
            "persona", "libro__parroquia", "creado_por", "partidamatrimonio__contrayente_2"
        )
        .order_by("creado_en", "pk")
    )
    return qs.filter(tipo_sacramento=tipo) if tipo else qs


def conteo_pendientes(usuario):
    """{tipo: n} de borradores por validar."""
    from django.db.models import Count

    base = Partida.objects.visibles_para(usuario).filter(estado=Partida.Estado.BORRADOR)
    return dict(base.values_list("tipo_sacramento").annotate(n=Count("pk")))


def siguiente(usuario, tipo=None, excluyendo=None):
    qs = pendientes(usuario, tipo)
    if excluyendo:
        qs = qs.exclude(pk=excluyendo)
    return qs.first()


def _pendiente_bloqueada(pk, usuario):
    """La partida bloqueada, o NoValidable si ya no es un borrador de su alcance."""
    partida = (
        Partida.objects.visibles_para(usuario)
        .select_for_update(of=("self",))
        .filter(pk=pk, estado=Partida.Estado.BORRADOR)
        .first()
    )
    if partida is None:
        raise NoValidable
    return partida


def _historial(partida, usuario, cambios):
    CambioPartida.objects.create(partida=partida, usuario=usuario, cambios=cambios)


@transaction.atomic
def validar(pk, usuario, request=None, accion="validar"):
    partida = _pendiente_bloqueada(pk, usuario)
    partida.estado = Partida.Estado.VALIDADA
    partida.validada_por = usuario
    partida.validada_en = timezone.now()
    partida.save(update_fields=["estado", "validada_por", "validada_en", "actualizado_en"])
    _historial(partida, usuario, {"Estado": ["Sin validar", "Validada"]})
    registrar(
        EventoAuditoria.Tipo.CAMBIO_DATOS,
        request,
        usuario=usuario,
        objeto_tipo="Partida",
        objeto_id=partida.pk,
        detalle={"accion": accion, "sacramento": partida.tipo_sacramento},
    )
    return partida


@transaction.atomic
def rechazar(pk, usuario, motivo, request=None):
    """Anula un borrador (el sacramento no se realizó o el dato es inválido). Exige motivo."""
    motivo = " ".join((motivo or "").split())
    if len(motivo) < MIN_MOTIVO:
        raise ValueError(f"Escriba el motivo (al menos {MIN_MOTIVO} letras).")
    partida = _pendiente_bloqueada(pk, usuario)
    partida.estado = Partida.Estado.ANULADA
    partida.save(update_fields=["estado", "actualizado_en"])
    _historial(partida, usuario, {"Estado": ["Sin validar", "Anulada"], "Motivo": ["", motivo]})
    registrar(
        EventoAuditoria.Tipo.CAMBIO_DATOS,
        request,
        usuario=usuario,
        objeto_tipo="Partida",
        objeto_id=partida.pk,
        detalle={"accion": "rechazar", "sacramento": partida.tipo_sacramento},
    )
    return partida


def validar_varias(ids, usuario, request=None, maximo=100):
    """Valida las indicadas que sigan pendientes. Devuelve (validadas, omitidas)."""
    ids = list(dict.fromkeys(ids))[:maximo]
    validadas = 0
    for pk in ids:
        try:
            validar(pk, usuario, request, accion="validar_varias")
            validadas += 1
        except NoValidable:
            continue
    return validadas, len(ids) - validadas
