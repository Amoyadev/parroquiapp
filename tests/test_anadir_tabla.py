from datetime import date, timedelta

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.auditoria.models import EventoAuditoria
from apps.sacramentos.models import (
    CambioPartida,
    Partida,
    PartidaBautismo,
    PartidaConfirmacion,
    PartidaMatrimonio,
)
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
def secretaria(parroquia):
    return usuario_con_rol("Secretaría", parroquia)


@pytest.fixture
def cliente(client, secretaria):
    client.force_login(secretaria)
    return client


def bautizo(parroquia, numero, nombres="Juan Carlos", paterno="Soto", **extra):
    libro = extra.pop("libro", None) or LibroFactory(parroquia=parroquia, numero=numero + 100)
    persona = PersonaFactory(nombres=nombres, apellido_paterno=paterno, rut=extra.pop("rut", None))
    return PartidaBautismoFactory(libro=libro, persona=persona, numero_partida=numero, **extra)


def fila_post(cliente, partida, **cambio):
    datos = {
        "numero_partida": partida.numero_partida,
        "folio": partida.folio or "",
        "fecha_sacramento": partida.fecha_sacramento.isoformat(),
        "ministro": partida.ministro,
        "nombres": partida.persona.nombres,
        "apellido_paterno": partida.persona.apellido_paterno,
        "apellido_materno": partida.persona.apellido_materno,
    } | cambio
    return cliente.post(reverse("fila", args=[partida.pk]), datos, headers={"HX-Request": "true"})


# --- pantalla Añadir -------------------------------------------------------------------------------


def test_anadir_muestra_solo_las_tres_opciones_con_su_recuento(cliente, parroquia):
    for n in range(1, 4):
        bautizo(parroquia, n)
    html = cliente.get(reverse("anadir")).content.decode()
    for titulo in ("Bautizos", "Confirmaciones", "Matrimonios"):
        assert f'tarjeta-accion-titulo">{titulo}<' in html
    assert (
        html.count("tarjeta-accion-titulo") == 3
        and "Excel)" not in html.split("Últimos registros")[0]
    )
    assert "<strong>3</strong> registrados · <strong>3</strong> esta semana" in html
    assert html.count("<strong>0</strong> registrados") == 2


def test_el_recuento_respeta_la_semana_y_el_alcance(cliente, parroquia):
    antigua = bautizo(parroquia, 1)
    Partida.objects.filter(pk=antigua.pk).update(creado_en=timezone.now() - timedelta(days=30))
    bautizo(parroquia, 2)
    bautizo(ParroquiaFactory(), 3)  # de otra parroquia
    html = cliente.get(reverse("anadir")).content.decode()
    assert "<strong>2</strong> registrados · <strong>1</strong> esta semana" in html


def test_ultimos_registros_van_del_mas_nuevo_al_mas_antiguo_y_se_acotan_a_10(cliente, parroquia):
    for n in range(1, 13):
        p = bautizo(parroquia, n, nombres=f"Nombre{n:02d}")
        Partida.objects.filter(pk=p.pk).update(creado_en=timezone.now() - timedelta(hours=100 - n))
    html = cliente.get(reverse("anadir")).content.decode()
    assert html.count('id="fila-') == 10
    assert html.index("Nombre12") < html.index("Nombre05") and "Nombre02 " not in html


def test_las_tres_tablas_estan_en_pestanas(cliente, parroquia):
    html = cliente.get(reverse("anadir")).content.decode()
    assert html.count('data-bs-toggle="tab"') == 3 and "Últimos registros añadidos" in html
    assert "style=" not in html and "<script>" not in html and "Todavía no hay" in html


def test_la_pantalla_no_hace_una_consulta_por_fila(cliente, parroquia):
    def contar(n):
        for i in range(n):
            bautizo(
                parroquia,
                500 + i + n * 100,
                libro=LibroFactory(parroquia=parroquia, numero=900 + n * 100 + i),
            )
        with CaptureQueriesContext(connection) as c:
            cliente.get(reverse("anadir"))
        return len(c)

    assert contar(2) == contar(8)


# --- edición en la fila ------------------------------------------------------------------------------


