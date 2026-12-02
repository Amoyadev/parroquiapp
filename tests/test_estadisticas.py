from datetime import date, datetime

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.core.estadisticas import ALTO_BARRA_MAX, N_MESES, N_SEMANAS, registros_anadidos
from apps.sacramentos.demo import dispersar_fechas_demo
from apps.sacramentos.models import Partida
from tests.factories import (
    LibroFactory,
    ParroquiaFactory,
    PartidaBautismoFactory,
    UsuarioFactory,
    usuario_con_rol,
)

pytestmark = pytest.mark.django_db

HOY = date(2026, 12, 2)  # miércoles; su semana empieza el lunes 30-11


def ingresada(partida, dia, hora=12):
    """Fija la fecha de ingreso (creado_en es automático al crear)."""
    momento = timezone.make_aware(datetime(dia.year, dia.month, dia.day, hora))
    Partida.objects.filter(pk=partida.pk).update(creado_en=momento)
    return partida


@pytest.fixture
def escenario():
    parroquia = ParroquiaFactory()
    usuario = usuario_con_rol("Secretaría", parroquia)
    libro = LibroFactory(parroquia=parroquia)
    for n, dia in enumerate(
        [date(2026, 12, 1), date(2026, 12, 2), date(2026, 11, 25), date(2026, 6, 15)], start=1
    ):
        ingresada(PartidaBautismoFactory(libro=libro, numero_partida=n), dia)
    # No cuentan: anulada y de otra parroquia.
    ingresada(PartidaBautismoFactory(libro=libro, numero_partida=9, estado="ANULADA"), HOY)
    ingresada(PartidaBautismoFactory(), HOY)
    return usuario


def test_totales_mes_y_semana(escenario):
    e = registros_anadidos(escenario, hoy=HOY)
    assert e["total"] == 4
    assert e["mes_actual"] == 2  # 1 y 2 de diciembre
    assert e["semana_actual"] == 2  # desde el lunes 30-11
    assert e["suma_meses"] == 4 and e["suma_semanas"] == 3  # 25-11 cae en la semana anterior
    assert dict(e["tipos"])["Bautizos"] == 4


def test_series_tienen_largo_fijo_y_la_ultima_es_la_actual(escenario):
    e = registros_anadidos(escenario, hoy=HOY)
    meses, semanas = e["grafico_meses"]["barras"], e["grafico_semanas"]["barras"]
    assert len(meses) == N_MESES and len(semanas) == N_SEMANAS
    assert [b["actual"] for b in meses].count(True) == 1 and meses[-1]["actual"]
    assert semanas[-1]["actual"] and semanas[-2]["valor"] == 1  # semana del 23-11
    assert meses[-1]["etiqueta"] == "dic" and meses[-7]["valor"] == 1  # junio


def test_geometria_de_las_barras(escenario):
    barras = registros_anadidos(escenario, hoy=HOY)["grafico_meses"]["barras"]
    assert max(b["alto"] for b in barras) == ALTO_BARRA_MAX
    assert all(b["alto"] == 0 for b in barras if b["valor"] == 0)
    assert all(b["alto"] >= 3 for b in barras if b["valor"] > 0)


def test_sin_registros_no_falla():
    usuario = UsuarioFactory()
    e = registros_anadidos(usuario, hoy=HOY)
    assert e["total"] == 0 and all(b["alto"] == 0 for b in e["grafico_meses"]["barras"])


def test_inicio_muestra_los_tres_bloques(client, escenario):
    client.force_login(escenario)
    html = client.get(reverse("inicio")).content.decode()
    assert "Registros añadidos en total" in html
    assert "Registros añadidos por mes" in html and "Registros añadidos por semana" in html
    assert html.count('<svg class="grafico-barras"') == 2 and "style=" not in html


def test_admin_del_sistema_no_ve_estadisticas(client):
    client.force_login(usuario_con_rol("Administrador del sistema"))
    html = client.get(reverse("inicio")).content.decode()
    assert "Registros añadidos" not in html and "grafico-barras" not in html


def test_dispersar_fechas_solo_toca_demo_sin_texto_transcrito():
    sintetica = PartidaBautismoFactory(es_demo=True)
    transcrita = PartidaBautismoFactory(es_demo=True, texto_transcrito="1 | 05/01/1929 | ...")
    real = PartidaBautismoFactory(es_demo=False)
    antes = {p.pk: Partida.objects.get(pk=p.pk).creado_en for p in (transcrita, real)}
    assert dispersar_fechas_demo() == 1
    assert Partida.objects.get(pk=sintetica.pk).creado_en < timezone.now()
    for p in (transcrita, real):
        assert Partida.objects.get(pk=p.pk).creado_en == antes[p.pk]


def test_inicio_muestra_dos_retratos_la_resena_y_la_lista_para_rotar(client):
    client.force_login(UsuarioFactory())
    html = client.get(reverse("inicio")).content.decode()
    assert html.count('class="retrato"') == 2 and 'data-rotar="180000"' in html
    assert (
        'class="retrato-principal"' in html and "san-alberto-principal" in html
    )  # el afiche es fijo
    assert html.index("san-alberto-principal") < html.index('class="retrato"')
    assert 'id="retratos-datos"' in html and "js/retratos" in html
    assert (
        'class="popup-santo" role="tooltip"' in html
        and 'aria-describedby="popup-san-alberto"' in html
    )
    for dato in ("Alberto degli Abbati", "Trapani", "1306 o 1307", "7 de agosto", "primer santo"):
        assert dato in html
    assert "style=" not in html and "onmouseover" not in html  # solo CSS: compatible con la CSP
