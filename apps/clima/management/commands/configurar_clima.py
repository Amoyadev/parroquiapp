from django.core.management.base import BaseCommand, CommandError

from apps.clima.servicios import ClimaNoDisponible, geocodificar
from apps.territorial.models import Parroquia


class Command(BaseCommand):
    help = (
        "Fija la comuna, la región y las coordenadas de una parroquia (para el clima del inicio)."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--parroquia", required=True, help="Código de la parroquia, p. ej. SAS."
        )
        parser.add_argument("--comuna", required=True)
        parser.add_argument(
            "--region", required=True, help="Texto a mostrar, p. ej. «Región Metropolitana»."
        )
        parser.add_argument(
            "--pista", default="", help="Parte del nombre de la región para desambiguar."
        )

    def handle(self, *args, parroquia, comuna, region, pista, **opciones):
        try:
            objeto = Parroquia.objects.get(codigo=parroquia)
        except Parroquia.DoesNotExist as error:
            raise CommandError(f"No existe la parroquia «{parroquia}».") from error
        try:
            latitud, longitud, nombre = geocodificar(
                comuna, pista or region.replace("Región", "").strip()
            )
        except ClimaNoDisponible as error:
            raise CommandError(str(error)) from error
        objeto.comuna, objeto.region = comuna, region
        objeto.latitud, objeto.longitud = round(latitud, 6), round(longitud, 6)
        objeto.save(update_fields=["comuna", "region", "latitud", "longitud", "actualizado_en"])
        self.stdout.write(
            self.style.SUCCESS(
                f"{objeto.nombre}: {comuna} - {region} ({objeto.latitud}, {objeto.longitud})"
            )
        )
