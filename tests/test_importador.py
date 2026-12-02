from io import StringIO
from pathlib import Path

import pytest
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.auditoria.models import EventoAuditoria
from apps.sacramentos.importacion import agrupar_registros, parsear_texto, separar_nombre
from apps.sacramentos.models import Libro, Participante, Partida, PartidaBautismo, Persona

MUESTRA = Path(settings.BASE_DIR) / "data" / "muestras" / "bautizos_1929_1930.tsv"
requiere_muestra = pytest.mark.skipif(not MUESTRA.exists(), reason="data/muestras no disponible")

ENCABEZADO = "N.º\tFecha de Bautismo\tNombre del Bautizado\tPadres\tPadrinos\tSacerdote\n"
TSV = (
    ENCABEZADO
    + "1\t05/01/1929\tJuan Carlos Soto Valdés\tManuel Soto y Rosa Valdés\tPedro Rojas y Elena Silva\tPbro. Luis Araya\n"
    + "2\t12/01/1929\tLucía del Carmen Lara Pinto\tJosé Lara y Ana Pinto\tLuis Díaz y Marta Cruz\tPbro. Luis Araya\n"
    + "3\t19/01/1929\tPedro Antonio González Vera\tAntonio González y Julia Vera\tLuis Castro y Marta Reyes\n"
    + "Pbro. Luis Araya\n"
    + "4\t26/01/1930\tTeresa de Jesús Castro Palma\tOlga Palma\tJuan y Rosa y Pedro\tPbro. Manuel Vega\n"
)


@pytest.fixture
def sas(db):
    from apps.territorial.models import Parroquia

    return Parroquia.objects.get(codigo="SAS")


def test_linea_de_continuacion_se_une_al_registro_anterior():
    registros = agrupar_registros(TSV)
    assert [n for n, _ in registros] == [2, 3, 4, 6]  # la línea 5 es continuación del 4
    assert registros[2][1].endswith("Luis Castro y Marta Reyes\tPbro. Luis Araya")
    assert registros[0][1].count("\t") == 5


def test_el_encabezado_se_descarta():
    assert all(not r.startswith("N.º") for _, r in agrupar_registros(TSV))


def test_parseo_nombres_padres_y_sacerdote():
    filas, errores = parsear_texto(TSV)
    assert errores == [] and len(filas) == 4
    f1, f2, f3, f4 = filas
    assert (f1.nombres, f1.apellido_paterno, f1.apellido_materno) == (
        "Juan Carlos",
        "Soto",
        "Valdés",
    )
    assert (f2.nombres, f2.apellido_paterno, f2.apellido_materno) == (
        "Lucía del Carmen",
        "Lara",
        "Pinto",
    )
    assert f3.sacerdote == "Pbro. Luis Araya"
    assert f1.padres == ["Manuel Soto", "Rosa Valdés"]
    assert f4.nombres == "Teresa de Jesús"
    assert f4.padres == ["Olga Palma"] and any("padres" in a for a in f4.advertencias)
    assert any("padrinos" in a for a in f4.advertencias)  # tres nombres


def test_nombre_con_pocos_tokens_advierte():
    assert separar_nombre("Ana Soto")[3] and separar_nombre("Ana")[3]
    assert separar_nombre("Ana Soto Díaz")[3] is None


def test_errores_de_fila():
    filas, errores = parsear_texto(
        ENCABEZADO
        + "1\t31/02/1929\tA B C\tX y Y\tZ y W\tP\n"
        + "2\t01/01/1929\tA B C\n"
        + "3\t01/01/1929\tA B C\tX y Y\tZ y W\tP\n"
        + "3\t02/01/1929\tA B C\tX y Y\tZ y W\tP\n"
    )
    assert [n for n, _ in errores] == [2, 3, 5]
    assert len(filas) == 1


