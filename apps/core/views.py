from django.conf import settings
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.generic import TemplateView

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import texto_origen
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
    def _ingresos(usuario):
        """Desde dónde se ingresó ahora y la vez anterior (para reconocer accesos ajenos)."""
        eventos = list(
            EventoAuditoria.objects.filter(
                usuario=usuario, tipo=EventoAuditoria.Tipo.LOGIN_OK
            ).order_by("-creado_en")[:2]
        )
        actual = eventos[0] if eventos else None
        anterior = eventos[1] if len(eventos) > 1 else None
        return {
            "ingreso_actual": texto_origen(actual),
            "ingreso_anterior": texto_origen(anterior),
            "ingreso_anterior_en": anterior.creado_en if anterior else None,
        }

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
        if settings.DEBUG:  # el origen del ingreso es una ayuda solo de desarrollo
            contexto.update(self._ingresos(usuario))
        contexto["retratos_iniciales"] = retratos.elegir()
        contexto["retratos_todos"] = retratos.todos()
        contexto["retratos_cada_ms"] = retratos.SEGUNDOS_ENTRE_CAMBIOS * 1000
        if usuario.has_perm("sacramentos.view_partida"):
            contexto["estadisticas"] = registros_anadidos(usuario)
        return contexto
