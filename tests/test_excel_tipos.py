import io
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from apps.auditoria.models import EventoAuditoria
from apps.sacramentos import excel
from apps.sacramentos.excel import (
    ENCABEZADOS,
    ENCABEZADOS_CONFIRMACION,
    ENCABEZADOS_MATRIMONIO,
    ArchivoInvalido,
)
from apps.sacramentos.models import (
    CargaMasiva,
    Libro,
    PartidaBautismo,
    PartidaConfirmacion,
    PartidaMatrimonio,
    Persona,
)
from tests.factories import LibroFactory, ParroquiaFactory, PartidaBautismoFactory, usuario_con_rol

pytestmark = pytest.mark.django_db

TIPO = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CONF = (
    1, "7", date(1975, 5, 20), "Ana María Pérez Soto", "11111111-1", "Mons. Carlos Gómez",
    "San José", "Luis Soto y Carmen Díaz", "Pbro. Luis Araya",
)  # fmt: skip
CONF2 = (2, None, "21/05/1975", "Rosa Díaz Mena", None, None, None, None, None)
MAT = (
    1, "3", date(1985, 11, 2), "Pedro Rojas Mena", "11111111-1", "Carmen Valdés Silva", None,
    "José Díaz y Ana Muñoz", "Pbro. Luis Araya",
)  # fmt: skip
MAT2 = (2, None, "03/11/1985", "Juan Soto Vera", None, "María Pérez Díaz", None, None, None)


def xlsx(filas, encabezado):
    libro = Workbook()
    hoja = libro.active
    hoja.append(list(encabezado))
    for fila in filas:
        hoja.append(list(fila))
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def subir(cliente, url, parroquia, datos, libro=1):
    return cliente.post(
        reverse(url),
        {
            "parroquia": str(parroquia.pk),
            "libro": str(libro),
            "archivo": SimpleUploadedFile("planilla.xlsx", datos, content_type=TIPO),
        },
    )


@pytest.fixture
def parroquia():
    return ParroquiaFactory()


@pytest.fixture
def cliente(client, parroquia):
    client.force_login(usuario_con_rol("Secretaría", parroquia))
    return client


# --- plantillas ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tipo,url,encabezados,hoja",
    [
        ("BAUTISMO", "anadir_excel_plantilla", ENCABEZADOS, "Bautizos"),
        ("CONFIRMACION", "anadir_excel_plantilla_confirmacion", ENCABEZADOS_CONFIRMACION, "Confirmaciones"),
        ("MATRIMONIO", "anadir_excel_plantilla_matrimonio", ENCABEZADOS_MATRIMONIO, "Matrimonios"),
    ],
)  # fmt: skip
def test_plantilla_de_cada_sacramento(cliente, tipo, url, encabezados, hoja):
    r = cliente.get(reverse(url))
    assert (
        r.status_code == 200
        and r["Content-Type"] == TIPO
        and "attachment" in r["Content-Disposition"]
    )
    libro = load_workbook(io.BytesIO(r.content))
    assert libro.sheetnames == [hoja, "Instrucciones"]
    assert [c.value for c in libro[hoja][1]] == list(encabezados)
    assert libro[hoja]["C2"].number_format == "dd/mm/yyyy"
    assert excel.analizar_excel(r.content, tipo) == ([], [])


def test_cada_plantilla_se_rechaza_en_el_sacramento_equivocado():
    bautizo = excel.generar_plantilla("BAUTISMO")
    with pytest.raises(ArchivoInvalido, match="no coinciden con la plantilla"):
        excel.analizar_excel(bautizo, "CONFIRMACION")
    with pytest.raises(ArchivoInvalido, match="no coinciden con la plantilla"):
        excel.analizar_excel(excel.generar_plantilla("CONFIRMACION"), "MATRIMONIO")


# --- lectura -------------------------------------------------------------------------------------


def test_lee_confirmaciones():
    filas, errores = excel.analizar_excel(
        xlsx([CONF, CONF2], ENCABEZADOS_CONFIRMACION), "CONFIRMACION"
    )
    assert errores == [] and [f.numero for f in filas] == [1, 2]
    a, b = filas
    assert (
        a.nombre_completo == "Ana María Pérez Soto"
        and a.rut == "11111111-1"
        and a.obispo == "Mons. Carlos Gómez"
    )
    assert (
        a.padrinos == ["Luis Soto", "Carmen Díaz"]
        and a.parroquia_bautismo == "San José"
        and a.folio == "7"
    )
    assert b.fecha == date(1975, 5, 21) and b.padrinos == [] and "sin sacerdote" in b.advertencias


@pytest.mark.parametrize(
    "indice,valor,motivo",
    [
        (2, None, "falta la fecha de confirmación"),
        (2, "no es fecha", "no es una fecha válida"),
        (2, date(2999, 1, 1), "no puede ser futura"),
        (3, None, "falta el nombre de la persona confirmada"),
        (4, "11.111.111-9", "RUT no es válido"),
        (0, "x", "número de partida inválido"),
        (1, "x" * 11, "folio es demasiado largo"),
    ],
)
def test_errores_de_confirmacion(indice, valor, motivo):
    fila = list(CONF)
    fila[indice] = valor
    filas, errores = excel.analizar_excel(xlsx([fila], ENCABEZADOS_CONFIRMACION), "CONFIRMACION")
    assert filas == [] and motivo in errores[0][1] and errores[0][0] == 2


