from django.conf import settings


def entorno(request):
    return {
        "ADMIN_URL": "/" + settings.ADMIN_URL,
        "SESION_SEGUNDOS": settings.SESSION_COOKIE_AGE,
    }


def validacion(request):
    """Cantidad de registros por validar, solo para quien puede validar (insignia del menú)."""
    usuario = getattr(request, "user", None)
    if (
        not usuario
        or not usuario.is_authenticated
        or not usuario.has_perm("sacramentos.validar_partida")
    ):
        return {}
    from apps.sacramentos.validacion import conteo_pendientes

    return {"pendientes_total": sum(conteo_pendientes(usuario).values())}
