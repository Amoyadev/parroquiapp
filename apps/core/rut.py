"""Validación y normalización de RUT chileno (módulo 11)."""

import re

from django.core.exceptions import ValidationError

_PATRON = re.compile(r"^(\d{7,8})([0-9K])$")


def limpiar_rut(rut):
    """Quita puntos, guion y espacios; deja mayúsculas. No valida."""
    return re.sub(r"[.\-\s]", "", str(rut or "")).upper()


def calcular_dv(numero):
    """Dígito verificador (str) para el cuerpo numérico del RUT."""
    suma, factor = 0, 2
    for digito in reversed(str(int(numero))):
        suma += int(digito) * factor
        factor = 2 if factor == 7 else factor + 1
    resto = 11 - (suma % 11)
    return {11: "0", 10: "K"}.get(resto, str(resto))


def validar_rut(rut):
    """True si el RUT tiene formato correcto y dígito verificador válido."""
    coincidencia = _PATRON.match(limpiar_rut(rut))
    if not coincidencia:
        return False
    cuerpo, dv = coincidencia.groups()
    return calcular_dv(cuerpo) == dv


def normalizar_rut(rut):
    """Forma canónica "12345678-K". Lanza ValueError si no es válido."""
    if not validar_rut(rut):
        raise ValueError("RUT inválido")
    limpio = limpiar_rut(rut)
    return f"{limpio[:-1]}-{limpio[-1]}"


def formatear_rut(rut):
    """Forma de presentación "12.345.678-K"."""
    cuerpo, dv = normalizar_rut(rut).split("-")
    return f"{int(cuerpo):,}".replace(",", ".") + f"-{dv}"


def validador_rut(valor):
    """Validador para campos de modelo/formulario."""
    if not validar_rut(valor):
        raise ValidationError("RUT inválido: revise el número y el dígito verificador.")