def test_lee_matrimonios():
    filas, errores = excel.analizar_excel(xlsx([MAT, MAT2], ENCABEZADOS_MATRIMONIO), "MATRIMONIO")
    assert errores == []
    a, b = filas
    assert a.contrayente_1 == "Pedro Rojas Mena" and a.contrayente_2 == "Carmen Valdés Silva"
    assert a.c1_rut == "11111111-1" and a.testigos == ["José Díaz", "Ana Muñoz"]
    assert b.testigos == [] and b.fecha == date(1985, 11, 3)


@pytest.mark.parametrize(
    "indice,valor,motivo",
    [
        (3, None, "falta el nombre de el primer contrayente"),
        (5, None, "falta el nombre de el segundo contrayente"),
        (4, "11.111.111-9", "RUT no es válido"),
        (6, "11111111-1", "mismo RUT"),
        (2, date(2999, 1, 1), "no puede ser futura"),
    ],
)
def test_errores_de_matrimonio(indice, valor, motivo):
    fila = list(MAT)
    fila[indice] = valor
    filas, errores = excel.analizar_excel(xlsx([fila], ENCABEZADOS_MATRIMONIO), "MATRIMONIO")
    assert filas == [] and motivo in errores[0][1]


# --- flujo completo ---------------------------------------------------------------------------------


def test_confirmaciones_de_punta_a_punta(cliente, parroquia):
    persona = Persona.objects.create(
        nombres="Ana María", apellido_paterno="Pérez", rut="11111111-1"
    )
    r = subir(
        cliente,
        "anadir_excel_confirmacion",
        parroquia,
        xlsx([CONF, CONF2], ENCABEZADOS_CONFIRMACION),
        libro=4,
    )
    carga = CargaMasiva.objects.get()
    assert carga.tipo_sacramento == "CONFIRMACION" and r["Location"] == reverse(
        "anadir_excel_carga", args=[carga.pk]
    )
    vista = cliente.get(r["Location"]).content.decode()
    assert "Confirmado" in vista and "Mons. Carlos Gómez" in vista and "Rosa Díaz Mena" in vista
    assert "Guardar 2 registros" in vista and not PartidaConfirmacion.objects.exists()

    resp = cliente.post(reverse("anadir_excel_confirmar", args=[carga.pk]), follow=True)
    assert "se guardaron 2 registros" in resp.content.decode()
    primera = PartidaConfirmacion.objects.get(numero_partida=1)
    assert (
        primera.estado == "BORRADOR"
        and primera.obispo == "Mons. Carlos Gómez"
        and primera.folio == "7"
    )
    assert (
        primera.parroquia_bautismo_declarada == "San José"
        and primera.libro.tipo_sacramento == "CONFIRMACION"
    )
    assert primera.persona == persona  # misma persona: se reutilizó por el RUT
    assert primera.participantes.count() == 2 and Persona.objects.count() == 2
    carga.refresh_from_db()
    assert carga.estado == "APLICADA" and carga.filas == []
    evento = EventoAuditoria.objects.get(tipo="CAMBIO_DATOS")
    assert evento.detalle["origen"] == "excel" and evento.detalle["sacramento"] == "CONFIRMACION"
    assert "Pérez" not in str(evento.detalle)


def test_matrimonios_de_punta_a_punta(cliente, parroquia):
    subir(
        cliente,
        "anadir_excel_matrimonio",
        parroquia,
        xlsx([MAT, MAT2], ENCABEZADOS_MATRIMONIO),
        libro=2,
    )
    carga = CargaMasiva.objects.get()
    vista = cliente.get(reverse("anadir_excel_carga", args=[carga.pk])).content.decode()
    assert (
        "Contrayente 1" in vista
        and "Carmen Valdés Silva" in vista
        and "José Díaz y Ana Muñoz" in vista
    )
    cliente.post(reverse("anadir_excel_confirmar", args=[carga.pk]))
    m = PartidaMatrimonio.objects.get(numero_partida=1)
    assert m.contrayente_1.rut == "11111111-1" and m.persona == m.contrayente_1
    assert (
        m.contrayente_2.nombre_completo == "Carmen Valdés Silva"
        and m.participantes.filter(rol="TESTIGO").count() == 2
    )
    assert PartidaMatrimonio.objects.count() == 2 and Persona.objects.count() == 4


def test_lo_cargado_se_encuentra_en_la_busqueda(cliente, parroquia):
    subir(cliente, "anadir_excel_matrimonio", parroquia, xlsx([MAT], ENCABEZADOS_MATRIMONIO))
    cliente.post(reverse("anadir_excel_confirmar", args=[CargaMasiva.objects.get().pk]))
    html = cliente.get(reverse("matrimonio"), {"q": "valdes"}).content.decode()
    assert "Pedro Rojas Mena" in html and "Carmen Valdés Silva" in html


