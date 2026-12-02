from datetime import date

import pytest
from django.urls import reverse

from apps.auditoria.models import EventoAuditoria
from apps.sacramentos.busqueda import TerminoInvalido, interpretar_termino
from apps.sacramentos.models import (
    NotaMarginal,
    Participante,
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

RUT_VALIDO = "12345678-5"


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


def bautismo(parroquia, nombres="José Antonio", paterno="Pérez", materno="Soto", **extra):
    persona = PersonaFactory(
        nombres=nombres,
        apellido_paterno=paterno,
        apellido_materno=materno,
        rut=extra.pop("rut", None),
    )
    return PartidaBautismoFactory(libro=LibroFactory(parroquia=parroquia), persona=persona, **extra)


def buscar(cliente, nombre_url, **parametros):
    return cliente.get(reverse(nombre_url), parametros)


# --- interpretación del término ---------------------------------------------


@pytest.mark.parametrize(
    "termino,esperado",
    [
        ("José Pérez", ("nombre", "jose perez")),
        ("12.345.678-5", ("rut", "12345678-5")),
        ("123456785", ("rut", "12345678-5")),
        ("  MUÑOZ  ", ("nombre", "munoz")),
    ],
)
def test_interpretar_termino(termino, esperado):
    assert interpretar_termino(termino) == esperado


@pytest.mark.parametrize("termino", ["ab", "  a ", "12.345.678-9", "juan123", ""])
def test_termino_invalido(termino):
    with pytest.raises(TerminoInvalido):
        interpretar_termino(termino)


# --- búsqueda por nombre y RUT ----------------------------------------------


def test_busca_sin_tildes_ni_mayusculas(cliente, parroquia):
    bautismo(parroquia)
    html = buscar(cliente, "bautizos", q="jose PEREZ").content.decode()
    assert "José Antonio Pérez Soto" in html and "1 resultado" in html


def test_busca_solo_apellido(cliente, parroquia):
    bautismo(parroquia)
    assert "José Antonio Pérez Soto" in buscar(cliente, "bautizos", q="perez").content.decode()


def test_tolera_error_de_tipeo(cliente, parroquia):
    bautismo(parroquia, nombres="Francisco Javier", paterno="Fernández", materno="Gutiérrez")
    html = buscar(cliente, "bautizos", q="fernandes").content.decode()
    assert "Francisco Javier Fernández Gutiérrez" in html


def test_no_encontrado_muestra_mensaje(cliente, parroquia):
    bautismo(parroquia)
    assert "No se encontraron partidas" in buscar(cliente, "bautizos", q="zzzzzz").content.decode()


@pytest.mark.parametrize("escrito", ["12345678-5", "12.345.678-5", "123456785", "12345678-5 "])
def test_rut_con_o_sin_formato_encuentra_lo_mismo(cliente, parroquia, escrito):
    bautismo(parroquia, rut=RUT_VALIDO)
    html = buscar(cliente, "bautizos", q=escrito).content.decode()
    assert "José Antonio Pérez Soto" in html and "12.345.678-5" in html


def test_rut_con_digito_invalido_muestra_error(cliente, parroquia):
    bautismo(parroquia, rut=RUT_VALIDO)
    html = buscar(cliente, "bautizos", q="12.345.678-9").content.decode()
    assert "RUT inválido" in html and "José Antonio" not in html


def test_minimo_de_caracteres(cliente):
    assert "al menos 3 letras" in buscar(cliente, "bautizos", q="ab").content.decode()


def test_filtro_por_anio(cliente, parroquia):
    bautismo(parroquia, fecha_sacramento=date(1950, 1, 1))
    bautismo(parroquia, nombres="José Luis", fecha_sacramento=date(1990, 1, 1))
    html = buscar(cliente, "bautizos", q="jose", fecha_desde="1980-01-01").content.decode()
    assert "José Luis" in html and "José Antonio" not in html


def test_los_sacramentos_no_se_mezclan(cliente, parroquia):
    bautismo(parroquia)
    assert "No se encontraron" in buscar(cliente, "confirmacion", q="perez").content.decode()


def test_matrimonio_busca_por_ambos_contrayentes(cliente, parroquia):
    uno = PersonaFactory(nombres="Pedro", apellido_paterno="Rojas", apellido_materno="Mena")
    dos = PersonaFactory(nombres="Carmen", apellido_paterno="Valdés", apellido_materno="Silva")
    PartidaMatrimonio.objects.create(
        libro=LibroFactory(parroquia=parroquia, tipo_sacramento="MATRIMONIO"),
        numero_partida=1,
        fecha_sacramento=date(1980, 3, 1),
        persona=uno,
        contrayente_1=uno,
        contrayente_2=dos,
    )
    for termino in ("rojas", "valdes"):
        html = buscar(cliente, "matrimonio", q=termino).content.decode()
        assert "Pedro Rojas Mena" in html and "Carmen Valdés Silva" in html


def test_resultados_paginados_a_25(cliente, parroquia):
    libro = LibroFactory(parroquia=parroquia)
    persona = PersonaFactory(nombres="Mario", apellido_paterno="Tapia")
    for n in range(1, 31):
        PartidaBautismoFactory(libro=libro, numero_partida=n, persona=persona)
    html = buscar(cliente, "bautizos", q="tapia").content.decode()
    assert "30 resultados" in html and html.count('href="/partida/') == 25
    assert "Página 1 de 2" in html
    assert (
        buscar(cliente, "bautizos", q="tapia", page=2).content.decode().count('href="/partida/')
        == 5
    )


def test_htmx_devuelve_solo_el_panel(cliente, parroquia):
    bautismo(parroquia)
    r = cliente.get(reverse("bautizos"), {"q": "perez"}, headers={"HX-Request": "true"})
    html = r.content.decode()
    assert "<html" not in html and "José Antonio Pérez Soto" in html
    assert "HX-Request" in r["Vary"]


def test_termino_se_escapa(cliente):
    html = buscar(cliente, "bautizos", q="<script>alert(1)</script>").content.decode()
    assert "<script>alert(1)</script>" not in html


# --- alcance por parroquia ----------------------------------------------------


def test_no_ve_resultados_de_otra_parroquia(cliente, parroquia):
    bautismo(parroquia)
    ajena = bautismo(ParroquiaFactory(), nombres="José Manuel", paterno="Pérez")
    html = buscar(cliente, "bautizos", q="perez").content.decode()
    assert "José Antonio" in html and "José Manuel" not in html
    assert str(ajena.pk) not in html


def test_filtro_de_parroquia_solo_ofrece_las_propias(cliente, parroquia):
    ajena = ParroquiaFactory(nombre="Parroquia Ajena")
    html = buscar(cliente, "bautizos").content.decode()
    assert parroquia.nombre in html and "Parroquia Ajena" not in html
    # Forzar la parroquia ajena por parámetro: el formulario la rechaza.
    forzado = buscar(cliente, "bautizos", q="perez", parroquia=str(ajena.pk)).content.decode()
    assert "Seleccione una opción válida" in forzado or "válida" in forzado


# --- auditoría y límite de tasa ----------------------------------------------


def test_la_busqueda_queda_auditada(cliente, secretaria, parroquia):
    bautismo(parroquia)
    buscar(cliente, "bautizos", q="perez")
    evento = EventoAuditoria.objects.get(tipo="BUSQUEDA", usuario=secretaria)
    assert evento.detalle["termino"] == "perez" and evento.detalle["resultados"] == 1
    assert evento.objeto_tipo == "BAUTISMO"


def test_busqueda_invalida_no_se_audita(cliente):
    buscar(cliente, "bautizos", q="ab")
    assert not EventoAuditoria.objects.filter(tipo="BUSQUEDA").exists()


def test_limite_de_busquedas_por_minuto(cliente, secretaria, settings):
    settings.LIMITE_BUSQUEDAS_POR_MINUTO = 3
    for _ in range(3):
        assert buscar(cliente, "bautizos", q="perez").status_code == 200
    r = buscar(cliente, "bautizos", q="perez")
    assert r.status_code == 429 and "demasiadas búsquedas" in r.content.decode()


# --- ficha ---------------------------------------------------------------------


def test_ficha_muestra_libro_folio_partida_y_notas(cliente, parroquia):
    p = bautismo(parroquia, folio="45", numero_partida=89, ministro="Pbro. Juan Morales")
    Participante.objects.create(partida=p, rol="PADRE", nombre_texto="Antonio Pérez")
    Participante.objects.create(partida=p, rol="MADRE", nombre_texto="Rosa Soto")
    Participante.objects.create(partida=p, rol="PADRINO", nombre_texto="Luis Soto")
    NotaMarginal.objects.create(
        partida=p, fecha=date(1990, 1, 11), texto="Contrajo matrimonio", tipo="MATRIMONIO"
    )
    html = cliente.get(reverse("ficha", args=[p.pk])).content.decode()
    for esperado in (
        "José Antonio Pérez Soto",
        "Libro",
        "Folio 45",
        "Partida N° 89",
        "Pbro. Juan Morales",
        "Antonio Pérez · Rosa Soto",
        "Luis Soto",
        "Contrajo matrimonio",
        "11-01-1990",
    ):
        assert esperado in html


def test_ficha_sin_folio_no_muestra_folio(cliente, parroquia):
    p = bautismo(parroquia, folio=None)
    assert "Folio" not in cliente.get(reverse("ficha", args=[p.pk])).content.decode()


def test_ficha_enlaza_otros_sacramentos_de_la_persona(cliente, parroquia):
    p = bautismo(parroquia)
    conf = PartidaConfirmacion.objects.create(
        libro=LibroFactory(parroquia=parroquia, tipo_sacramento="CONFIRMACION"),
        numero_partida=3,
        fecha_sacramento=date(1975, 5, 20),
        persona=p.persona,
    )
    html = cliente.get(reverse("ficha", args=[p.pk])).content.decode()
    assert reverse("ficha", args=[conf.pk]) in html


def test_ficha_registra_auditoria(cliente, secretaria, parroquia):
    p = bautismo(parroquia)
    cliente.get(reverse("ficha", args=[p.pk]))
    assert EventoAuditoria.objects.filter(
        tipo="VER_FICHA", usuario=secretaria, objeto_id=str(p.pk)
    ).exists()


def test_idor_ficha_de_otra_parroquia_es_404_y_queda_registrado(cliente, secretaria):
    ajena = bautismo(ParroquiaFactory())
    r = cliente.get(reverse("ficha", args=[ajena.pk]))
    assert r.status_code == 404
    assert EventoAuditoria.objects.filter(
        tipo="ACCESO_DENEGADO", usuario=secretaria, objeto_id=str(ajena.pk)
    ).exists()


def test_ficha_inexistente_es_404_sin_registrar_denegacion(cliente):
    import uuid

    assert cliente.get(reverse("ficha", args=[uuid.uuid4()])).status_code == 404
    assert not EventoAuditoria.objects.filter(tipo="ACCESO_DENEGADO").exists()


def test_ficha_anulada_no_se_muestra(cliente, parroquia):
    p = bautismo(parroquia, estado="ANULADA")
    assert cliente.get(reverse("ficha", args=[p.pk])).status_code == 404


def test_limite_de_busquedas_se_muestra_tambien_en_htmx(cliente, settings):
    """HTMX no pinta las respuestas 4xx: el aviso debe llegar con 200 para verse en el panel."""
    settings.LIMITE_BUSQUEDAS_POR_MINUTO = 1
    cliente.get(reverse("bautizos"), {"q": "perez"})
    r = cliente.get(reverse("bautizos"), {"q": "perez"}, headers={"HX-Request": "true"})
    assert r.status_code == 200 and "demasiadas búsquedas" in r.content.decode()
    assert "<html" not in r.content.decode()


def test_filtro_por_rango_de_fechas_con_calendario(cliente, parroquia):
    bautismo(parroquia, nombres="Ana", fecha_sacramento=date(1990, 3, 10))
    bautismo(parroquia, nombres="Ana Luz", fecha_sacramento=date(1990, 8, 10))
    r = buscar(cliente, "bautizos", q="ana", fecha_desde="1990-06-01", fecha_hasta="1990-12-31")
    html = r.content.decode()
    assert "Ana Luz" in html and "1 resultado" in html and 'type="date"' in html
    malo = buscar(cliente, "bautizos", q="ana", fecha_desde="1990-12-31", fecha_hasta="1990-01-01")
    assert "posterior" in malo.content.decode()
