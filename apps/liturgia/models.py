from django.db import models


class LecturaDia(models.Model):
    """Copia local de la lectura de un día: se pide al proveedor una sola vez por fecha."""

    fecha = models.DateField(unique=True)
    datos = models.JSONField()
    santos = models.JSONField(null=True, blank=True)  # nombres; se pide aparte de la lectura
    obtenido_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "lectura del día"
        verbose_name_plural = "lecturas del día"
        ordering = ["-fecha"]

    def __str__(self):
        return f"Lectura {self.fecha:%d-%m-%Y}"
