"""Punto único para registrar eventos de auditoría."""

from datetime import timedelta

from django.utils import timezone

from .models import EventoAuditoria


def ip_cliente(request):
    if request is None:
        return None
    reenviada = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = reenviada.split(",")[-1].strip() if reenviada else request.META.get("REMOTE_ADDR")
    return ip or None


def registrar(tipo, request=None, usuario=None, objeto_tipo="", objeto_id="", detalle=None):
    """Crea un EventoAuditoria. Nunca recibe datos personales salvo términos de búsqueda."""
    if usuario is None and request is not None:
        candidato = getattr(request, "user", None)
        usuario = candidato if candidato is not None and candidato.is_authenticated else None
    return EventoAuditoria.objects.create(
        usuario=usuario,
        tipo=tipo,
        objeto_tipo=objeto_tipo,
        objeto_id=str(objeto_id) if objeto_id else "",
        detalle=detalle or {},
        ip=ip_cliente(request),
        user_agent=(request.META.get("HTTP_USER_AGENT", "")[:300] if request is not None else ""),
    )


def busquedas_recientes(usuario, segundos=60):
    """Búsquedas registradas por el usuario en la última ventana (límite de tasa, A06)."""
    desde = timezone.now() - timedelta(seconds=segundos)
    return EventoAuditoria.objects.filter(
        usuario=usuario, tipo=EventoAuditoria.Tipo.BUSQUEDA, creado_en__gte=desde
    ).count()


PAISES = {
    "CL": "Chile", "AR": "Argentina", "PE": "Perú", "BO": "Bolivia", "BR": "Brasil",
    "UY": "Uruguay", "PY": "Paraguay", "CO": "Colombia", "MX": "México", "EC": "Ecuador",
    "ES": "España", "US": "Estados Unidos", "IT": "Italia",
}  # fmt: skip


def _limpio(valor, maximo=80):
    """Texto de una cabecera externa: sin caracteres de control ni etiquetas, acotado."""
    texto = "".join(c for c in str(valor or "") if c.isprintable() and c not in "<>&\"'")
    return " ".join(texto.split())[:maximo]


def dispositivo(user_agent):
    """«iPhone · Safari», «Windows · Chrome»… a partir del User-Agent (sin guardarlo entero)."""
    ua = user_agent or ""
    sistema = next(
        (
            nombre
            for clave, nombre in (
                ("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"),
                ("Windows", "Windows"), ("Macintosh", "Mac"), ("Linux", "Linux"),
            )
            if clave in ua
        ),
        "Dispositivo desconocido",
    )  # fmt: skip
    navegador = next(
        (
            nombre
            for clave, nombre in (
                ("Edg/", "Edge"), ("OPR/", "Opera"), ("Firefox/", "Firefox"),
                ("CriOS/", "Chrome"), ("Chrome/", "Chrome"), ("Safari/", "Safari"),
            )
            if clave in ua
        ),
        "",
    )  # fmt: skip
    return f"{sistema} · {navegador}" if navegador else sistema


def origen(request):
    """Punto de ingreso: país/ciudad (cabeceras de Cloudflare, si están) y dispositivo.

    Las cabeceras ``CF-*`` solo son confiables porque nginx no es alcanzable desde internet sin
    pasar por Cloudflare; en otro despliegue pueden venir vacías o falsificadas.
    """
    if request is None:
        return {}
    pais = _limpio(request.META.get("HTTP_CF_IPCOUNTRY"), 2).upper()
    return {
        "pais": pais if pais.isalpha() else "",
        "ciudad": _limpio(request.META.get("HTTP_CF_IPCITY")),
        "region": _limpio(request.META.get("HTTP_CF_REGION")),
        "dispositivo": dispositivo(request.META.get("HTTP_USER_AGENT", "")),
    }


def ip_parcial(ip):
    """IP con los últimos tramos ocultos (190.21.x.x) para mostrarla en pantalla."""
    if not ip:
        return ""
    if ":" in ip:  # IPv6
        return ":".join(ip.split(":")[:3]) + ":x:x"
    partes = ip.split(".")
    return ".".join(partes[:2]) + ".x.x" if len(partes) == 4 else ""


def texto_origen(evento):
    """Descripción legible de un ingreso: «Santiago, Chile · iPhone · Safari · IP 190.21.x.x»."""
    if evento is None:
        return ""
    o = (evento.detalle or {}).get("origen", {})
    lugar = ", ".join(p for p in (o.get("ciudad"), PAISES.get(o.get("pais"), o.get("pais"))) if p)
    ip = ip_parcial(evento.ip)
    partes = [lugar, o.get("dispositivo", ""), f"IP {ip}" if ip else ""]
    return " · ".join(p for p in partes if p)
