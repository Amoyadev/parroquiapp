"""Registros añadidos al sistema (por fecha de ingreso, ``creado_en``): total, por mes y por semana.

Siempre acotado al alcance del usuario (``visibles_para``) y sin contar anuladas.
"""

from datetime import datetime, time, timedelta

from django.db.models import Count
from django.db.models.functions import TruncMonth, TruncWeek
from django.utils import timezone
from django.utils.formats import date_format

from apps.sacramentos.models import Partida, TipoSacramento

N_MESES = 12
N_SEMANAS = 8
ANCHO_TOTAL = 600  # ancho fijo del lienzo: los dos gráficos se ven con la misma escala
ANCHO_BAR_MAX = 40
ALTO_BARRA_MAX = 110
MARGEN_SUPERIOR = 20


def _inicio_del_dia(dia):
    return timezone.make_aware(datetime.combine(dia, time.min))


def _mes_anterior(dia):
    ultimo_del_mes_anterior = dia.replace(day=1) - timedelta(days=1)
    return ultimo_del_mes_anterior.replace(day=1)


def _barras(serie):
    """Geometría del gráfico SVG: [(etiqueta, valor, actual)] -> dict para la plantilla."""
    maximo = max((valor for _, valor, _ in serie), default=0) or 1
    ranura = (ANCHO_TOTAL - 16) / len(serie)
    ancho = min(ANCHO_BAR_MAX, round(ranura - 12))
    barras = []
    for i, (etiqueta, valor, actual) in enumerate(serie):
        alto = max(round(valor / maximo * ALTO_BARRA_MAX), 3) if valor else 0
        centro = round(8 + ranura * i + ranura / 2)
        barras.append(
            {
                "etiqueta": etiqueta,
                "valor": valor,
                "actual": actual,
                "x": centro - ancho // 2,
                "centro": centro,
                "y": MARGEN_SUPERIOR + ALTO_BARRA_MAX - alto,
                "alto": alto,
                "ancho": ancho,
            }
        )
    return {
        "barras": barras,
        "ancho_total": ANCHO_TOTAL,
        "alto_total": MARGEN_SUPERIOR + ALTO_BARRA_MAX + 28,
        "base": MARGEN_SUPERIOR + ALTO_BARRA_MAX,
        "etiqueta_y": MARGEN_SUPERIOR + ALTO_BARRA_MAX + 19,
        "valor_y_ajuste": -6,
    }


def registros_anadidos(usuario, hoy=None):
    hoy = hoy or timezone.localdate()
    base = Partida.objects.visibles_para(usuario).exclude(estado=Partida.Estado.ANULADA)

    por_tipo = dict(base.values_list("tipo_sacramento").annotate(n=Count("pk")))

    # Meses: los últimos N_MESES, el actual al final.
    primeros = [hoy.replace(day=1)]
    for _ in range(N_MESES - 1):
        primeros.append(_mes_anterior(primeros[-1]))
    primeros.reverse()
    por_mes = {
        fila["periodo"].date(): fila["n"]
        for fila in base.filter(creado_en__gte=_inicio_del_dia(primeros[0]))
        .annotate(periodo=TruncMonth("creado_en"))
        .values("periodo")
        .annotate(n=Count("pk"))
    }
    meses = [
        (
            date_format(d, "M").rstrip(".").lower() + (f" {d:%y}" if d.month == 1 else ""),
            por_mes.get(d, 0),
            d == primeros[-1],
        )
        for d in primeros
    ]

    # Semanas (lunes a domingo): las últimas N_SEMANAS, la actual al final.
    lunes_actual = hoy - timedelta(days=hoy.weekday())
    lunes = [lunes_actual - timedelta(weeks=k) for k in range(N_SEMANAS - 1, -1, -1)]
    por_semana = {
        fila["periodo"].date(): fila["n"]
        for fila in base.filter(creado_en__gte=_inicio_del_dia(lunes[0]))
        .annotate(periodo=TruncWeek("creado_en"))
        .values("periodo")
        .annotate(n=Count("pk"))
    }
    semanas = [
        (f"{d.day} {date_format(d, 'M').rstrip('.').lower()}", por_semana.get(d, 0), d == lunes[-1])
        for d in lunes
    ]

    return {
        "total": sum(por_tipo.values()),
        "tipos": [
            ("Bautizos", por_tipo.get(TipoSacramento.BAUTISMO, 0)),
            ("Confirmaciones", por_tipo.get(TipoSacramento.CONFIRMACION, 0)),
            ("Matrimonios", por_tipo.get(TipoSacramento.MATRIMONIO, 0)),
        ],
        "mes_actual": meses[-1][1],
        "semana_actual": semanas[-1][1],
        "suma_meses": sum(v for _, v, _ in meses),
        "suma_semanas": sum(v for _, v, _ in semanas),
        "grafico_meses": _barras(meses),
        "grafico_semanas": _barras(semanas),
    }


def resumen_por_tipo(usuario, hoy=None):
    """{tipo: {"total": n, "semana": n}} de lo añadido; la semana empieza el lunes."""
    hoy = hoy or timezone.localdate()
    base = Partida.objects.visibles_para(usuario).exclude(estado=Partida.Estado.ANULADA)
    lunes = hoy - timedelta(days=hoy.weekday())
    totales = dict(base.values_list("tipo_sacramento").annotate(n=Count("pk")))
    semana = dict(
        base.filter(creado_en__gte=_inicio_del_dia(lunes))
        .values_list("tipo_sacramento")
        .annotate(n=Count("pk"))
    )
    return {
        tipo: {"total": totales.get(tipo, 0), "semana": semana.get(tipo, 0)}
        for tipo in TipoSacramento.values
    }
