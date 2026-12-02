from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.core.templatetags.formato import rut_parcial
from apps.sacramentos.models import Libro, Participante, PartidaConfirmacion, PartidaMatrimonio
from tests.factories import (
    LibroFactory,
    ParroquiaFactory,
    PartidaBautismoFactory,
    PersonaFactory,
    usuario_con_rol,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def parroquia():
    return ParroquiaFactory()


@pytest.fixture
def cliente(client, parroquia):
    client.force_login(usuario_con_rol("Secretaría", parroquia))
    return client


def bautismo(parroquia, nombres="Juan Carlos", paterno="Soto", numero=1, libro=1, **extra):
    persona = PersonaFactory(
        nombres=nombres,
        apellido_paterno=paterno,
        apellido_materno="Valdés",
        rut=extra.pop("rut", None),
    )
    libro_obj = (
        extra.pop("libro_obj", None)
        or Libro.objects.get_or_create(
            parroquia=parroquia, tipo_sacramento="BAUTISMO", numero=libro
        )[0]
    )
    return PartidaBautismoFactory(libro=libro_obj, persona=persona, numero_partida=numero, **extra)


def pedir(cliente, nombre="bautizos", **parametros):
    return cliente.get(reverse(nombre), parametros).content.decode()


# --- filtros -----------------------------------------------------------------------------------


def test_filtra_por_presbitero_sin_tildes_ni_mayusculas(cliente, parroquia):
    bautismo(parroquia, ministro="Pbro. Luis Araya")
    bautismo(parroquia, nombres="Otro", numero=2, ministro="Pbro. Manuel Vega")
    html = pedir(cliente, presbitero="ARAYÁ")
    assert "Juan Carlos Soto" in html and "Otro Soto" not in html
    assert "Pbro. Luis Araya" in html


def test_filtra_por_libro_y_partida(cliente, parroquia):
    libro = LibroFactory(parroquia=parroquia, numero=7)
    bautismo(parroquia, libro_obj=libro, numero=89)
    bautismo(parroquia, nombres="Otro", libro_obj=libro, numero=90)
    html = pedir(cliente, libro=7, partida=89)
    assert "Juan Carlos Soto" in html and "Otro Soto" not in html and "1 resultado" in html


def test_filtra_por_nombre_del_padre_o_la_madre(cliente, parroquia):
    bautismo(parroquia, nombre_padre="Manuel Soto", nombre_madre="Rosa Valdés")
    bautismo(
        parroquia, nombres="Otro", numero=2, nombre_padre="Pedro Díaz", nombre_madre="Ana Mora"
    )
    assert "Juan Carlos Soto" in pedir(cliente, padres="rosa valdes")
    assert "Otro Soto" not in pedir(cliente, padres="rosa valdes")
    assert "Otro Soto" in pedir(cliente, padres="DIAZ")


def test_el_campo_padres_solo_existe_en_bautismo(cliente):
    assert "Nombre del padre o madre" in pedir(cliente, "bautizos")
    assert "Nombre del padre o madre" not in pedir(cliente, "confirmacion")
    assert "Nombre del padre o madre" not in pedir(cliente, "matrimonio")


def test_los_filtros_se_combinan_con_el_nombre(cliente, parroquia):
    bautismo(parroquia, ministro="Pbro. Luis Araya")
    bautismo(parroquia, numero=2, ministro="Pbro. Manuel Vega")
    html = pedir(cliente, q="soto", presbitero="vega")
    assert "1 resultado" in html and "Pbro. Manuel Vega" in html and "Luis Araya" not in html


@pytest.mark.parametrize(
    "parametros",
    [
        {},
        {"q": ""},
        {"libro": 5},
        {"fecha_desde": "1990-01-01"},
        {"presbitero": "ab"},
        {"padres": "ab"},
        {"partida": 3},
    ],
    ids=[
        "vacio",
        "q_vacio",
        "solo_libro",
        "solo_anio",
        "presbitero_corto",
        "padres_corto",
        "solo_partida",
    ],
)
def test_sin_un_dato_que_acote_no_se_listan_partidas(cliente, parroquia, parametros):
    bautismo(parroquia)
    html = pedir(cliente, **({"q": ""} | parametros) if parametros != {} else {"q": ""})
    assert "Escriba un nombre o RUT" in html and "Juan Carlos Soto" not in html


def test_orden_invalido_se_ignora(cliente, parroquia):
    bautismo(parroquia)
    html = pedir(cliente, q="soto", orden="'; DROP TABLE x;--")
    assert "1 resultado" in html


def test_ordenar_por_fecha_y_por_nombre(cliente, parroquia):
    bautismo(
        parroquia, nombres="Ana", paterno="Zúñiga", numero=1, fecha_sacramento=date(1990, 1, 1)
    )
    bautismo(
        parroquia, nombres="Beto", paterno="Araya", numero=2, fecha_sacramento=date(1950, 1, 1)
    )
    asc = pedir(cliente, q="valdes", orden="fecha")
    desc = pedir(cliente, q="valdes", orden="-fecha")
    assert asc.index("Beto Araya") < asc.index("Ana Zúñiga")
    assert desc.index("Ana Zúñiga") < desc.index("Beto Araya")
    assert "▲" in asc and "▼" in desc
    por_nombre = pedir(cliente, q="valdes", orden="nombre")
    assert por_nombre.index("Beto Araya") < por_nombre.index("Ana Zúñiga")


# --- RUT parcial para el público ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "valor,esperado",
    [
        ("12345678-5", "12.***.***-5"),
        ("5123456-1", "5.***.***-1"),
        ("12.345.678-5", "12.***.***-5"),
        (None, "—"),
        ("", "—"),
        ("basura", "—"),
    ],
)
def test_rut_parcial(valor, esperado):
    assert rut_parcial(valor) == esperado


