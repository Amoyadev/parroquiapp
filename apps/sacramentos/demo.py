"""Utilidades compartidas por los comandos que cargan datos de demostración."""

import random
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.cuentas.models import Usuario
from apps.territorial.models import Parroquia

from .models import Libro, Partida, Persona


@transaction.atomic
def borrar_datos_demo():
    """Borra SOLO lo marcado ``es_demo`` (partidas, libros, personas, usuarios, parroquias).

    Las parroquias de datos iniciales (p. ej. SAS) y la auditoría no se tocan.
    """
    resumen = {}
    # Orden: primero lo que referencia (partidas y sus hijos), luego lo referenciado.
    for nombre, qs in (
        ("partidas", Partida.objects.filter(es_demo=True)),
        ("libros", Libro.objects.filter(es_demo=True)),
        ("personas", Persona.objects.filter(es_demo=True)),
        ("usuarios", Usuario.objects.filter(es_demo=True)),
        ("parroquias", Parroquia.objects.filter(es_demo=True)),
    ):
        resumen[nombre] = qs.count()
        qs.delete()
    return resumen


def dispersar_fechas_demo(semilla=2024, dias=330):
    """Reparte la fecha de ingreso (``creado_en``) de las partidas sintéticas en el último año.

    Sin esto, una demo recién cargada tendría todos los registros "añadidos hoy" y los gráficos
    por mes y por semana no mostrarían nada. Los datos con texto transcrito (cargados desde una
    planilla real) conservan su fecha de ingreso verdadera.
    """
    rng = random.Random(semilla)  # noqa: S311  # nosec B311
    ahora = timezone.now()
    partidas = list(Partida.objects.filter(es_demo=True, texto_transcrito=""))
    for partida in partidas:
        atras = int(rng.triangular(0, dias, 0))  # más registros recientes que antiguos
        partida.creado_en = ahora - timedelta(
            days=atras, hours=rng.randint(0, 23), minutes=rng.randint(0, 59)
        )
    Partida.objects.bulk_update(partidas, ["creado_en"])
    return len(partidas)
