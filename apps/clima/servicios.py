"""Clima actual desde Open-Meteo.com (gratuito, sin clave).

- Del servidor solo salen las coordenadas de la parroquia; nunca datos de una persona.
- La respuesta es JSON y se valida (tipos y rangos) antes de usarla.
- Se guarda en caché 30 minutos: una consulta por parroquia, no por visita.
- Si falla, el inicio sigue sin el cuadro del clima y no se reintenta por unos minutos.
"""

import json
import logging
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

MAX_BYTES = 50_000
CLAVE_FALLO = "clima:fallo"

# código WMO -> (texto de día, ícono de día, texto de noche, ícono de noche)
_ESTADOS = {
    0: ("Soleado", "bi-sun", "Despejado", "bi-moon-stars"),
    1: ("Poco nublado", "bi-sun", "Poco nublado", "bi-moon"),
    2: ("Parcialmente nublado", "bi-cloud-sun", "Parcialmente nublado", "bi-cloud-moon"),
    3: ("Nublado", "bi-clouds", "Nublado", "bi-clouds"),
    45: ("Neblina", "bi-cloud-fog2", "Neblina", "bi-cloud-fog2"),
    48: ("Neblina", "bi-cloud-fog2", "Neblina", "bi-cloud-fog2"),
    51: ("Llovizna", "bi-cloud-drizzle", "Llovizna", "bi-cloud-drizzle"),
    53: ("Llovizna", "bi-cloud-drizzle", "Llovizna", "bi-cloud-drizzle"),
    55: ("Llovizna", "bi-cloud-drizzle", "Llovizna", "bi-cloud-drizzle"),
    56: ("Llovizna helada", "bi-cloud-drizzle", "Llovizna helada", "bi-cloud-drizzle"),
    57: ("Llovizna helada", "bi-cloud-drizzle", "Llovizna helada", "bi-cloud-drizzle"),
    61: ("Lluvia ligera", "bi-cloud-rain", "Lluvia ligera", "bi-cloud-rain"),
    63: ("Lluvia", "bi-cloud-rain", "Lluvia", "bi-cloud-rain"),
    65: ("Lluvia fuerte", "bi-cloud-rain-heavy", "Lluvia fuerte", "bi-cloud-rain-heavy"),
    66: ("Lluvia helada", "bi-cloud-rain", "Lluvia helada", "bi-cloud-rain"),
    67: ("Lluvia helada", "bi-cloud-rain", "Lluvia helada", "bi-cloud-rain"),
    71: ("Nieve ligera", "bi-cloud-snow", "Nieve ligera", "bi-cloud-snow"),
    73: ("Nieve", "bi-cloud-snow", "Nieve", "bi-cloud-snow"),
    75: ("Nieve fuerte", "bi-cloud-snow", "Nieve fuerte", "bi-cloud-snow"),
    77: ("Nieve", "bi-cloud-snow", "Nieve", "bi-cloud-snow"),
    80: ("Chubascos", "bi-cloud-rain-heavy", "Chubascos", "bi-cloud-rain-heavy"),
    81: ("Chubascos", "bi-cloud-rain-heavy", "Chubascos", "bi-cloud-rain-heavy"),
    82: ("Chubascos fuertes", "bi-cloud-rain-heavy", "Chubascos fuertes", "bi-cloud-rain-heavy"),
    85: ("Chubascos de nieve", "bi-cloud-snow", "Chubascos de nieve", "bi-cloud-snow"),
    86: ("Chubascos de nieve", "bi-cloud-snow", "Chubascos de nieve", "bi-cloud-snow"),
    95: ("Tormenta eléctrica", "bi-cloud-lightning-rain", "Tormenta eléctrica", "bi-cloud-lightning-rain"),  # noqa: E501
    96: ("Tormenta con granizo", "bi-cloud-lightning-rain", "Tormenta con granizo", "bi-cloud-lightning-rain"),  # noqa: E501
    99: ("Tormenta con granizo", "bi-cloud-lightning-rain", "Tormenta con granizo", "bi-cloud-lightning-rain"),  # noqa: E501
}  # fmt: skip