def test_la_tabla_nunca_muestra_el_rut_completo_pero_la_ficha_si(cliente, parroquia):
    p = bautismo(parroquia, rut="11111111-1")
    html = pedir(cliente, q="soto")
    assert "11.***.***-1" in html and "11.111.111-1" not in html and "11111111" not in html
    assert "11.111.111-1" in cliente.get(reverse("ficha", args=[p.pk])).content.decode()


# --- la tabla -----------------------------------------------------------------------------------------


def test_tabla_de_bautizos_trae_las_columnas_para_atender_al_publico(cliente, parroquia):
    p = bautismo(parroquia, folio="45", numero=89, ministro="Pbro. Luis Araya",
                 nombre_padre="Manuel Soto", nombre_madre="Rosa Valdés")  # fmt: skip
    Participante.objects.create(partida=p, rol="PADRINO", nombre_texto="Pedro Rojas")
    Participante.objects.create(partida=p, rol="MADRINA", nombre_texto="Elena Silva")
    html = pedir(cliente, q="soto")
    for esperado in ("Bautizado", "Padres", "Padrinos", "Presbítero", "Manuel Soto y Rosa Valdés",
                     "Pedro Rojas y Elena Silva", "Pbro. Luis Araya", "Sin validar"):  # fmt: skip
        assert esperado in html
    assert f'data-ficha="{reverse("ficha", args=[p.pk])}"' in html
    assert "data-principal" in html and 'id="seleccion"' in html and "hidden" in html


def test_tabla_de_confirmacion_y_matrimonio(cliente, parroquia):
    persona = PersonaFactory(rut="12345678-5")
    PartidaConfirmacion.objects.create(
        libro=LibroFactory(parroquia=parroquia, tipo_sacramento="CONFIRMACION"),
        numero_partida=1, fecha_sacramento=date(1975, 5, 20), persona=persona, obispo="Mons. Pérez",
    )  # fmt: skip
    conf = pedir(cliente, "confirmacion", q="soto")
    assert (
        "Confirmado" in conf
        and "Obispo" in conf
        and "Mons. Pérez" in conf
        and "12.***.***-5" in conf
    )
    otra = PersonaFactory(nombres="Carmen", apellido_paterno="Rojas", rut="11111111-1")
    m = PartidaMatrimonio.objects.create(
        libro=LibroFactory(parroquia=parroquia, tipo_sacramento="MATRIMONIO"),
        numero_partida=1, fecha_sacramento=date(1980, 1, 1),
        persona=persona, contrayente_1=persona, contrayente_2=otra,
    )  # fmt: skip
    Participante.objects.create(partida=m, rol="TESTIGO", nombre_texto="José Díaz")
    mat = pedir(cliente, "matrimonio", q="soto")
    assert "Contrayente 1" in mat and "Contrayente 2" in mat and "Carmen Rojas" in mat
    assert "11.***.***-1" in mat and "11.111.111-1" not in mat and "José Díaz" in mat


