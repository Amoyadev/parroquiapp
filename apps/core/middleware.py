"""Login requerido por defecto (A01): todo es privado salvo la lista blanca."""

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponse
from django.utils.cache import add_never_cache_headers, patch_vary_headers


class LoginRequeridoMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.user.is_authenticated and not self._es_publica(request.path):
            redireccion = redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
            if request.headers.get("HX-Request") == "true":
                # Una petición parcial (HTMX) seguiría el 302 y pegaría la pantalla de login
                # dentro de la página. HX-Redirect fuerza una navegación completa al login.
                respuesta = HttpResponse(status=200)
                respuesta["HX-Redirect"] = redireccion["Location"]
                return respuesta
            return redireccion
        return self.get_response(request)

    @staticmethod
    def _es_publica(ruta):
        return any(ruta.startswith(p) for p in settings.RUTAS_PUBLICAS)


class SinCacheMiddleware:
    """Ninguna página dinámica se guarda en el navegador ni en un intermediario.

    Evita que, tras cerrar sesión o en un equipo compartido, el botón «atrás» muestre datos de una
    sesión anterior, y que una copia vieja de la pantalla (con un cambio ya hecho) siga a la vista.
    Los estáticos los sirve nginx y no pasan por aquí.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        if not request.path.startswith("/static/"):
            add_never_cache_headers(respuesta)
            patch_vary_headers(respuesta, ["Cookie"])
        return respuesta
