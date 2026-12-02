from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.sacramentos.models import CargaMasiva


class Command(BaseCommand):
    help = "Descarta las cargas masivas que nadie confirmó (borra las filas guardadas)."

    def add_arguments(self, parser):
        parser.add_argument("--horas", type=int, default=24)

    def handle(self, *args, horas, **opciones):
        limite = timezone.now() - timedelta(hours=horas)
        n = CargaMasiva.objects.filter(
            estado=CargaMasiva.Estado.PREVISUALIZADA, creado_en__lt=limite
        ).update(estado=CargaMasiva.Estado.CANCELADA, filas=[])
        self.stdout.write(self.style.SUCCESS(f"Cargas pendientes descartadas: {n}"))
