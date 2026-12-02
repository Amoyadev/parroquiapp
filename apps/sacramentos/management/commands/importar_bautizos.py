"""Importa partidas de bautismo desde un TSV de transcripción."""

from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.sacramentos.importacion import importar_filas, parsear_texto
from apps.territorial.models import Parroquia


class Command(BaseCommand):
    help = (
        "Importa bautizos desde un TSV (N.º, Fecha, Bautizado, Padres, Padrinos, Sacerdote). "
        "Idempotente; las partidas quedan en BORRADOR y marcadas como datos demo."
    )

    def add_arguments(self, parser):
        parser.add_argument("ruta", help="Archivo .tsv (UTF-8).")
        parser.add_argument(
            "--parroquia", required=True, help="Código de la parroquia (p. ej. SAS)."
        )
        parser.add_argument("--libro", required=True, type=int, help="Número de libro.")
        parser.add_argument("--dry-run", action="store_true", help="Valida y reporta sin escribir.")

    def handle(self, *args, ruta, parroquia, libro, dry_run, **opciones):
        archivo = Path(ruta)
        if not archivo.is_file():
            raise CommandError(f"No existe el archivo: {archivo}")
        try:
            destino = Parroquia.objects.get(codigo=parroquia)
        except Parroquia.DoesNotExist:
            raise CommandError(f"No existe la parroquia con código '{parroquia}'.") from None

        filas, errores = parsear_texto(archivo.read_text(encoding="utf-8-sig"))
        if errores:
            self.stderr.write(self.style.ERROR("Filas con error (no se importó nada):"))
            for linea, motivo in errores:
                self.stderr.write(f"  línea {linea}: {motivo}")
            raise CommandError(f"{len(errores)} fila(s) con error; corrija el archivo.")

        r = importar_filas(filas, destino, libro, dry_run=dry_run)
        modo = "SIMULACIÓN (no se escribió nada)" if dry_run else "IMPORTACIÓN"
        self.stdout.write(self.style.MIGRATE_HEADING(f"{modo} — {destino.codigo}, libro {libro}"))
        self.stdout.write(f"  Filas leídas:            {r.leidas}")
        self.stdout.write(f"  Partidas a crear/creadas: {r.nuevas}")
        self.stdout.write(f"  Con advertencias:        {r.con_advertencias}")
        self.stdout.write(f"  Omitidas (ya existían):  {r.omitidas}")
        self.stdout.write(f"  Participantes:           {r.participantes}")
        if r.libro_creado:
            self.stdout.write("  El libro no existía: " + ("se crearía." if dry_run else "creado."))
        for linea, numero, motivo in r.advertencias:
            self.stdout.write(
                self.style.WARNING(f"  Advertencia: línea {linea} (N.º {numero}): {motivo}")
            )
        if not dry_run:
            self.stdout.write(self.style.SUCCESS("Estado de las partidas importadas: BORRADOR."))
