import json
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

from apps.clima import servicios
from tests.factories import ParroquiaFactory, UsuarioFactory, usuario_con_rol


def respuesta(temp=20.1, sens=21.5, codigo=1, dia=1):
    return json.dumps(
        {
            "current": {
                "temperature_2m": temp,
                "apparent_temperature": sens,
                "weather_code": codigo,
                "is_day": dia,
            }
        }
    ).encode()


@pytest.fixture(autouse=True)
def _activo(settings):
    settings.CLIMA_HABILITADO = True
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def parroquia(db):
    return ParroquiaFactory(
        comuna="Recoleta",
        region="Región Metropolitana",
        latitud=Decimal("-33.406440"),
        longitud=Decimal("-70.639510"),
    )


# --- interpretación ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "codigo,dia,estado,icono",
    [
        (0, 1, "Soleado", "bi-sun"),
        (0, 0, "Despejado", "bi-moon-stars"),
        (2, 1, "Parcialmente nublado", "bi-cloud-sun"),
        (2, 0, "Parcialmente nublado", "bi-cloud-moon"),
        (3, 1, "Nublado", "bi-clouds"),
        (45, 1, "Neblina", "bi-cloud-fog2"),
        (63, 1, "Lluvia", "bi-cloud-rain"),
        (73, 1, "Nieve", "bi-cloud-snow"),
        (95, 1, "Tormenta eléctrica", "bi-cloud-lightning-rain"),
        (1234, 1, "Sin datos", "bi-thermometer-half"),
    ],
)
def test_estado_e_icono_segun_el_codigo(codigo, dia, estado, icono):
    clima = servicios.parsear(respuesta(codigo=codigo, dia=dia))
    assert clima["estado"] == estado and clima["icono"] == icono and clima["es_dia"] is bool(dia)


def test_temperatura_se_redondea():
    clima = servicios.parsear(respuesta(temp=20.6, sens=19.4))
    assert clima["temperatura"] == 21 and clima["sensacion"] == 19


@pytest.mark.parametrize(
    "malo",
    [
        b"no es json",
        b"{}",
        b'{"current": {}}',
        respuesta(temp=999),
        respuesta(temp="x"),
        b'{"current": {"temperature_2m": 1, "weather_code": "a"}}',
    ],
)
def test_respuestas_invalidas_se_rechazan(malo):
    with pytest.raises(servicios.ClimaNoDisponible):
        servicios.parsear(malo)


# --- consulta y caché ------------------------------------------------------------------------------


def test_se_consulta_una_vez_y_se_guarda_en_cache():
    with patch.object(servicios, "_descargar", return_value=respuesta()) as pedir:
        a = servicios.obtener_clima(-33.4064, -70.6395)
        b = servicios.obtener_clima(-33.4064, -70.6395)
    assert a == b and pedir.call_count == 1


def test_si_falla_devuelve_none_y_no_reintenta_enseguida():
    with patch.object(servicios, "_descargar", side_effect=OSError) as pedir:
        assert servicios.obtener_clima(-33.4, -70.6) is None
        assert servicios.obtener_clima(-33.4, -70.6) is None
    assert pedir.call_count == 1


def test_sin_coordenadas_o_deshabilitado_no_consulta(settings):
    with patch.object(servicios, "_descargar") as pedir:
        assert servicios.obtener_clima(None, None) is None
        settings.CLIMA_HABILITADO = False
        assert servicios.obtener_clima(-33.4, -70.6) is None
    pedir.assert_not_called()


def test_la_url_debe_ser_https(settings):
    settings.CLIMA_URL = "http://api.open-meteo.com/v1/forecast"
    with pytest.raises(servicios.ClimaNoDisponible):
        servicios._descargar(-33.4, -70.6)


def test_solo_salen_las_coordenadas_en_la_consulta(settings):
    capturada = {}

    def falsa(url):
        capturada["url"] = url
        return respuesta()

    with patch.object(servicios, "_pedir", side_effect=falsa):
        servicios._descargar(Decimal("-33.406440"), Decimal("-70.639510"))
    url = capturada["url"]
    assert (
        url.startswith("https://api.open-meteo.com/")
        and "latitude=-33.4064" in url
        and "longitude=-70.6395" in url
    )
    assert "timezone=America%2FSantiago" in url