def test_la_columna_parroquia_solo_aparece_con_varias_parroquias(client):
    una, otra = ParroquiaFactory(), ParroquiaFactory()
    solo = usuario_con_rol("Secretaría", una)
    bautismo(una)
    client.force_login(solo)
    assert "<th>Parroquia" not in pedir(client, q="soto") and "Parroquia</a>" not in pedir(
        client, q="soto"
    )
    varias = usuario_con_rol("Secretaría", una, otra)
    client.force_login(varias)
    assert "Parroquia" in pedir(client, q="soto") and "orden=parroquia" in pedir(client, q="soto")


def test_los_resultados_no_hacen_una_consulta_por_fila(cliente, parroquia):
    def contar(n):
        for i in range(n):
            p = bautismo(parroquia, nombres=f"Nombre{i}", numero=100 + i, libro=50 + n)
            Participante.objects.create(partida=p, rol="PADRINO", nombre_texto="X Y")
        with CaptureQueriesContext(connection) as c:
            cliente.get(reverse("bautizos"), {"q": "soto"})
        return len(c)

    assert contar(2) == contar(12)  # mismas consultas con 2 que con 12 filas nuevas


def test_el_javascript_de_seleccion_es_externo_y_seguro(cliente):
    html = pedir(cliente, "bautizos")
    assert 'src="/static/js/tabla.js"' in html and "<script>" not in html and "onclick=" not in html
    js = open("static/js/tabla.js", encoding="utf-8").read()
    assert "innerHTML" not in js and "textContent" in js


def test_la_auditoria_registra_los_filtros(cliente, parroquia):
    from apps.auditoria.models import EventoAuditoria

    bautismo(parroquia, ministro="Pbro. Luis Araya")
    pedir(cliente, presbitero="araya", libro=1, partida=1)
    detalle = EventoAuditoria.objects.get(tipo="BUSQUEDA").detalle
    assert (
        detalle["modo"] == "filtros" and detalle["presbitero"] == "araya" and detalle["libro"] == 1
    )


def test_htmx_devuelve_solo_el_panel_con_la_tabla(cliente, parroquia):
    bautismo(parroquia)
    r = cliente.get(reverse("bautizos"), {"q": "soto"}, headers={"HX-Request": "true"})
    html = r.content.decode()
    assert "<html" not in html and 'class="tabla-excel"' in html


def test_filtra_confirmacion_por_padrino_y_matrimonio_por_testigo(cliente, parroquia):
    libro_c = LibroFactory(parroquia=parroquia, tipo_sacramento="CONFIRMACION")
    c1 = PartidaConfirmacion.objects.create(
        libro=libro_c,
        numero_partida=1,
        fecha_sacramento=date(1975, 5, 20),
        persona=PersonaFactory(),
    )
    c2 = PartidaConfirmacion.objects.create(
        libro=libro_c, numero_partida=2, fecha_sacramento=date(1975, 5, 20),
        persona=PersonaFactory(nombres="Otra", apellido_paterno="Mora"),
    )  # fmt: skip
    Participante.objects.create(partida=c1, rol="PADRINO", nombre_texto="José Díaz")
    Participante.objects.create(partida=c2, rol="TESTIGO", nombre_texto="José Díaz")
    html = pedir(cliente, "confirmacion", padrino="jose diaz")
    assert "1 resultado" in html and "Soto" in html and "Mora" not in html
    assert "Padrino o madrina" in html and "Testigo" not in html

    libro_m = LibroFactory(parroquia=parroquia, tipo_sacramento="MATRIMONIO")
    p1, p2 = PersonaFactory(), PersonaFactory(nombres="Ana", apellido_paterno="Mora")
    m1 = PartidaMatrimonio.objects.create(
        libro=libro_m, numero_partida=1, fecha_sacramento=date(1980, 1, 1),
        persona=p1, contrayente_1=p1, contrayente_2=p2,
    )  # fmt: skip
    m2 = PartidaMatrimonio.objects.create(
        libro=libro_m, numero_partida=2, fecha_sacramento=date(1981, 1, 1),
        persona=p2, contrayente_1=p2, contrayente_2=p1,
    )  # fmt: skip
    Participante.objects.create(partida=m1, rol="TESTIGO", nombre_texto="Pedro Rojas")
    Participante.objects.create(partida=m2, rol="TESTIGO", nombre_texto="Luis Vega")
    html = pedir(cliente, "matrimonio", testigo="rojas")
    assert "1 resultado" in html and "Testigo" in html and "Padrino o madrina" not in html
