from django.core.management.base import BaseCommand

from apps.sacramentos.demo import dispersar_fechas_demo


class Command(BaseCommand):
    help = (
        "Reparte la fecha de ingreso de las partidas demo en el último año (gráficos del inicio)."
    )

    def add_arguments(self, parser):
        parser.add_argument("--semilla", type=int, default=2024)

    def handle(self, *args, semilla, **opciones):
        n = dispersar_fechas_demo(semilla)
        self.stdout.write(self.style.SUCCESS(f"Fechas de ingreso repartidas en {n} partidas demo."))