# --- pantalla de inicio ------------------------------------------------------------------------------


@pytest.mark.django_db
def test_el_inicio_muestra_temperatura_estado_comuna_y_region(client, parroquia):
    usuario = usuario_con_rol("Secretaría", parroquia)
    client.force_login(usuario)
    with patch.object(servicios, "_descargar", return_value=respuesta(temp=20.1, codigo=1)):
        html = client.get(reverse("inicio")).content.decode()
    assert 'class="clima"' in html and "clima-movil" in html  # versión de escritorio y de celular
    assert "20<span>°C</span>" in html and "Poco nublado" in html and "Sensación 22°C" in html
    assert "Recoleta - Región Metropolitana" in html and "Open-Meteo.com" in html
    assert "bi-sun" in html and "-33.40" not in html  # las coordenadas no llegan al navegador
    assert "style=" not in html


@pytest.mark.django_db
def test_sin_ubicacion_en_la_parroquia_no_hay_cuadro(client):
    sin = ParroquiaFactory()
    client.force_login(usuario_con_rol("Secretaría", sin))
    html = client.get(reverse("inicio")).content.decode()
    assert 'class="clima"' not in html


@pytest.mark.django_db
def test_si_el_proveedor_falla_el_inicio_funciona(client, parroquia):
    client.force_login(usuario_con_rol("Secretaría", parroquia))
    with patch.object(servicios, "_descargar", side_effect=OSError):
        r = client.get(reverse("inicio"))
    assert r.status_code == 200 and 'class="clima"' not in r.content.decode()


@pytest.mark.django_db
def test_usuario_sin_parroquias_no_ve_clima(client):
    client.force_login(UsuarioFactory())
    assert 'class="clima"' not in client.get(reverse("inicio")).content.decode()


@pytest.mark.django_db
def test_la_comuna_se_escapa(client):
    p = ParroquiaFactory(
        comuna="<b>X</b>", region="R", latitud=Decimal("-33.4"), longitud=Decimal("-70.6")
    )
    client.force_login(usuario_con_rol("Secretaría", p))
    with patch.object(servicios, "_descargar", return_value=respuesta()):
        html = client.get(reverse("inicio")).content.decode()
    assert "<b>X</b>" not in html and "&lt;b&gt;X&lt;/b&gt;" in html


# --- configurar la ubicación ------------------------------------------------------------------------


def geocodificacion(*resultados):
    return json.dumps({"results": list(resultados)}).encode()


@pytest.mark.django_db
def test_configurar_clima_geocodifica_y_guarda(parroquia):
    p = ParroquiaFactory(codigo="UBI")
    datos = geocodificacion(
        {
            "name": "Recoleta",
            "country_code": "IT",
            "admin1": "Basilicata",
            "latitude": 40.2,
            "longitude": 16.6,
        },
        {
            "name": "Recoleta",
            "country_code": "CL",
            "admin1": "Región Metropolitana de Santiago de Chile",
            "latitude": -33.40644,
            "longitude": -70.63951,
        },
    )
    with patch.object(servicios, "_pedir", return_value=datos):
        call_command(
            "configurar_clima",
            "--parroquia",
            "UBI",
            "--comuna",
            "Recoleta",
            "--region",
            "Región Metropolitana",
        )
    p.refresh_from_db()
    assert (p.comuna, p.region) == ("Recoleta", "Región Metropolitana")
    assert p.latitud == Decimal("-33.406440") and p.longitud == Decimal("-70.639510")


@pytest.mark.django_db
def test_configurar_clima_errores():
    ParroquiaFactory(codigo="UBI")
    with pytest.raises(CommandError, match="No existe"):
        call_command("configurar_clima", "--parroquia", "NO", "--comuna", "X", "--region", "R")
    with patch.object(
        servicios,
        "_pedir",
        return_value=geocodificacion({"country_code": "AR", "latitude": 1, "longitude": 1}),
    ):
        with pytest.raises(CommandError, match="no se encontró"):
            call_command(
                "configurar_clima", "--parroquia", "UBI", "--comuna", "Nada", "--region", "R"
            )
    with patch.object(servicios, "_pedir", side_effect=OSError):
        with pytest.raises(CommandError, match="geocodificador"):
            call_command("configurar_clima", "--parroquia", "UBI", "--comuna", "X", "--region", "R")
