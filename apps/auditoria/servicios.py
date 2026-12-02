"""Punto único para registrar eventos de auditoría."""

from datetime import timedelta

from django.utils import timezone

from .models import EventoAuditoria


def ip_cliente(request):
    if request is None:
        return None
    reenviada = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = reenviada.split(",")[-1].strip() if reenviada else request.META.get("REMOTE_ADDR")
    return ip or None


def registrar(tipo, request=None, usuario=None, objeto_tipo="", objeto_id="", detalle=None):
    """Crea un EventoAuditoria. Nunca recibe datos personales salvo términos de búsqueda."""
    if usuario is None and request is not None:
        candidato = getattr(request, "user", None)
        usuario = candidato if candidato is not None and candidato.is_authenticated else None
    return EventoAuditoria.objects.create(
        usuario=usuario,
        tipo=tipo,
        objeto_tipo=objeto_tipo,
        objeto_id=str(objeto_id) if objeto_id else "",
        detalle=detalle or {},
        ip=ip_cliente(request),
        user_agent=(request.META.get("HTTP_USER_AGENT", "")[:300] if request is not None else ""),
    )


def busquedas_recientes(usuario, segundos=60):
    """Búsquedas registradas por el usuario en la última ventana (límite de tasa, A06)."""
    desde = timezone.now() - timedelta(seconds=segundos)
    return EventoAuditoria.objects.filter(
        usuario=usuario, tipo=EventoAuditoria.Tipo.BUSQUEDA, creado_en__gte=desde
    ).count()
