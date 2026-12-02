from django.contrib.auth.models import AbstractUser
from django.db import models

from apps.core.models import MarcaDemo, ModeloBase


class Usuario(ModeloBase, MarcaDemo, AbstractUser):
    """Usuario personalizado desde el primer commit (spec §2, §4.2)."""

    rut = models.CharField(max_length=12, unique=True, null=True, blank=True)
    parroquias = models.ManyToManyField(
        "territorial.Parroquia", blank=True, related_name="usuarios"
    )
    debe_cambiar_clave = models.BooleanField(default=False)

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"

    @property
    def nombre_visible(self):
        """Nombre y apellido, o el usuario si no los tiene (para mostrar en pantalla)."""
        return self.get_full_name() or self.username
