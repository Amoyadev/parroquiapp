"""Miniaturas de San Alberto del inicio: seis imágenes, se muestran dos a la vez y rotan.

El retrato principal (fijo) es aparte y su pintura no forma parte de la rotación.
"""

import secrets

from django.templatetags.static import static

# Los números 2 y 8 se retiraron: es la misma pintura que el retrato principal (el 8, a pedido del titular).
ARCHIVOS = tuple(f"img/parroquia/retratos/retrato-{n}.webp" for n in (1, 3, 4, 5, 6, 7))
CANTIDAD_VISIBLE = 2
SEGUNDOS_ENTRE_CAMBIOS = 180  # cada 3 minutos


def todos():
    return [static(a) for a in ARCHIVOS]


def elegir(cantidad=CANTIDAD_VISIBLE):
    """Dos retratos distintos al azar (con aleatoriedad del sistema operativo)."""
    return secrets.SystemRandom().sample(todos(), cantidad)
