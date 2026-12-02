from datetime import date
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

from apps.liturgia import servicios
from apps.liturgia.models import LecturaDia
from tests.factories import UsuarioFactory

XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<data-set><evangelizo>
<saint><![CDATA[San Habacuc (A.T.)]]></saint>
<litugic_t><![CDATA[Miércoles de la 1a semana de Adviento]]></litugic_t>
<reading_text1_lt><![CDATA[Libro de Isaías <font dir="ltr">25,6-10a.</font>]]></reading_text1_lt>
<reading_text1_st><![CDATA[Is 25,6-10a.]]></reading_text1_st>
<reading_text1><![CDATA[En aquel día:
El Señor <b>de los ejércitos</b><br />ofrecerá a todos los pueblos]]></reading_text1>
<reading_text2_lt><![CDATA[Salmo 23(22)]]></reading_text2_lt>
<reading_text2_st><![CDATA[Ps 23(22)]]></reading_text2_st>
<reading_text2><![CDATA[El Señor es mi pastor, nada me puede faltar.]]></reading_text2>
<reading_text3><![CDATA[]]></reading_text3>
<reading_gospel_lt><![CDATA[Evangelio según San Mateo <font dir="ltr">15,29-37.</font>]]></reading_gospel_lt>
<reading_gospel_st><![CDATA[Mt 15,29-37.]]></reading_gospel_st>
<reading_gospel><![CDATA[Jesús llegó a orillas del mar de Galilea y, subiendo a la montaña, se sentó. Una gran multitud acudió a él, llevando paralíticos, lisiados, ciegos, mudos y muchos otros enfermos. Los pusieron a sus pies y él los curó. La multitud se admiraba al ver que los mudos hablaban.]]></reading_gospel>
<comment_t><![CDATA["Siento compasión por esta multitud"]]></comment_t>
<comment_a><![CDATA[Orígenes]]></comment_a>
<comment><![CDATA[La Escritura inspirada lo dice.]]></comment>
</evangelizo></data-set>""".encode()

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _activa(settings):
    settings.LITURGIA_HABILITADA = True
    cache.clear()
    yield
    cache.clear()


def test_parsear_extrae_lecturas_en_orden_y_texto_plano():
    d = servicios.parsear(XML)
    assert d["titulo_liturgico"] == "Miércoles de la 1a semana de Adviento"
    assert d["santo"] == "San Habacuc (A.T.)"
    assert [x["etiqueta"] for x in d["lecturas"]] == ["Primera lectura", "Salmo", "Evangelio"]
    primera = d["lecturas"][0]
    assert primera["titulo"] == "Libro de Isaías 25,6-10a." and primera["cita"] == "Is 25,6-10a."
    assert "<" not in primera["texto"] and "ofrecerá" in primera["texto"]
    evangelio = d["lecturas"][-1]
    assert evangelio["es_evangelio"] and evangelio["cita"] == "Mt 15,29-37."
    assert 0 < len(evangelio["extracto"]) <= 232 and evangelio["extracto"].endswith(".")
    assert d["reflexion"]["autor"] == "Orígenes"


def test_se_pide_al_proveedor_una_sola_vez_por_dia():
    with patch.object(servicios, "_descargar", return_value=XML) as pedir:
        primera = servicios.obtener_lectura(date(2026, 12, 2))
        segunda = servicios.obtener_lectura(date(2026, 12, 2))
    assert primera == segunda and pedir.call_count == 1
    assert LecturaDia.objects.filter(fecha=date(2026, 12, 2)).count() == 1


@pytest.mark.parametrize(
    "falla",
    [OSError("sin red"), servicios.FeedNoDisponible("x"), b"no es xml", b"<data-set></data-set>"],
)
def test_si_el_proveedor_falla_devuelve_none_y_no_reintenta_enseguida(falla):
    efecto = falla if isinstance(falla, Exception) else None
    retorno = None if efecto else falla
    with patch.object(servicios, "_descargar", side_effect=efecto, return_value=retorno) as pedir:
        assert servicios.obtener_lectura(date(2026, 12, 2)) is None
        assert servicios.obtener_lectura(date(2026, 12, 2)) is None
    assert pedir.call_count == 1  # el fallo se recuerda unos minutos
    assert not LecturaDia.objects.exists()


def test_rechaza_xml_con_entidades_maliciosas():
    bomba = (
        b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;">]><x>&b;</x>'
    )
    with patch.object(servicios, "_descargar", return_value=bomba):
        assert servicios.obtener_lectura(date(2026, 12, 2)) is None


def test_deshabilitada_no_consulta(settings):
    settings.LITURGIA_HABILITADA = False
    with patch.object(servicios, "_descargar") as pedir:
        assert servicios.obtener_lectura(date(2026, 12, 2)) is None
    pedir.assert_not_called()


def test_limpiar_quita_html_y_conserva_saltos():
    assert (
        servicios.limpiar("a<br />b <font dir='ltr'>c</font>\n\n\n\nd &amp; e") == "a\nb c\n\nd & e"
    )


def test_url_del_proveedor_debe_ser_https(settings):
    settings.LITURGIA_URL = "http://feed.evangelizo.org/v2/reader.php"
    with pytest.raises(servicios.FeedNoDisponible):
        servicios._descargar(date(2026, 12, 2))


@pytest.mark.parametrize(
    "carga",
    ["<script>alert(1)</script>", "&lt;script&gt;alert(1)&lt;/script&gt;"],
    ids=["etiqueta_real", "etiqueta_como_entidad"],
)
def test_inicio_muestra_la_lectura_y_nunca_ejecuta_html_del_proveedor(client, carga):
    malo = XML.decode().replace("Jesús llegó", f"{carga} Jesús llegó").encode()
    client.force_login(UsuarioFactory())
    with patch.object(servicios, "_descargar", return_value=malo):
        html = client.get(reverse("inicio")).content.decode()
    assert "Miércoles de la 1a semana de Adviento" in html
    assert "Mt 15,29-37." in html and "Evangelizo.org" in html
    assert "<script>alert(1)" not in html  # ni como etiqueta real ni des-escapada


def test_inicio_sin_proveedor_sigue_funcionando(client):
    client.force_login(UsuarioFactory())
    with patch.object(servicios, "_descargar", side_effect=OSError):
        r = client.get(reverse("inicio"))
    assert r.status_code == 200 and "no está disponible" in r.content.decode()


def test_comando_actualizar_lectura():
    with patch.object(servicios, "_descargar", return_value=XML):
        call_command("actualizar_lectura", "--fecha", "2026-12-02")
    assert LecturaDia.objects.filter(fecha=date(2026, 12, 2)).exists()
    with pytest.raises(CommandError):
        call_command("actualizar_lectura", "--fecha", "no-es-fecha")
