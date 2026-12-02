"""Carga datos sintéticos de demostración (spec §7). Nunca datos reales."""

import os
import random
from datetime import date, timedelta

from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.core.rut import calcular_dv
from apps.cuentas.models import Usuario
from apps.sacramentos.demo import borrar_datos_demo, dispersar_fechas_demo
from apps.sacramentos.models import (
    Libro,
    NotaMarginal,
    Participante,
    Partida,
    PartidaBautismo,
    PartidaConfirmacion,
    PartidaMatrimonio,
    Persona,
)
from apps.territorial.models import Diocesis, Parroquia

NOMBRES_M = [
    "Juan",
    "José",
    "Luis",
    "Carlos",
    "Jorge",
    "Manuel",
    "Pedro",
    "Miguel",
    "Francisco",
    "Antonio",
    "Héctor",
    "Sergio",
    "Patricio",
    "Ricardo",
    "Mario",
    "Hugo",
    "Óscar",
    "Rodrigo",
    "Cristián",
    "Andrés",
    "Felipe",
    "Claudio",
    "Marcelo",
    "Víctor",
]
NOMBRES_F = [
    "María",
    "Ana",
    "Rosa",
    "Carmen",
    "Juana",
    "Teresa",
    "Margarita",
    "Elena",
    "Luz",
    "Patricia",
    "Sofía",
    "Gloria",
    "Marta",
    "Lucía",
    "Isabel",
    "Paola",
    "Verónica",
    "Claudia",
    "Andrea",
    "Carolina",
    "Daniela",
    "Francisca",
    "Camila",
    "Javiera",
]
SEGUNDOS = [
    "Antonio",
    "Eduardo",
    "Alberto",
    "del Carmen",
    "de Jesús",
    "Ignacio",
    "Esteban",
    "Alejandra",
    "Beatriz",
    "Cristina",
    "Elisa",
    "Inés",
]
APELLIDOS = [
    "González",
    "Muñoz",
    "Rojas",
    "Díaz",
    "Pérez",
    "Soto",
    "Contreras",
    "Silva",
    "Martínez",
    "Sepúlveda",
    "Morales",
    "Rodríguez",
    "López",
    "Fuentes",
    "Hernández",
    "Torres",
    "Araya",
    "Flores",
    "Espinoza",
    "Valenzuela",
    "Castillo",
    "Tapia",
    "Reyes",
    "Gutiérrez",
    "Castro",
    "Pizarro",
    "Álvarez",
    "Vásquez",
    "Sánchez",
    "Fernández",
    "Ramírez",
    "Carrasco",
    "Gómez",
    "Cortés",
    "Herrera",
    "Núñez",
    "Jara",
    "Vergara",
]
MINISTROS = [
    "Pbro. Luis Araya",
    "Pbro. Manuel Vega",
    "Pbro. Juan Morales",
    "Pbro. Tomás Ibáñez",
    "Pbro. Rafael Soler",
    "Pbro. Ignacio Ferrer",
]
OBISPOS = ["Mons. Alberto Cruz", "Mons. Eduardo Prieto", "Mons. Hernán Salas"]
FIN_DEMO = date(2024, 12, 31)

PARROQUIAS_FICTICIAS = [
    ("DEMO1", "Parroquia Santa Clara de Asís (ficticia)", "Comuna Ficticia Uno"),
    ("DEMO2", "Parroquia San Isidro Labrador (ficticia)", "Comuna Ficticia Dos"),
]