def test_editar_devuelve_la_fila_con_cajas_y_sin_el_rut(cliente, parroquia):
    p = bautizo(parroquia, 1, rut="11111111-1")
    html = cliente.get(reverse("fila_editar", args=[p.pk])).content.decode()
    assert "<tr" in html and "<html" not in html and 'name="csrfmiddlewaretoken"' in html
    for campo in ("folio", "numero_partida", "fecha_sacramento", "nombres", "ministro"):
        assert f'name="{campo}"' in html
    assert 'name="rut"' not in html and "11.***.***-1" in html and "11.111.111-1" not in html
    assert f'hx-post="{reverse("fila", args=[p.pk])}"' in html and 'hx-include="closest tr"' in html
    assert f'id="fila_{p.pk}_nombres"' in html  # ids propios de cada fila


def test_guardar_en_la_fila_actualiza_y_devuelve_la_fila_en_lectura(cliente, secretaria, parroquia):
    p = bautizo(parroquia, 1, ministro="Pbro. Luis Araya")
    r = fila_post(
        cliente, p, nombres="Juan Carlos Alberto", ministro="Pbro. Manuel Vega", folio="9"
    )
    html = r.content.decode()
    assert r.status_code == 200 and "fila-guardada" in html and "<input" not in html
    assert "Juan Carlos Alberto Soto" in html and "Pbro. Manuel Vega" in html
    p = PartidaBautismo.objects.get(pk=p.pk)
    assert p.folio == "9" and p.ministro == "Pbro. Manuel Vega"
    assert CambioPartida.objects.get().usuario == secretaria


def test_sin_cambios_no_marca_la_fila_como_guardada(cliente, parroquia):
    p = bautizo(parroquia, 1)
    assert "fila-guardada" not in fila_post(cliente, p).content.decode()
    assert not CambioPartida.objects.exists()


def test_dato_invalido_devuelve_la_fila_en_edicion_con_el_error(cliente, parroquia):
    p = bautizo(parroquia, 1)
    r = fila_post(cliente, p, fecha_sacramento="2999-01-01", nombres="")
    html = r.content.decode()
    assert r.status_code == 200  # HTMX no pinta las respuestas 4xx
    assert "fila-edicion" in html and "no puede ser futura" in html and "error-celda" in html
    assert not CambioPartida.objects.exists()


def test_el_rut_no_se_puede_cambiar_desde_la_fila(cliente, parroquia):
    p = bautizo(parroquia, 1, rut="11111111-1")
    fila_post(cliente, p, nombres="Otro", rut="12345678-5")
    p.persona.refresh_from_db()
    assert p.persona.rut == "11111111-1" and p.persona.nombres == "Otro"


def test_cancelar_vuelve_a_la_fila_de_lectura(cliente, parroquia):
    p = bautizo(parroquia, 1)
    html = cliente.get(
        reverse("fila", args=[p.pk]), headers={"HX-Request": "true"}
    ).content.decode()
    assert "<input" not in html and "Juan Carlos Soto" in html and "Editar" in html


def test_el_digitador_solo_ve_editar_en_sus_borradores(client, parroquia):
    digitador = usuario_con_rol("Digitador", parroquia)
    propio = bautizo(parroquia, 1, estado="BORRADOR", creado_por=digitador)
    ajeno = bautizo(parroquia, 2, nombres="Ajeno", estado="BORRADOR")
    client.force_login(digitador)
    html = client.get(reverse("anadir")).content.decode()
    assert reverse("fila_editar", args=[propio.pk]) in html
    assert reverse("fila_editar", args=[ajeno.pk]) not in html
    assert fila_post(client, ajeno, nombres="X").status_code == 200
    ajeno.persona.refresh_from_db()
    assert ajeno.persona.nombres == "Ajeno"
    assert EventoAuditoria.objects.filter(tipo="ACCESO_DENEGADO", objeto_id=str(ajeno.pk)).exists()


def test_sin_permiso_el_aviso_llega_con_200_para_que_se_vea(client, parroquia):
    digitador = usuario_con_rol("Digitador", parroquia)
    p = bautizo(parroquia, 1)
    client.force_login(digitador)
    r = client.get(reverse("fila_editar", args=[p.pk]), headers={"HX-Request": "true"})
    assert r.status_code == 200 and "No tiene permiso" in r.content.decode()


