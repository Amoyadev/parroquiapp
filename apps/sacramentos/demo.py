"""Utilidades compartidas por los comandos que cargan datos de demostración."""

from django.db import transaction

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
