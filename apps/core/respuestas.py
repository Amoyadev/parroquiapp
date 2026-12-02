"""Respuestas de error devueltas (no lanzadas) para que la auditoría se confirme.

Con ``ATOMIC_REQUESTS`` una excepción (Http404, PermissionDenied) revierte la
transacción de la petición y se perdería el evento de auditoría. Devolver la
respuesta mantiene la transacción y deja constancia.
"""

from django.shortcuts import render


def no_encontrada(request):
    return render(request, "errores/404.html", status=404)


def prohibida(request):
    return render(request, "errores/403.html", status=403)