def test_otra_parroquia_no_ve_ni_edita_la_fila(client, parroquia):
    p = bautizo(parroquia, 1)
    client.force_login(usuario_con_rol("Secretaría", ParroquiaFactory()))
    for r in (client.get(reverse("fila_editar", args=[p.pk])), fila_post(client, p, nombres="X")):
        assert r.status_code == 200 and "ya no está disponible" in r.content.decode()
    p.persona.refresh_from_db()
    assert p.persona.nombres == "Juan Carlos"


def test_el_administrador_del_sistema_no_puede(client, parroquia):
    p = bautizo(parroquia, 1)
    client.force_login(usuario_con_rol("Administrador del sistema"))
    assert client.get(reverse("fila_editar", args=[p.pk])).status_code == 403
    assert fila_post(client, p, nombres="X").status_code == 403


def test_guardar_en_la_fila_exige_csrf(secretaria, parroquia):
    p = bautizo(parroquia, 1)
    estricto = Client(enforce_csrf_checks=True)
    estricto.force_login(secretaria)
    r = estricto.post(
        reverse("fila", args=[p.pk]), {"nombres": "X"}, headers={"HX-Request": "true"}
    )
    assert r.status_code == 403
    p.persona.refresh_from_db()
    assert p.persona.nombres == "Juan Carlos"


def test_con_la_sesion_vencida_se_redirige_a_pagina_completa(client, parroquia):
    p = bautizo(parroquia, 1)
    r = client.get(reverse("fila_editar", args=[p.pk]), headers={"HX-Request": "true"})
    assert r.status_code == 200 and r["HX-Redirect"].startswith("/login/")


# --- confirmación y matrimonio en la fila -----------------------------------------------------------


def test_fila_de_confirmacion_con_obispo(cliente, parroquia):
    persona = PersonaFactory(nombres="Ana", apellido_paterno="Pérez")
    c = PartidaConfirmacion.objects.create(
        libro=LibroFactory(parroquia=parroquia, tipo_sacramento="CONFIRMACION"),
        numero_partida=1, fecha_sacramento=date(1975, 5, 20), persona=persona, obispo="Mons. Pérez",
    )  # fmt: skip
    editor = cliente.get(reverse("fila_editar", args=[c.pk])).content.decode()
    assert 'name="obispo"' in editor
    r = cliente.post(
        reverse("fila", args=[c.pk]),
        {"numero_partida": 1, "folio": "", "fecha_sacramento": "1975-05-20", "ministro": "",
         "nombres": "Ana", "apellido_paterno": "Pérez", "apellido_materno": "", "obispo": "Mons. Gómez"},
    )  # fmt: skip
    c.refresh_from_db()
    assert c.obispo == "Mons. Gómez" and "Mons. Gómez" in r.content.decode()


def test_fila_de_matrimonio_edita_a_los_dos_contrayentes(cliente, parroquia):
    uno, dos = (
        PersonaFactory(nombres="Pedro", apellido_paterno="Rojas"),
        PersonaFactory(nombres="Carmen", apellido_paterno="Valdez"),
    )
    m = PartidaMatrimonio.objects.create(
        libro=LibroFactory(parroquia=parroquia, tipo_sacramento="MATRIMONIO"),
        numero_partida=5, fecha_sacramento=date(1985, 11, 2),
        persona=uno, contrayente_1=uno, contrayente_2=dos,
    )  # fmt: skip
    editor = cliente.get(reverse("fila_editar", args=[m.pk])).content.decode()
    assert 'name="c1_nombres"' in editor and 'name="c2_apellido_paterno"' in editor
    r = cliente.post(
        reverse("fila", args=[m.pk]),
        {"numero_partida": 5, "folio": "", "fecha_sacramento": "1985-11-02", "ministro": "",
         "c1_nombres": "Pedro", "c1_apellido_paterno": "Rojas", "c1_apellido_materno": "",
         "c2_nombres": "Carmen", "c2_apellido_paterno": "Valdés", "c2_apellido_materno": ""},
    )  # fmt: skip
    dos.refresh_from_db()
    assert dos.apellido_paterno == "Valdés" and "Carmen Valdés" in r.content.decode()
