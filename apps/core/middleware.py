"""Login requerido por defecto (A01): todo es privado salvo la lista blanca."""

from django.conf import settings
from django.contrib.auth.views import redirect_to_login


class LoginRequeridoMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated and not self._es_publica(request.path):
            return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
        return self.get_response(request)

    @staticmethod
    def _es_publica(ruta):
        return any(ruta.startswith(p) for p in settings.RUTAS_PUBLICAS)
