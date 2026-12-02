from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.db import transaction
from django.http import HttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.generic import TemplateView


@require_GET
@never_cache
@transaction.non_atomic_requests
def health(request):
    """Comprobación de vida: sin datos y sin autenticación."""
    return HttpResponse("ok", content_type="text/plain")


class InicioView(LoginRequiredMixin, TemplateView):
    template_name = "core/inicio.html"


class ProximamenteView(LoginRequiredMixin, PermissionRequiredMixin, TemplateView):
    """Destino provisional de los ítems de la navbar (Sprint 3 los reemplaza)."""

    template_name = "core/proximamente.html"
    permission_required = "sacramentos.view_partida"
    sacramento = ""

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["sacramento"] = self.sacramento
        return contexto
