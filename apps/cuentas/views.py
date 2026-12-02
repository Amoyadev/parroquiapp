from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import render

from .forms import FormularioLogin


class IngresoView(LoginView):
    template_name = "cuentas/login.html"
    authentication_form = FormularioLogin
    redirect_authenticated_user = True


class SalidaView(LogoutView):
    """Cierre de sesión: solo POST (Django 5)."""


def respuesta_bloqueo(request, credentials, *args, **kwargs):
    """Respuesta de django-axes al superar los intentos permitidos."""
    return render(
        request,
        "cuentas/login.html",
        {"form": FormularioLogin(request), "bloqueado": True},
        status=403,
    )
