from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.liturgia.servicios import obtener_lectura


class Command(BaseCommand):
    help = (
        "Descarga y guarda la lectura del día (útil para precargarla antes de la primera visita)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--fecha", help="AAAA-MM-DD (el proveedor admite hasta 30 días a futuro)."
        )

    def handle(self, *args, fecha, **opciones):
        try:
            dia = date.fromisoformat(fecha) if fecha else timezone.localdate()
        except ValueError as error:
            raise CommandError("Fecha inválida; use AAAA-MM-DD.") from error
        lectura = obtener_lectura(dia)
        if lectura is None:
            raise CommandError(
                "No se pudo obtener la lectura (¿sin conexión o fecha fuera de rango?)."
            )
        self.stdout.write(self.style.SUCCESS(f"{dia}: {lectura['titulo_liturgico']}"))
