"""Normalización de texto para búsquedas (sin tildes, minúsculas)."""

import re
import unicodedata


def normalizar_nombre(texto):
    """Minúsculas, sin tildes ni signos diacríticos y con espacios colapsados."""
    descompuesto = unicodedata.normalize("NFKD", str(texto or ""))
    sin_tildes = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sin_tildes).strip().lower()


_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def limpiar_texto(texto):
    """Quita caracteres de control y normaliza los espacios (entrada de usuarios y planillas)."""
    return " ".join(_CONTROL.sub("", "" if texto is None else str(texto)).split())