class Command(BaseCommand):
    help = "Genera datos sintéticos de demostración (diócesis, parroquias, usuarios y partidas)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--partidas",
            type=int,
            default=1500,
            help="Cantidad de bautizos a generar (por defecto 1500).",
        )
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Borra los datos demo (solo los marcados) y regenera.",
        )
        parser.add_argument("--semilla", type=int, default=2024, help="Semilla aleatoria.")

    def handle(self, *args, partidas, reset, semilla, **opciones):
        clave = os.environ.get("DEMO_PASSWORD", "")
        if len(clave) < 12:
            raise CommandError("Defina DEMO_PASSWORD (mínimo 12 caracteres) en el entorno / .env.")

        with transaction.atomic():
            if reset:
                self.stdout.write(f"Datos demo eliminados: {borrar_datos_demo()}")
            elif Partida.objects.filter(es_demo=True).exists():
                self.stdout.write(
                    self.style.WARNING("Ya existen datos demo; use --reset para regenerarlos.")
                )
                return
            self.rng = random.Random(semilla)  # noqa: S311  # nosec B311
            self._libros, self._contadores = {}, {}
            parroquias = self._parroquias()
            self._usuarios(parroquias, clave)
            totales = self._generar(parroquias, partidas)
            dispersar_fechas_demo(semilla)
        self.stdout.write(
            self.style.SUCCESS(
                "Datos demo generados: " + ", ".join(f"{k}={v}" for k, v in totales.items())
            )
        )

    # --- estructura ------------------------------------------------------------
    def _parroquias(self):
        sas = Parroquia.objects.get(codigo="SAS")
        resultado = [sas]
        diocesis = Diocesis.objects.get(codigo="DIO-01")
        for codigo, nombre, comuna in PARROQUIAS_FICTICIAS:
            parroquia, _ = Parroquia.objects.get_or_create(
                codigo=codigo,
                defaults={
                    "diocesis": diocesis,
                    "nombre": nombre,
                    "comuna": comuna,
                    "es_demo": True,
                },
            )
            resultado.append(parroquia)
        return resultado

    def _usuarios(self, parroquias, clave):
        sas, otra, _ = parroquias
        definiciones = [
            ("parroco_sas", "Párroco", [sas], "Pbro. Demo", "Párroco", False),
            ("secretaria_sas", "Secretaría", [sas], "María", "Secretaria", False),
            ("digitador_sas", "Digitador", [sas], "Diego", "Digitador", False),
            ("secretaria_otra", "Secretaría", [otra], "Olga", "Otra Parroquia", False),
            ("admin", "Administrador del sistema", [], "Administrador", "del Sistema", True),
        ]
        for username, grupo, lista, nombre, apellido, staff in definiciones:
            usuario, _ = Usuario.objects.get_or_create(
                username=username,
                defaults={
                    "first_name": nombre,
                    "last_name": apellido,
                    "is_staff": staff,
                    "es_demo": True,
                },
            )
            usuario.set_password(clave)
            usuario.save()
            usuario.groups.set([Group.objects.get(name=grupo)])
            usuario.parroquias.set(lista)

    # --- generación ----------------------------------------------------------------
    def _rut(self, anio_nacimiento):
        """RUT con dígito verificador válido, en el rango aproximado de la época."""
        tramos = [(1940, 3.0), (1960, 6.0), (1980, 10.0), (2000, 20.0), (2020, 27.0)]
        base = tramos[-1][1]
        for (a0, v0), (a1, v1) in zip(tramos, tramos[1:], strict=False):
            if a0 <= anio_nacimiento <= a1:
                base = v0 + (v1 - v0) * (anio_nacimiento - a0) / (a1 - a0)
                break
        numero = int(base * 1_000_000 * self.rng.uniform(0.9, 1.1))
        return f"{numero}-{calcular_dv(numero)}"

    def _persona(self, sexo, anio, apellidos=None):
        r = self.rng
        nombres = r.choice(NOMBRES_F if sexo == "F" else NOMBRES_M)
        if r.random() < 0.6:
            nombres += " " + r.choice(SEGUNDOS)
        paterno, materno = apellidos or (r.choice(APELLIDOS), r.choice(APELLIDOS))
        # ~40 % sin RUT: más frecuente en registros antiguos.
        prob_rut = 0.2 if anio < 1960 else 0.6 if anio < 1975 else 0.8
        rut = self._rut(anio) if r.random() < prob_rut else None
        return Persona.objects.create(
            nombres=nombres,
            apellido_paterno=paterno,
            apellido_materno=materno,
            rut=rut,
            sexo=sexo,
            es_demo=True,
        )

    def _libro(self, parroquia, tipo, fecha):
        decada = fecha.year // 10 * 10
        clave = (parroquia.pk, tipo, decada)
        if clave not in self._libros:
            # Libro 1 queda reservado para el libro histórico (1929-1930) del importador.
            libro, _ = Libro.objects.get_or_create(
                parroquia=parroquia,
                tipo_sacramento=tipo,
                numero=(decada - 1940) // 10 + 2,
                defaults={"anio_inicio": decada, "anio_fin": decada + 9, "es_demo": True},
            )
            self._libros[clave] = libro
            self._contadores[libro.pk] = 0
        return self._libros[clave]

    def _partida(self, clase, parroquia, fecha, persona, **extra):
        libro = self._libro(parroquia, clase.TIPO, fecha)
        self._contadores[libro.pk] += 1
        numero = self._contadores[libro.pk]
        estado = Partida.Estado.VALIDADA if self.rng.random() < 0.92 else Partida.Estado.BORRADOR
        return clase.objects.create(
            libro=libro,
            numero_partida=numero,
            fecha_sacramento=fecha,
            persona=persona,
            folio=None if self.rng.random() < 0.1 else str((numero + 1) // 2),
            ministro=self.rng.choice(MINISTROS),
            estado=estado,
            es_demo=True,
            **extra,
        )

    def _participantes(self, partida, pares):
        for rol, nombre in pares:
            Participante.objects.create(partida=partida, rol=rol, nombre_texto=nombre)

    def _generar(self, parroquias, cantidad):
        r = self.rng
        pesos = [0.6, 0.25, 0.15]
        planes = []
        for _ in range(cantidad):
            anio = r.randint(1940, 2024)
            fecha = date(anio, 1, 1) + timedelta(days=r.randint(0, 364))
            planes.append((min(fecha, FIN_DEMO), r.choices(parroquias, pesos)[0]))
        planes.sort(key=lambda p: p[0])  # numeración correlativa cronológica

        confirmaciones, matrimonios, bautismos = [], [], 0
        for fecha, parroquia in planes:
            sexo = r.choice("MF")
            persona = self._persona(sexo, fecha.year)
            nombre_padre = f"{r.choice(NOMBRES_M)} {persona.apellido_paterno} {r.choice(APELLIDOS)}"
            nombre_madre = f"{r.choice(NOMBRES_F)} {persona.apellido_materno} {r.choice(APELLIDOS)}"
            nacimiento = fecha - timedelta(days=r.randint(5, 90))
            persona.fecha_nacimiento, persona.lugar_nacimiento = nacimiento, "Santiago"
            persona.save()
            bautismo = self._partida(
                PartidaBautismo,
                parroquia,
                fecha,
                persona,
                fecha_nacimiento=nacimiento,
                lugar_nacimiento="Santiago",
                nombre_padre=nombre_padre,
                nombre_madre=nombre_madre,
            )
            self._participantes(
                bautismo,
                [
                    ("PADRE", nombre_padre),
                    ("MADRE", nombre_madre),
                    (
                        "PADRINO",
                        f"{r.choice(NOMBRES_M)} {r.choice(APELLIDOS)} {r.choice(APELLIDOS)}",
                    ),
                    (
                        "MADRINA",
                        f"{r.choice(NOMBRES_F)} {r.choice(APELLIDOS)} {r.choice(APELLIDOS)}",
                    ),
                ],
            )
            bautismos += 1
            if r.random() < 0.60:
                f = fecha + timedelta(days=int(365.25 * r.randint(8, 16)) + r.randint(0, 300))
                if f <= FIN_DEMO:
                    confirmaciones.append((f, parroquia, persona, bautismo))
            if r.random() < 0.35:
                f = nacimiento + timedelta(days=int(365.25 * r.randint(20, 40)) + r.randint(0, 300))
                if f <= FIN_DEMO:
                    matrimonios.append((f, parroquia, persona, bautismo))

        for fecha, parroquia, persona, bautismo in sorted(confirmaciones, key=lambda x: x[0]):
            conf = self._partida(
                PartidaConfirmacion,
                parroquia,
                fecha,
                persona,
                obispo=r.choice(OBISPOS),
                parroquia_bautismo_declarada=parroquia.nombre,
            )
            self._participantes(
                conf,
                [
                    (
                        "PADRINO" if persona.sexo == "M" else "MADRINA",
                        f"{r.choice(NOMBRES_M if persona.sexo == 'M' else NOMBRES_F)} "
                        f"{r.choice(APELLIDOS)} {r.choice(APELLIDOS)}",
                    )
                ],
            )
            NotaMarginal.objects.create(
                partida=bautismo,
                fecha=fecha,
                tipo=NotaMarginal.Tipo.CONFIRMACION,
                texto="Confirmado/a en esta parroquia.",
                partida_relacionada=conf,
            )
            NotaMarginal.objects.create(
                partida=conf,
                fecha=fecha,
                tipo=NotaMarginal.Tipo.OTRA,
                texto="Bautizado/a en esta parroquia (ver partida de bautismo).",
                partida_relacionada=bautismo,
            )

        for fecha, parroquia, persona, bautismo in sorted(matrimonios, key=lambda x: x[0]):
            sexo_c = "F" if persona.sexo == "M" else "M"
            conyuge = self._persona(sexo_c, fecha.year - r.randint(20, 35))
            mat = self._partida(
                PartidaMatrimonio,
                parroquia,
                fecha,
                persona,
                contrayente_1=persona,
                contrayente_2=conyuge,
            )
            self._participantes(
                mat,
                [
                    (
                        "TESTIGO",
                        f"{r.choice(NOMBRES_M)} {r.choice(APELLIDOS)} {r.choice(APELLIDOS)}",
                    ),
                    (
                        "TESTIGO",
                        f"{r.choice(NOMBRES_F)} {r.choice(APELLIDOS)} {r.choice(APELLIDOS)}",
                    ),
                ],
            )
            NotaMarginal.objects.create(
                partida=bautismo,
                fecha=fecha,
                tipo=NotaMarginal.Tipo.MATRIMONIO,
                texto="Contrajo matrimonio en esta parroquia.",
                partida_relacionada=mat,
            )

        return {
            "bautizos": bautismos,
            "confirmaciones": len(confirmaciones),
            "matrimonios": len(matrimonios),
            "personas": Persona.objects.filter(es_demo=True).count(),
        }