@pytest.mark.django_db
def test_importa_y_es_idempotente(sas, tmp_path):
    archivo = tmp_path / "m.tsv"
    archivo.write_text(TSV, encoding="utf-8")
    call_command("importar_bautizos", str(archivo), parroquia="SAS", libro=1, stdout=StringIO())
    assert PartidaBautismo.objects.count() == 4
    libro = Libro.objects.get(parroquia=sas, numero=1)
    assert (libro.anio_inicio, libro.anio_fin, libro.es_demo) == (1929, 1930, True)
    p = PartidaBautismo.objects.get(numero_partida=1)
    assert p.estado == Partida.Estado.BORRADOR and p.es_demo and p.folio is None
    assert (
        p.creado_por is None and p.nombre_padre == "Manuel Soto" and p.nombre_madre == "Rosa Valdés"
    )
    assert Persona.objects.get(pk=p.persona_id).rut is None

    salida = StringIO()
    call_command("importar_bautizos", str(archivo), parroquia="SAS", libro=1, stdout=salida)
    assert PartidaBautismo.objects.count() == 4
    assert "Omitidas (ya existían):  4" in salida.getvalue()


@pytest.mark.django_db
def test_dry_run_no_escribe(sas, tmp_path):
    archivo = tmp_path / "m.tsv"
    archivo.write_text(TSV, encoding="utf-8")
    salida = StringIO()
    call_command(
        "importar_bautizos", str(archivo), parroquia="SAS", libro=1, dry_run=True, stdout=salida
    )
    assert Partida.objects.count() == 0 and Libro.objects.count() == 0
    assert not EventoAuditoria.objects.filter(tipo="CAMBIO_DATOS").exists()
    assert "SIMULACIÓN" in salida.getvalue() and "Advertencia" in salida.getvalue()


@pytest.mark.django_db
def test_error_aborta_todo(sas, tmp_path):
    archivo = tmp_path / "m.tsv"
    archivo.write_text(TSV + "5\tfecha-mala\tA B C\tX y Y\tZ y W\tP\n", encoding="utf-8")
    with pytest.raises(CommandError):
        call_command("importar_bautizos", str(archivo), parroquia="SAS", libro=1, stderr=StringIO())
    assert Partida.objects.count() == 0


@pytest.mark.django_db
def test_parroquia_inexistente(tmp_path):
    archivo = tmp_path / "m.tsv"
    archivo.write_text(TSV, encoding="utf-8")
    with pytest.raises(CommandError):
        call_command("importar_bautizos", str(archivo), parroquia="NOPE", libro=1)


@pytest.mark.django_db
@requiere_muestra
def test_muestra_real_de_74_partidas(sas):
    args = (str(MUESTRA),)
    call_command("importar_bautizos", *args, parroquia="SAS", libro=1, stdout=StringIO())
    assert PartidaBautismo.objects.count() == 74
    assert Participante.objects.filter(rol__in=["PADRE", "MADRE"]).count() == 148
    assert Participante.objects.filter(rol__in=["PADRINO", "MADRINA"]).count() == 148
    assert PartidaBautismo.objects.get(numero_partida=3).ministro == "Pbro. Luis Araya"
    assert PartidaBautismo.objects.get(numero_partida=3).libro.numero == 1

    evento = EventoAuditoria.objects.get(tipo="CAMBIO_DATOS")
    assert evento.detalle["partidas_creadas"] == 74 and evento.usuario is None
    assert "Soto" not in str(evento.detalle)  # solo conteos, sin datos personales

    salida = StringIO()
    call_command("importar_bautizos", *args, parroquia="SAS", libro=1, stdout=salida)
    assert PartidaBautismo.objects.count() == 74
    assert "Omitidas (ya existían):  74" in salida.getvalue()
    assert EventoAuditoria.objects.filter(tipo="CAMBIO_DATOS").count() == 1


@pytest.mark.django_db
@requiere_muestra
def test_seed_reset_limpia_lo_importado(sas, monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", "clave-demo-de-prueba")
    call_command("importar_bautizos", str(MUESTRA), parroquia="SAS", libro=1, stdout=StringIO())
    call_command("seed_demo", partidas=10, reset=True, stdout=StringIO())
    assert not Partida.objects.filter(libro__numero=1, libro__parroquia=sas).exists()
