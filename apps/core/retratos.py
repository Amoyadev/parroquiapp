"""Retratos de San Alberto del inicio: ocho imágenes, se muestran dos a la vez y rotan."""

import secrets

from django.templatetags.static import static

ARCHIVOS = tuple(f"img/parroquia/retratos/retrato-{n}.webp" for n in range(1, 9))
CANTIDAD_VISIBLE = 2
SEGUNDOS_ENTRE_CAMBIOS = 180  # cada 3 minutos


def todos():
    return [static(a) for a in ARCHIVOS]


def elegir(cantidad=CANTIDAD_VISIBLE):
    """Dos retratos distintos al azar (con aleatoriedad del sistema operativo)."""
    return secrets.SystemRandom().sample(todos(), cantidad)
