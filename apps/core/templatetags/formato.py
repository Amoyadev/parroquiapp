"""Filtros de presentación."""

from django import template

from apps.core.rut import formatear_rut, normalizar_rut

register = template.Library()


@register.filter
def rut(valor):
    """RUT con puntos y guion; guion largo si no consta."""
    if not valor:
        return "—"
    try:
        return formatear_rut(valor)
    except ValueError:
        return valor


@register.filter
def rut_parcial(valor):
    """RUT con el centro oculto, para pantallas que ve el público: 12.***.***-5."""
    if not valor:
        return "—"
    try:
        cuerpo, dv = normalizar_rut(valor).split("-")
    except ValueError:
        return "—"
    visibles = 2 if len(cuerpo) >= 8 else 1
    return f"{cuerpo[:visibles]}.***.***-{dv}"
