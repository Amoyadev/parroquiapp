from django.contrib.auth.views import LoginView, LogoutView
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from apps.core.info_publica import info_del_dia

from .forms import FormularioLogin


class IngresoView(LoginView):
    template_name = "cuentas/login.html"
    authentication_form = FormularioLogin
    redirect_authenticated_user = True

    def get_context_data(self, **kwargs):
        return super().get_context_data(info_publica=info_del_dia(), **kwargs)


class SalidaView(LogoutView):
    """Cierre de sesión: solo POST (Django 5)."""


def respuesta_bloqueo(request, credentials, *args, **kwargs):
    """Respuesta de django-axes al superar los intentos permitidos."""
    return render(
        request,
        "cuentas/login.html",
        {"form": FormularioLogin(request), "bloqueado": True, "info_publica": info_del_dia()},
        status=403,
    )


@require_POST
def mantener_sesion(request):
    """Renueva la sesión (cada petición autenticada la renueva). Solo la llama el navegador
    mientras la persona está trabajando; una pantalla abandonada sigue venciendo."""
    return HttpResponse(status=204)
