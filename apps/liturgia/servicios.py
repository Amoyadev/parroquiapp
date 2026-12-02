"""Lectura del día desde el feed público de Evangelizo.org.

- La URL es fija (HTTPS) y solo varía la fecha: ningún dato del usuario sale del servidor.
- El XML se interpreta con ``defusedxml`` (el contenido es de un tercero).
- Todo texto se reduce a texto plano; las plantillas lo escapan (nunca ``|safe``).
- Se guarda una copia por fecha: el proveedor se consulta una vez al día, no por visita.
- Si falla, el inicio sigue funcionando sin la lectura y no se reintenta por unos minutos.
"""

import html
import logging
import re
import urllib.error
import urllib.request

from defusedxml import ElementTree as ET  # noqa: N817
from defusedxml.common import DefusedXmlException
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from django.utils.html import strip_tags

from .models import LecturaDia

logger = logging.getLogger(__name__)

MAX_BYTES = 300_000
CLAVE_FALLO = "liturgia:fallo"
# Orden de presentación y etiqueta de respaldo si el proveedor no trae título.
LECTURAS = (
    ("reading_text1", "Primera lectura"),
    ("reading_text2", "Salmo"),
    ("reading_text3", "Segunda lectura"),
    ("reading_gospel", "Evangelio"),
)


class FeedNoDisponible(Exception):
    """El proveedor no respondió o devolvió algo inutilizable."""


def _descargar(fecha, tipo="xml"):
    url = f"{settings.LITURGIA_URL}?date={fecha:%Y%m%d}&lang=SP&type={tipo}"
    if not url.startswith("https://"):
        raise FeedNoDisponible("la URL del proveedor debe ser https")
    peticion = urllib.request.Request(url, headers={"User-Agent": "Parroquiapp/0.1"})  # noqa: S310
    with urllib.request.urlopen(peticion, timeout=settings.LITURGIA_TIMEOUT) as r:  # noqa: S310  # nosec B310
        datos = r.read(MAX_BYTES + 1)
    if len(datos) > MAX_BYTES:
        raise FeedNoDisponible("respuesta demasiado grande")
    return datos


def limpiar(texto):
    """HTML del proveedor -> texto plano con saltos de línea."""
    t = re.sub(r"<br\s*/?>", "\n", texto or "", flags=re.IGNORECASE)
    t = html.unescape(strip_tags(t))
    t = re.sub(r"[ \t ]+", " ", t)
    t = re.sub(r" ?\n ?", "\n", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def _extracto(texto, maximo=230):
    """Primeras frases del texto, cortadas en un punto (para mostrarlo destacado)."""
    plano = " ".join(texto.split())
    if len(plano) <= maximo:
        return plano
    corte = plano.rfind(". ", 0, maximo)
    return plano[: corte + 1] if corte > 60 else plano[:maximo].rstrip() + "…"


def parsear(xml):
    """XML del proveedor -> dict serializable. Lanza FeedNoDisponible si no hay lecturas."""
    nodo = ET.fromstring(xml).find("evangelizo")
    if nodo is None:
        raise FeedNoDisponible("estructura inesperada")

    def campo(nombre):
        elemento = nodo.find(nombre)
        return limpiar(elemento.text) if elemento is not None else ""

    lecturas = []
    for clave, etiqueta in LECTURAS:
        texto = campo(clave)
        if not texto:
            continue
        lecturas.append(
            {
                "etiqueta": etiqueta,
                "titulo": campo(f"{clave}_lt") or etiqueta,
                "cita": campo(f"{clave}_st"),
                "texto": texto,
                "es_evangelio": clave == "reading_gospel",
                "extracto": _extracto(texto) if clave == "reading_gospel" else "",
            }
        )
    if not lecturas:
        raise FeedNoDisponible("sin lecturas")
    return {
        # El proveedor escribe "litugic_t" (sic) en el XML.
        "titulo_liturgico": campo("litugic_t") or campo("liturgic_t"),
        "santo": campo("saint"),
        "lecturas": lecturas,
        "reflexion": {
            "titulo": campo("comment_t"),
            "autor": campo("comment_a"),
            "fuente": campo("comment_s"),
            "texto": campo("comment"),
        },
    }


_NOMBRE_SANTO = re.compile(r">([^<>]{2,160})</a>")


def parsear_santos(html_bruto):
    """HTML con un enlace por santo -> lista de nombres en texto plano, sin repetidos."""
    texto = (
        html_bruto.decode("utf-8", errors="replace")
        if isinstance(html_bruto, bytes)
        else html_bruto
    )
    nombres = []
    for crudo in _NOMBRE_SANTO.findall(texto):
        nombre = limpiar(crudo).rstrip("*").strip()
        if nombre and nombre not in nombres:
            nombres.append(nombre)
    return nombres[:15]


def obtener_santos(fecha=None):
    """Santos y beatos del día (lista de nombres; vacía si no están disponibles).

    Se pide aparte de la lectura: solo cuando alguien abre la pantalla de información.
    """
    if not settings.LITURGIA_HABILITADA:
        return []
    fecha = fecha or timezone.localdate()
    clave = f"liturgia:santos:{fecha:%Y%m%d}"
    registro = LecturaDia.objects.filter(fecha=fecha).first()
    if registro and registro.santos is not None:
        return registro.santos
    en_cache = cache.get(clave)
    if en_cache is not None:
        return en_cache
    if cache.get(CLAVE_FALLO):
        return []
    try:
        santos = parsear_santos(_descargar(fecha, "saint"))
    except (OSError, urllib.error.URLError, FeedNoDisponible):
        logger.warning("No se pudo obtener los santos del día %s", fecha)
        cache.set(CLAVE_FALLO, True, settings.LITURGIA_REINTENTO)
        return []
    if registro:
        registro.santos = santos
        registro.save(update_fields=["santos"])
    else:
        cache.set(clave, santos, 3600)
    return santos


def obtener_lectura(fecha=None):
    """Lectura de ``fecha`` (hoy por omisión) o ``None`` si no está disponible."""
    if not settings.LITURGIA_HABILITADA:
        return None
    fecha = fecha or timezone.localdate()
    guardada = LecturaDia.objects.filter(fecha=fecha).first()
    if guardada:
        return guardada.datos
    if cache.get(CLAVE_FALLO):
        return None
    try:
        datos = parsear(_descargar(fecha))
    except (OSError, urllib.error.URLError, FeedNoDisponible, ET.ParseError, DefusedXmlException):
        logger.warning("No se pudo obtener la lectura del día %s", fecha)
        cache.set(CLAVE_FALLO, True, settings.LITURGIA_REINTENTO)
        return None
    return LecturaDia.objects.get_or_create(fecha=fecha, defaults={"datos": datos})[0].datos
