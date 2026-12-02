from django.contrib.auth.mixins import LoginRequiredMixin
from django.utils import timezone
from django.views.generic import TemplateView

from .enlaces import FUENTES, REFERENCIAS
from .oraciones import ORACIONES
from .servicios import obtener_lectura, obtener_santos


class InformacionView(LoginRequiredMixin, TemplateView):
    """Información importante y enlaces recomendados (la ve todo usuario con sesión)."""

    template_name = "liturgia/informacion.html"

    def get_context_data(self, **kwargs):
        hoy = timezone.localdate()
        lectura = obtener_lectura(hoy)
        santos = obtener_santos(hoy)
        destacado = (lectura or {}).get("santo") or (santos[0] if santos else "")
        evangelio = next(
            (x for x in (lectura or {}).get("lecturas", []) if x["es_evangelio"]), None
        )
        return super().get_context_data(
            hoy=hoy,
            lectura=lectura,
            evangelio=evangelio,
            santos=santos,
            destacado=destacado,
            otros=[s for s in santos if s != destacado],
            oraciones=ORACIONES,
            fuentes=FUENTES,
            referencias=REFERENCIAS,
            nav_activo="informacion",
            **kwargs,
        )