def test_cada_sacramento_tiene_sus_propios_libros(cliente, parroquia):
    PartidaBautismoFactory(libro=LibroFactory(parroquia=parroquia, numero=1), numero_partida=1)
    subir(
        cliente,
        "anadir_excel_confirmacion",
        parroquia,
        xlsx([CONF], ENCABEZADOS_CONFIRMACION),
        libro=1,
    )
    carga = CargaMasiva.objects.get()
    assert (
        carga.resumen["omitidas"] == 0 and carga.resumen["libro_nuevo"] is True
    )  # el libro 1 de bautizos no cuenta
    cliente.post(reverse("anadir_excel_confirmar", args=[carga.pk]))
    assert Libro.objects.filter(numero=1).count() == 2 and PartidaBautismo.objects.count() == 1


def test_confirmaciones_existentes_se_omiten(cliente, parroquia):
    libro = LibroFactory(parroquia=parroquia, numero=1, tipo_sacramento="CONFIRMACION")
    PartidaConfirmacion.objects.create(
        libro=libro, numero_partida=1, fecha_sacramento=date(1975, 1, 1),
        persona=Persona.objects.create(nombres="X", apellido_paterno="Y"),
    )  # fmt: skip
    subir(
        cliente,
        "anadir_excel_confirmacion",
        parroquia,
        xlsx([CONF, CONF2], ENCABEZADOS_CONFIRMACION),
        libro=1,
    )
    carga = CargaMasiva.objects.get()
    assert (carga.resumen["nuevas"], carga.resumen["omitidas"]) == (1, 1)


def test_con_errores_no_se_guarda_nada_en_matrimonio(cliente, parroquia):
    mala = list(MAT2)
    mala[2] = "fecha rara"
    subir(cliente, "anadir_excel_matrimonio", parroquia, xlsx([MAT, mala], ENCABEZADOS_MATRIMONIO))
    carga = CargaMasiva.objects.get()
    html = cliente.get(reverse("anadir_excel_carga", args=[carga.pk])).content.decode()
    assert "No se puede guardar todavía" in html and "Fila <strong>3</strong>" in html
    cliente.post(reverse("anadir_excel_confirmar", args=[carga.pk]))
    assert not PartidaMatrimonio.objects.exists()


def test_la_planilla_de_otro_sacramento_se_explica(cliente, parroquia):
    r = subir(cliente, "anadir_excel_matrimonio", parroquia, excel.generar_plantilla("BAUTISMO"))
    assert r.status_code == 200 and "no coinciden con la plantilla" in r.content.decode()
    assert not CargaMasiva.objects.exists()


def test_la_carga_de_matrimonios_es_solo_de_quien_la_subio(cliente, parroquia):
    subir(cliente, "anadir_excel_matrimonio", parroquia, xlsx([MAT], ENCABEZADOS_MATRIMONIO))
    carga = CargaMasiva.objects.get()
    ajeno = Client()
    ajeno.force_login(usuario_con_rol("Secretaría", parroquia))
    assert ajeno.get(reverse("anadir_excel_carga", args=[carga.pk])).status_code == 404
    assert ajeno.post(reverse("anadir_excel_confirmar", args=[carga.pk])).status_code == 404


def test_cancelar_vuelve_al_formulario_del_sacramento(cliente, parroquia):
    subir(cliente, "anadir_excel_matrimonio", parroquia, xlsx([MAT], ENCABEZADOS_MATRIMONIO))
    r = cliente.post(reverse("anadir_excel_cancelar", args=[CargaMasiva.objects.get().pk]))
    assert r["Location"] == reverse("anadir_matrimonio")


# --- botón «Agregar masivo» en cada opción ---------------------------------------------------------


@pytest.mark.parametrize(
    "formulario,destino",
    [
        ("anadir_bautizo", "anadir_excel"),
        ("anadir_confirmacion", "anadir_excel_confirmacion"),
        ("anadir_matrimonio", "anadir_excel_matrimonio"),
    ],
)
def test_cada_formulario_ofrece_agregar_masivo(cliente, formulario, destino):
    html = cliente.get(reverse(formulario)).content.decode()
    assert "Agregar masivo (Excel)" in html and f'href="{reverse(destino)}"' in html
    assert html.index("Agregar masivo") < html.index(
        "Guardar registro"
    )  # visible arriba, antes del formulario


@pytest.mark.parametrize(
    "url", ["anadir_excel", "anadir_excel_confirmacion", "anadir_excel_matrimonio"]
)
def test_la_pantalla_de_carga_explica_los_pasos(cliente, url):
    html = cliente.get(reverse(url)).content.decode()
    assert (
        "Paso 1" in html and "Paso 2" in html and "Paso 3" in html and "Descargar plantilla" in html
    )
    assert "<strong>" in html and "style=" not in html


def test_el_administrador_del_sistema_no_puede_cargar(client):
    client.force_login(usuario_con_rol("Administrador del sistema"))
    assert client.get(reverse("anadir_excel_matrimonio")).status_code == 403
    assert client.get(reverse("anadir_excel_plantilla_confirmacion")).status_code == 403