class ClimaNoDisponible(Exception):
    """El proveedor no respondió o devolvió algo inutilizable."""


def _pedir(url):
    if not url.startswith("https://"):
        raise ClimaNoDisponible("la URL del proveedor debe ser https")
    peticion = urllib.request.Request(url, headers={"User-Agent": "Parroquiapp/0.1"})  # noqa: S310
    with urllib.request.urlopen(peticion, timeout=settings.CLIMA_TIMEOUT) as r:  # noqa: S310  # nosec B310
        datos = r.read(MAX_BYTES + 1)
    if len(datos) > MAX_BYTES:
        raise ClimaNoDisponible("respuesta demasiado grande")
    return datos


def _descargar(latitud, longitud):
    consulta = urllib.parse.urlencode(
        {
            "latitude": f"{float(latitud):.4f}",
            "longitude": f"{float(longitud):.4f}",
            "current": "temperature_2m,apparent_temperature,weather_code,is_day",
            "timezone": "America/Santiago",
        }
    )
    return _pedir(f"{settings.CLIMA_URL}?{consulta}")


def parsear(datos):
    """JSON del proveedor -> dict listo para mostrar. Lanza ClimaNoDisponible si es inválido."""
    try:
        actual = json.loads(datos)["current"]
        temperatura = float(actual["temperature_2m"])
        sensacion = float(actual.get("apparent_temperature", temperatura))
        codigo = int(actual["weather_code"])
        es_dia = bool(actual.get("is_day", 1))
    except (ValueError, KeyError, TypeError) as error:
        raise ClimaNoDisponible("respuesta inesperada") from error
    if not (-60 <= temperatura <= 60 and -80 <= sensacion <= 80):
        raise ClimaNoDisponible("temperatura fuera de rango")
    texto_d, icono_d, texto_n, icono_n = _ESTADOS.get(
        codigo, ("Sin datos", "bi-thermometer-half", "Sin datos", "bi-thermometer-half")
    )
    return {
        "temperatura": round(temperatura),
        "sensacion": round(sensacion),
        "estado": texto_d if es_dia else texto_n,
        "icono": icono_d if es_dia else icono_n,
        "es_dia": es_dia,
    }


def obtener_clima(latitud, longitud):
    """Clima actual en las coordenadas, o ``None`` si no está disponible."""
    if not settings.CLIMA_HABILITADO or latitud is None or longitud is None:
        return None
    clave = f"clima:{float(latitud):.2f}:{float(longitud):.2f}"
    guardado = cache.get(clave)
    if guardado:
        return guardado
    if cache.get(CLAVE_FALLO):
        return None
    try:
        clima = parsear(_descargar(latitud, longitud))
    except (OSError, urllib.error.URLError, ClimaNoDisponible):
        logger.warning("No se pudo obtener el clima")
        cache.set(CLAVE_FALLO, True, settings.CLIMA_REINTENTO)
        return None
    cache.set(clave, clima, settings.CLIMA_TTL)
    return clima


def geocodificar(comuna, pista_region=""):
    """(latitud, longitud, nombre) de una comuna de Chile, con Open-Meteo Geocoding."""
    consulta = urllib.parse.urlencode(
        {"name": comuna, "country_code": "CL", "count": 10, "language": "es", "format": "json"}
    )
    try:
        resultados = json.loads(_pedir(f"{settings.CLIMA_GEOCODIFICACION_URL}?{consulta}")).get(
            "results", []
        )
    except (OSError, urllib.error.URLError, ValueError, ClimaNoDisponible) as error:
        raise ClimaNoDisponible("no se pudo consultar el geocodificador") from error
    chilenos = [r for r in resultados if r.get("country_code") == "CL"]
    if pista_region:
        pista = pista_region.lower()
        preferidos = [r for r in chilenos if pista in (r.get("admin1") or "").lower()]
        chilenos = preferidos or chilenos
    if not chilenos:
        raise ClimaNoDisponible(f"no se encontró la comuna «{comuna}» en Chile")
    elegido = chilenos[0]
    return elegido["latitude"], elegido["longitude"], elegido.get("name", comuna)
