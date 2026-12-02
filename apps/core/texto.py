"""Normalización de texto para búsquedas (sin tildes, minúsculas)."""

import re
import unicodedata


def normalizar_nombre(texto):
    """Minúsculas, sin tildes ni signos diacríticos y con espacios colapsados."""
    descompuesto = unicodedata.normalize("NFKD", str(texto or ""))
    sin_tildes = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sin_tildes).strip().lower()
