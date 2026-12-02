"""Información pública del día para la pantalla de ingreso (sin sesión, sin datos personales).

Solo reúne datos que ya son públicos: el clima de la comuna de la parroquia y la liturgia del día.
Ambos vienen de caché; no dependen de ninguna sesión ni de quién visita la página.
"""

from django.conf import settings
from django.utils import timezone

from apps.clima.servicios import obtener_clima
from apps.liturgia.servicios import obtener_lectura
from apps.territorial.models import Parroquia


def info_del_dia():
    """{"hoy", "clima", "liturgico", "santo", "evangelio"} o ``None`` si no hay nada que mostrar."""
    parroquia = Parroquia.objects.filter(
        codigo=settings.PARROQUIA_PUBLICA_CODIGO, activa=True
    ).first()
    clima = None
    if parroquia and parroquia.latitud is not None and parroquia.longitud is not None:
        datos = obtener_clima(parroquia.latitud, parroquia.longitud)
        if datos:
            clima = {**datos, "comuna": parroquia.comuna, "region": parroquia.region}
    lectura = obtener_lectura() or {}
    evangelio = next((x for x in lectura.get("lecturas", []) if x.get("es_evangelio")), None)
    if not (clima or lectura):
        return None
    return {
        "hoy": timezone.localdate(),
        "clima": clima,
        "liturgico": lectura.get("titulo_liturgico", ""),
        "santo": lectura.get("santo", ""),
        "evangelio": (evangelio or {}).get("cita") or (evangelio or {}).get("titulo", ""),
    }
