from django.db import models

from apps.core.models import MarcaDemo, ModeloBase


class Diocesis(ModeloBase):
    nombre = models.CharField(max_length=150)
    codigo = models.CharField(max_length=20, unique=True)

    class Meta:
        verbose_name = "diócesis"
        verbose_name_plural = "diócesis"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Parroquia(ModeloBase, MarcaDemo):
    diocesis = models.ForeignKey(Diocesis, on_delete=models.PROTECT, related_name="parroquias")
    nombre = models.CharField(max_length=150)
    codigo = models.CharField(max_length=10, unique=True)
    comuna = models.CharField(max_length=100, blank=True)
    region = models.CharField(max_length=100, blank=True)
    # Ubicación de la parroquia (para el clima del inicio); se fija con `configurar_clima`.
    latitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitud = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    direccion = models.CharField(max_length=200, blank=True)
    parroco_actual = models.CharField(max_length=150, blank=True)
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = "parroquia"
        verbose_name_plural = "parroquias"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre
