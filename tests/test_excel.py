import io
import zipfile
from datetime import date, datetime, timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from apps.auditoria.models import EventoAuditoria
from apps.core.estadisticas import registros_anadidos
from apps.sacramentos import excel
from apps.sacramentos.excel import ENCABEZADOS, ArchivoInvalido
from apps.sacramentos.models import CargaMasiva, Libro, Partida, PartidaBautismo
from tests.factories import LibroFactory, ParroquiaFactory, PartidaBautismoFactory, usuario_con_rol

pytestmark = pytest.mark.django_db

TIPO = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
OK1 = (
    1, "45", date(1929, 1, 5), "Juan Carlos Soto Valdés", None, None, None,
    "Manuel Soto y Rosa Valdés", "Pedro Rojas y Elena Silva", "Pbro. Luis Araya",
)  # fmt: skip
OK2 = (
    2.0, None, "12/01/1929", "María Teresa Rojas Muñoz", "12.345.678-5", date(1928, 12, 20),
    "Santiago", "José Rojas y Carmen Muñoz", "Carlos Pérez y Ana Díaz", "Pbro. Luis Araya",
)  # fmt: skip


def xlsx(filas, encabezado=ENCABEZADOS):
    libro = Workbook()
    hoja = libro.active
    hoja.append(list(encabezado))
    for fila in filas:
        hoja.append(list(fila))
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()


def subir(cliente, parroquia, datos, libro=1, nombre="planilla.xlsx"):
    return cliente.post(
        reverse("anadir_excel"),
        {
            "parroquia": str(parroquia.pk),
            "libro": str(libro),
            "archivo": SimpleUploadedFile(nombre, datos, content_type=TIPO),
        },
    )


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


# --- lectura de la planilla ---------------------------------------------------------------


def test_lee_filas_validas_con_fechas_de_excel_y_en_texto():
    filas, errores = excel.analizar_excel(xlsx([OK1, OK2]))
    assert errores == [] and [f.numero for f in filas] == [1, 2]
    a, b = filas
    assert a.fecha == date(1929, 1, 5) and a.folio == "45" and a.sacerdote == "Pbro. Luis Araya"
    assert (a.nombres, a.apellido_paterno, a.apellido_materno) == ("Juan Carlos", "Soto", "Valdés")
    assert a.padres == ["Manuel Soto", "Rosa Valdés"] and a.padrinos == [
        "Pedro Rojas",
        "Elena Silva",
    ]
    assert (
        b.fecha == date(1929, 1, 12)
        and b.rut == "12345678-5"
        and b.fecha_nacimiento == date(1928, 12, 20)
    )


def test_filas_vacias_se_ignoran_y_los_errores_dicen_la_fila_de_excel():
    vacia = (None,) * 10
    espacios = ("  ",) * 10
    mala = (3, None, "31/02/1929", "Pedro Díaz Vera", None, None, None, None, None, None)
    filas, errores = excel.analizar_excel(xlsx([OK1, vacia, espacios, mala]))
    assert len(filas) == 1
    assert errores == [(5, "la fecha de bautismo no es una fecha válida (use dd/mm/aaaa)")]


@pytest.mark.parametrize(
    "cambio,motivo",
    [
        ({2: None}, "falta la fecha de bautismo"),
        ({2: "no es fecha"}, "no es una fecha válida"),
        ({2: date(2999, 1, 1)}, "no puede ser futura"),
        ({2: date(1200, 1, 1)}, "anterior al año 1500"),
        ({0: "abc"}, "número de partida inválido"),
        ({0: 0}, "entre 1 y 999999"),
        ({3: None}, "falta el nombre"),
        ({4: "12.345.678-9"}, "RUT no es válido"),
        ({5: date(1990, 1, 1)}, "posterior a la de bautismo"),
        ({1: "x" * 11}, "folio es demasiado largo"),
        ({3: "Juan " + "Largo " * 40 + "Soto Valdés"}, "demasiado largo"),
    ],
    ids=["sin_fecha", "fecha_texto", "futura", "antigua", "numero_texto", "numero_cero",
         "sin_nombre", "rut", "nacimiento", "folio_largo", "nombre_largo"],
)  # fmt: skip
def test_errores_por_fila(cambio, motivo):
    fila = list(OK1)
    for i, valor in cambio.items():
        fila[i] = valor
    filas, errores = excel.analizar_excel(xlsx([fila]))
    assert filas == [] and len(errores) == 1 and motivo in errores[0][1]


def test_partida_repetida_en_la_planilla_es_error():
    filas, errores = excel.analizar_excel(xlsx([OK1, OK1]))
    assert len(filas) == 1 and "repetida" in errores[0][1] and errores[0][0] == 3


def test_una_formula_no_se_ejecuta_ni_se_toma_como_dato():
    fila = list(OK1)
    fila[3] = "=1+1"  # openpyxl la guarda como fórmula; sin valor calculado se lee vacía
    filas, errores = excel.analizar_excel(xlsx([fila]))
    assert filas == [] and "falta el nombre" in errores[0][1]


@pytest.mark.parametrize("titulo", ["N.º", "N°", "Nº", "N.", "Número"])
def test_acepta_variantes_del_titulo_de_la_primera_columna(titulo):
    filas, _ = excel.analizar_excel(xlsx([OK1], encabezado=(titulo, *ENCABEZADOS[1:])))
    assert len(filas) == 1


def test_titulos_distintos_a_la_plantilla_se_rechazan():
    malo = (
        "N.º",
        "Folio",
        "Fecha",
        "Nombre",
        "RUT",
        "Nac",
        "Lugar",
        "Padres",
        "Padrinos",
        "Sacerdote",
    )
    with pytest.raises(ArchivoInvalido, match="no coinciden con la plantilla"):
        excel.analizar_excel(xlsx([OK1], encabezado=malo))


def test_mas_de_2000_filas_se_rechaza():
    with pytest.raises(ArchivoInvalido, match="más de 2000 filas"):
        excel.analizar_excel(xlsx([(i, None, date(1929, 1, 5), f"Nombre {i} A B", None, None, None, None, None, None)
                                   for i in range(1, 2003)]))  # fmt: skip


# --- archivos que no se aceptan -----------------------------------------------------------------


def archivo(nombre, datos):
    return SimpleUploadedFile(nombre, datos, content_type=TIPO)


@pytest.mark.parametrize("nombre", ["datos.xls", "datos.csv", "datos.xlsm", "datos.pdf", "datos"])
def test_solo_se_acepta_xlsx(nombre):
    with pytest.raises(ArchivoInvalido, match=r"\.xlsx"):
        excel.validar_archivo(archivo(nombre, xlsx([OK1])))


def test_texto_con_extension_xlsx_no_es_una_planilla():
    with pytest.raises(ArchivoInvalido, match="no es una planilla"):
        excel.validar_archivo(archivo("a.xlsx", b"nombre,fecha\nJuan,2020"))


def test_archivo_demasiado_pesado():
    grande = b"PK" + b"0" * excel.MAX_BYTES
    with pytest.raises(ArchivoInvalido, match="2 MB"):
        excel.validar_archivo(archivo("a.xlsx", grande))


def _zip_con(extra_nombre, contenido):
    base = io.BytesIO(xlsx([OK1]))
    salida = io.BytesIO()
    with (
        zipfile.ZipFile(base) as origen,
        zipfile.ZipFile(salida, "w", zipfile.ZIP_DEFLATED) as destino,
    ):
        for entrada in origen.infolist():
            destino.writestr(entrada.filename, origen.read(entrada.filename))
        destino.writestr(extra_nombre, contenido)
    return salida.getvalue()


def test_bomba_de_descompresion_se_rechaza_sin_descomprimir():
    bomba = _zip_con("xl/relleno.bin", b"\0" * (excel.MAX_DESCOMPRIMIDO + 1024))
    assert len(bomba) < excel.MAX_BYTES  # pesa poco comprimida
    with pytest.raises(ArchivoInvalido, match="demasiado compleja"):
        excel.validar_archivo(archivo("a.xlsx", bomba))


def test_macros_se_rechazan():
    with pytest.raises(ArchivoInvalido, match="macros"):
        excel.validar_archivo(archivo("a.xlsx", _zip_con("xl/vbaProject.bin", b"x")))


@pytest.mark.parametrize("entrada", ["xl/workbook.xml", "xl/worksheets/sheet1.xml"])
def test_entidades_xml_maliciosas_no_se_expanden(entrada):
    """Una declaración de entidades (bomba "billion laughs" / XXE) hace fallar la lectura."""
    dtd = b'<!DOCTYPE x [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>'
    base = io.BytesIO(xlsx([OK1]))
    salida = io.BytesIO()
    with zipfile.ZipFile(base) as origen, zipfile.ZipFile(salida, "w") as destino:
        for e in origen.infolist():
            datos = origen.read(e.filename)
            if e.filename == entrada:
                # Después de la declaración <?xml ...?> si existe; si no, al principio.
                fin = datos.find(b"?>") + 2 if datos.startswith(b"<?xml") else 0
                datos = datos[:fin] + dtd + datos[fin:]
            destino.writestr(e.filename, datos)
    with pytest.raises(ArchivoInvalido):
        excel.analizar_excel(salida.getvalue())


def test_xlsx_ilegible_da_un_mensaje_claro():
    truncado = xlsx([OK1])[:200]
    with pytest.raises(ArchivoInvalido):
        excel.validar_archivo(archivo("a.xlsx", truncado))


# --- plantilla --------------------------------------------------------------------------------------


def test_plantilla_tiene_los_titulos_y_las_instrucciones():
    libro = load_workbook(io.BytesIO(excel.generar_plantilla()))
    assert libro.sheetnames == ["Bautizos", "Instrucciones"]
    assert [c.value for c in libro["Bautizos"][1]] == list(ENCABEZADOS)
    assert libro["Bautizos"]["C2"].number_format == "dd/mm/yyyy"
    assert any("una fila por cada bautizo" in str(c.value) for c in libro["Instrucciones"]["A"])


def test_plantilla_vacia_no_trae_filas():
    assert excel.analizar_excel(excel.generar_plantilla()) == ([], [])


def test_descarga_de_plantilla(cliente):
    r = cliente.get(reverse("anadir_excel_plantilla"))
    assert r.status_code == 200 and r["Content-Type"] == TIPO
    assert "plantilla_bautizos.xlsx" in r["Content-Disposition"]
    assert load_workbook(io.BytesIO(r.content)).sheetnames[0] == "Bautizos"


# --- flujo completo: subir -> revisar -> confirmar --------------------------------------------------


def test_subir_lleva_a_la_vista_previa_sin_guardar_partidas(cliente, parroquia):
    r = subir(cliente, parroquia, xlsx([OK1, OK2]))
    carga = CargaMasiva.objects.get()
    assert r.status_code == 302 and r["Location"] == reverse("anadir_excel_carga", args=[carga.pk])
    assert not PartidaBautismo.objects.exists()
    html = cliente.get(r["Location"]).content.decode()
    assert "Revise antes de guardar" in html and "Juan Carlos Soto Valdés" in html
    assert "María Teresa Rojas Muñoz" in html and "Guardar 2 registros" in html
    assert carga.resumen["nuevas"] == 2 and carga.resumen["errores"] == 0


def test_confirmar_crea_las_partidas_y_vacia_los_datos_guardados(cliente, secretaria, parroquia):
    subir(cliente, parroquia, xlsx([OK1, OK2]), libro=7)
    carga = CargaMasiva.objects.get()
    r = cliente.post(reverse("anadir_excel_confirmar", args=[carga.pk]), follow=True)
    carga.refresh_from_db()
    assert "se guardaron 2 registros como borrador" in r.content.decode()
    assert carga.estado == "APLICADA" and carga.filas == [] and carga.resumen["creadas"] == 2

    libro = Libro.objects.get()
    assert (libro.numero, libro.anio_inicio, libro.anio_fin) == (7, 1929, 1929)
    primera = PartidaBautismo.objects.get(numero_partida=1)
    assert primera.estado == Partida.Estado.BORRADOR and primera.creado_por == secretaria
    assert primera.folio == "45" and primera.persona.nombre_completo == "Juan Carlos Soto Valdés"
    assert primera.participantes.count() == 4 and primera.texto_transcrito
    segunda = PartidaBautismo.objects.get(numero_partida=2)
    assert segunda.persona.rut == "12345678-5" and segunda.lugar_nacimiento == "Santiago"


