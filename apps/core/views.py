from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.generic import TemplateView

from apps.clima.servicios import obtener_clima
from apps.liturgia.servicios import obtener_lectura

from . import retratos
from .estadisticas import registros_anadidos


@require_GET
@never_cache
@transaction.non_atomic_requests
def health(request):
    """Comprobación de vida: sin datos y sin autenticación."""
    return HttpResponse("ok", content_type="text/plain")


class InicioView(LoginRequiredMixin, TemplateView):
    template_name = "core/inicio.html"

    @staticmethod
    def _clima(usuario):
        """Clima en la comuna de la primera parroquia del usuario que tenga ubicación."""
        parroquia = (
            usuario.parroquias.filter(activa=True, latitud__isnull=False, longitud__isnull=False)
            .order_by("nombre")
            .first()
        )
        if parroquia is None:
            return None
        clima = obtener_clima(parroquia.latitud, parroquia.longitud)
        if clima is None:
            return None
        return {**clima, "comuna": parroquia.comuna, "region": parroquia.region}

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        usuario = self.request.user
        contexto["hoy"] = timezone.localdate()
        contexto["lectura"] = obtener_lectura(contexto["hoy"])
        contexto["clima"] = self._clima(usuario)
        contexto["retratos_iniciales"] = retratos.elegir()
        contexto["retratos_todos"] = retratos.todos()
        contexto["retratos_cada_ms"] = retratos.SEGUNDOS_ENTRE_CAMBIOS * 1000
        if usuario.has_perm("sacramentos.view_partida"):
            contexto["estadisticas"] = registros_anadidos(usuario)
        return contexto
