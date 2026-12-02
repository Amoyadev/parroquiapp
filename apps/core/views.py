from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.db import transaction
from django.http import HttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from django.views.generic import TemplateView

from apps.sacramentos.models import Partida, TipoSacramento


@require_GET
@never_cache
@transaction.non_atomic_requests
def health(request):
    """Comprobación de vida: sin datos y sin autenticación."""
    return HttpResponse("ok", content_type="text/plain")


class InicioView(LoginRequiredMixin, TemplateView):
    template_name = "core/inicio.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        usuario = self.request.user
        if usuario.has_perm("sacramentos.view_partida"):
            # Conteo siempre acotado al alcance del usuario; las anuladas no cuentan.
            base = Partida.objects.visibles_para(usuario).exclude(estado=Partida.Estado.ANULADA)
            contexto["conteos"] = [
                ("Bautizos", base.filter(tipo_sacramento=TipoSacramento.BAUTISMO).count()),
                (
                    "Confirmaciones",
                    base.filter(tipo_sacramento=TipoSacramento.CONFIRMACION).count(),
                ),
                ("Matrimonios", base.filter(tipo_sacramento=TipoSacramento.MATRIMONIO).count()),
            ]
        return contexto


class ProximamenteView(LoginRequiredMixin, PermissionRequiredMixin, TemplateView):
    """Destino provisional de los ítems de la navbar (Sprint 3 los reemplaza)."""

    template_name = "core/proximamente.html"
    permission_required = "sacramentos.view_partida"
    sacramento = ""

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["sacramento"] = self.sacramento
        return contexto
