"""Alcance por parroquia: regla única de visibilidad (spec §3, A01)."""

from django.db import models


class ParroquiaScopedQuerySet(models.QuerySet):
    def visibles_para(self, usuario):
        """Partidas de los libros de las parroquias asignadas al usuario."""
        if not getattr(usuario, "is_authenticated", False):
            return self.none()
        return self.filter(libro__parroquia__in=usuario.parroquias.all())