def test_la_carga_queda_auditada_solo_con_conteos(cliente, secretaria, parroquia):
    subir(cliente, parroquia, xlsx([OK1, OK2]))
    cliente.post(reverse("anadir_excel_confirmar", args=[CargaMasiva.objects.get().pk]))
    evento = EventoAuditoria.objects.get(tipo="CAMBIO_DATOS", usuario=secretaria)
    assert evento.detalle["origen"] == "excel" and evento.detalle["partidas_creadas"] == 2
    assert "Soto" not in str(evento.detalle) and "45" not in evento.detalle.values()


def test_lo_cargado_aparece_en_la_busqueda_y_en_las_estadisticas(cliente, secretaria, parroquia):
    antes = registros_anadidos(secretaria)["total"]
    subir(cliente, parroquia, xlsx([OK1, OK2]))
    cliente.post(reverse("anadir_excel_confirmar", args=[CargaMasiva.objects.get().pk]))
    assert registros_anadidos(secretaria)["total"] == antes + 2
    assert "Teresa Rojas" in cliente.get(reverse("bautizos"), {"q": "rojas"}).content.decode()


def test_confirmar_dos_veces_no_duplica(cliente, parroquia):
    subir(cliente, parroquia, xlsx([OK1]))
    url = reverse("anadir_excel_confirmar", args=[CargaMasiva.objects.get().pk])
    cliente.post(url)
    r = cliente.post(url, follow=True)
    assert PartidaBautismo.objects.count() == 1 and "ya no se puede aplicar" in r.content.decode()


def test_con_errores_no_se_puede_guardar_nada(cliente, parroquia):
    mala = list(OK2)
    mala[2] = "fecha rara"
    subir(cliente, parroquia, xlsx([OK1, mala]))
    carga = CargaMasiva.objects.get()
    html = cliente.get(reverse("anadir_excel_carga", args=[carga.pk])).content.decode()
    assert "No se puede guardar todavía" in html and "Fila <strong>3</strong>" in html
    assert "anadir_excel_confirmar" not in html and "/confirmar/" not in html
    cliente.post(reverse("anadir_excel_confirmar", args=[carga.pk]))
    assert not PartidaBautismo.objects.exists()


def test_partidas_que_ya_existen_se_omiten(cliente, parroquia):
    libro = LibroFactory(parroquia=parroquia, numero=1)
    PartidaBautismoFactory(libro=libro, numero_partida=1)
    subir(cliente, parroquia, xlsx([OK1, OK2]), libro=1)
    carga = CargaMasiva.objects.get()
    assert (carga.resumen["nuevas"], carga.resumen["omitidas"]) == (1, 1)
    cliente.post(reverse("anadir_excel_confirmar", args=[carga.pk]))
    assert PartidaBautismo.objects.count() == 2  # la existente + 1 nueva


def test_todo_existente_no_ofrece_guardar(cliente, parroquia):
    libro = LibroFactory(parroquia=parroquia, numero=1)
    PartidaBautismoFactory(libro=libro, numero_partida=1)
    subir(cliente, parroquia, xlsx([OK1]), libro=1)
    html = cliente.get(
        reverse("anadir_excel_carga", args=[CargaMasiva.objects.get().pk])
    ).content.decode()
    assert "ya existen en este libro" in html and "/confirmar/" not in html


def test_cancelar_descarta_todo(cliente, parroquia):
    subir(cliente, parroquia, xlsx([OK1]))
    carga = CargaMasiva.objects.get()
    r = cliente.post(reverse("anadir_excel_cancelar", args=[carga.pk]))
    carga.refresh_from_db()
    assert r.status_code == 302 and carga.estado == "CANCELADA" and carga.filas == []
    assert not PartidaBautismo.objects.exists()


