"""Filtros de presentación."""

from django import template

from apps.core.rut import formatear_rut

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
