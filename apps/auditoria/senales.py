"""Registro de LOGIN_OK / LOGIN_FALLIDO / LOGOUT y bloqueos de axes."""

from axes.signals import user_locked_out
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .models import EventoAuditoria
from .servicios import origen, registrar


@receiver(user_logged_in)
def al_ingresar(sender, request, user, **kwargs):
    registrar(
        EventoAuditoria.Tipo.LOGIN_OK,
        request=request,
        usuario=user,
        detalle={"origen": origen(request)},
    )


@receiver(user_logged_out)
def al_salir(sender, request, user, **kwargs):
    registrar(EventoAuditoria.Tipo.LOGOUT, request=request, usuario=user)


@receiver(user_login_failed)
def al_fallar(sender, credentials, request=None, **kwargs):
    intentado = str((credentials or {}).get("username", ""))[:150]
    registrar(
        EventoAuditoria.Tipo.LOGIN_FALLIDO,
        request=request,
        detalle={"usuario_intentado": intentado, "origen": origen(request)},
    )


@receiver(user_locked_out)
def al_bloquear(sender, request=None, username=None, **kwargs):
    registrar(
        EventoAuditoria.Tipo.LOGIN_FALLIDO,
        request=request,
        detalle={"usuario_intentado": str(username or "")[:150], "bloqueado": True},
    )