def test_archivo_invalido_se_explica_en_la_pantalla(cliente, parroquia):
    r = subir(cliente, parroquia, b"no soy excel", nombre="planilla.xlsx")
    html = r.content.decode()
    assert (
        r.status_code == 200
        and "no es una planilla de Excel válida" in html
        and "is-invalid" in html
    )
    assert not CargaMasiva.objects.exists()


def test_planilla_sin_filas_se_explica(cliente, parroquia):
    r = subir(cliente, parroquia, excel.generar_plantilla())
    assert "no tiene filas con datos" in r.content.decode() and not CargaMasiva.objects.exists()


def test_no_se_puede_cargar_en_una_parroquia_ajena(cliente):
    r = subir(cliente, ParroquiaFactory(), xlsx([OK1]))
    assert r.status_code == 200 and not CargaMasiva.objects.exists()


# --- acceso ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "accion", ["anadir_excel_carga", "anadir_excel_confirmar", "anadir_excel_cancelar"]
)
def test_la_carga_es_solo_de_quien_la_subio(cliente, parroquia, accion):
    subir(cliente, parroquia, xlsx([OK1]))
    carga = CargaMasiva.objects.get()
    colega = Client()
    colega.force_login(usuario_con_rol("Secretaría", parroquia))  # misma parroquia, otra persona
    ajeno = Client()
    ajeno.force_login(usuario_con_rol("Secretaría", ParroquiaFactory()))
    for intruso in (colega, ajeno):
        r = (
            intruso.post(reverse(accion, args=[carga.pk]))
            if accion != "anadir_excel_carga"
            else intruso.get(reverse(accion, args=[carga.pk]))
        )
        assert r.status_code == 404
    carga.refresh_from_db()
    assert carga.estado == "PREVISUALIZADA" and not PartidaBautismo.objects.exists()
    assert (
        EventoAuditoria.objects.filter(tipo="ACCESO_DENEGADO", objeto_tipo="CargaMasiva").count()
        == 2
    )


def test_confirmar_exige_csrf(secretaria, parroquia, cliente):
    subir(cliente, parroquia, xlsx([OK1]))
    estricto = Client(enforce_csrf_checks=True)
    estricto.force_login(secretaria)
    carga = CargaMasiva.objects.get()
    assert estricto.post(reverse("anadir_excel_confirmar", args=[carga.pk])).status_code == 403
    assert not PartidaBautismo.objects.exists()


def test_el_formulario_de_bautizo_ofrece_agregar_masivo(cliente):
    html = cliente.get(reverse("anadir_bautizo")).content.decode()
    assert reverse("anadir_excel") in html and "Agregar masivo (Excel)" in html


def test_carga_grande_funciona(cliente, parroquia):
    filas = [(i, None, date(1929, 1, 5) + timedelta(days=i), f"Nombre{i} Apellido Segundo",
              None, None, None, "A Uno y B Dos", "C Tres y D Cuatro", "Pbro. X") for i in range(1, 401)]  # fmt: skip
    subir(cliente, parroquia, xlsx(filas))
    r = cliente.post(reverse("anadir_excel_confirmar", args=[CargaMasiva.objects.get().pk]))
    assert r.status_code == 302 and PartidaBautismo.objects.count() == 400


# --- mantenimiento -------------------------------------------------------------------------------------


def test_limpiar_cargas_descarta_solo_las_pendientes_antiguas(cliente, parroquia):
    subir(cliente, parroquia, xlsx([OK1]), libro=1)
    subir(cliente, parroquia, xlsx([OK2]), libro=2)
    antigua, reciente = CargaMasiva.objects.order_by("creado_en")
    CargaMasiva.objects.filter(pk=antigua.pk).update(creado_en=timezone.now() - timedelta(hours=30))
    call_command("limpiar_cargas")
    antigua.refresh_from_db()
    reciente.refresh_from_db()
    assert antigua.estado == "CANCELADA" and antigua.filas == []
    assert reciente.estado == "PREVISUALIZADA" and reciente.filas
    assert datetime.now().year >= 2026
