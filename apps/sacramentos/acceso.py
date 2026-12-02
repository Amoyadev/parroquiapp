"""Obtención de partidas respetando el alcance por parroquia (A01)."""

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import registrar

from .busqueda import MODELO_POR_TIPO
from .models import Partida


def partida_visible(request, pk):
    """La partida (en su clase concreta) o ``None`` si no existe, está anulada o es ajena.

    Si existe pero pertenece a otra parroquia, deja constancia del intento. El
    llamador responde 404 en todos los casos, para no confirmar su existencia.
    """
    en_alcance = Partida.objects.visibles_para(request.user).filter(pk=pk)
    base = en_alcance.exclude(estado=Partida.Estado.ANULADA).first()
    if base is None:
        if not en_alcance.exists() and Partida.objects.filter(pk=pk).exists():
            registrar(
                EventoAuditoria.Tipo.ACCESO_DENEGADO,
                request,
                objeto_tipo="Partida",
                objeto_id=pk,
            )
        return None
    clase = MODELO_POR_TIPO[base.tipo_sacramento]
    consulta = clase.objects.select_related("persona", "libro__parroquia__diocesis")
    if base.tipo_sacramento == "MATRIMONIO":
        consulta = consulta.select_related("contrayente_1", "contrayente_2")
    return consulta.get(pk=base.pk)
