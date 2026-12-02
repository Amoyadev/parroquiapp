import json
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import pytest
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.test import Client, RequestFactory
from django.urls import reverse
from django.utils import timezone

from apps.auditoria.models import EventoAuditoria
from apps.auditoria.servicios import dispositivo, ip_parcial, origen, texto_origen
from apps.clima import servicios as clima
from apps.core.middleware import SinCacheMiddleware
from apps.liturgia import servicios as liturgia
from apps.territorial.models import Parroquia
from tests.factories import UsuarioFactory
from tests.test_liturgia import XML

RAIZ = Path(__file__).resolve().parent.parent
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Version/17.0 Mobile/15E148 Safari/604.1"
WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
CLAVE = "clave-larga-123"

pytestmark = pytest.mark.django_db


def clima_json():
    return json.dumps(
        {
            "current": {
                "temperature_2m": 20.1,
                "apparent_temperature": 21.5,
                "weather_code": 0,
                "is_day": 1,
            }
        }
    ).encode()


@pytest.fixture(autouse=True)
def _limpio():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def externos(settings):
    """Activa clima y liturgia con respuestas simuladas, y ubica la parroquia pública."""
    settings.CLIMA_HABILITADO = True
    settings.LITURGIA_HABILITADA = True
    Parroquia.objects.filter(codigo="SAS").update(
        comuna="Recoleta",
        region="Región Metropolitana",
        latitud=Decimal("-33.4064"),
        longitud=Decimal("-70.6395"),
    )
    with (
        patch.object(clima, "_descargar", return_value=clima_json()),
        patch.object(liturgia, "_descargar", side_effect=lambda f, tipo="xml": XML),
    ):
        yield


def ingresar(cliente, usuario="ana", **cabeceras):
    return cliente.post(reverse("login"), {"username": usuario, "password": CLAVE}, **cabeceras)


# --- pantalla de ingreso ---------------------------------------------------------------------------


def test_el_ingreso_ya_no_dice_la_frase_y_muestra_clima_y_liturgia(client, externos):
    html = client.get(reverse("login")).content.decode()
    assert "Custodiando la memoria" not in html
    assert "20°C" in html and "Soleado" in html and "Recoleta - Región Metropolitana" in html
    assert "Miércoles de la 1a semana de Adviento" in html and "Santo del día: San Habacuc" in html
    assert "Evangelio: Mt 15,29-37." in html and "bi-sun" in html


def test_sin_los_servicios_externos_el_ingreso_funciona_igual(client, settings):
    settings.CLIMA_HABILITADO = settings.LITURGIA_HABILITADA = False
    r = client.get(reverse("login"))
    html = r.content.decode()
    assert r.status_code == 200 and "Custodiando" not in html and "login-clima" not in html
    assert "Parroquia San Alberto de Sicilia" in html and "Ingresar" in html


def test_si_fallan_los_proveedores_el_ingreso_funciona(client, settings):
    settings.CLIMA_HABILITADO = settings.LITURGIA_HABILITADA = True
    with (
        patch.object(clima, "_descargar", side_effect=OSError),
        patch.object(liturgia, "_descargar", side_effect=OSError),
    ):
        r = client.get(reverse("login"))
    assert r.status_code == 200 and "login-clima" not in r.content.decode()


def test_el_ingreso_no_crea_sesion_ni_depende_de_ella(client, externos):
    client.get(reverse("login"))
    assert "sessionid" not in client.cookies and Session.objects.count() == 0
    otro = Client()
    a = client.get(reverse("login")).content.decode()
    b = otro.get(reverse("login")).content.decode()
    quitar = lambda h: "".join(  # noqa: E731
        linea
        for linea in h.splitlines()
        if "csrfmiddlewaretoken" not in linea and "csrf-token" not in linea
    )
    assert quitar(a) == quitar(b)  # la información es la misma para cualquier visitante


def test_la_info_publica_no_trae_datos_de_personas(client, externos):
    UsuarioFactory(username="secreto", first_name="Nombre Privado")
    html = client.get(reverse("login")).content.decode()
    assert "Nombre Privado" not in html and "secreto" not in html


def test_el_bloqueo_tambien_muestra_la_info(client, externos, settings):
    UsuarioFactory(username="ana", password=CLAVE)
    for _ in range(5):
        client.post(reverse("login"), {"username": "ana", "password": "mala"})
    r = client.post(reverse("login"), {"username": "ana", "password": "mala"})
    assert r.status_code == 403 and "Demasiados intentos" in r.content.decode()


# --- nada se guarda en el navegador ------------------------------------------------------------------


@pytest.mark.parametrize("nombre", ["login", "inicio", "anadir", "informacion"])
def test_las_paginas_no_se_guardan_en_el_navegador(client, nombre):
    from tests.factories import usuario_con_rol

    client.force_login(usuario_con_rol("Secretaría"))
    r = client.get(reverse(nombre))
    assert "no-store" in r["Cache-Control"] and "no-cache" in r["Cache-Control"]
    assert "Cookie" in r["Vary"]


def test_el_ingreso_tampoco_se_guarda(client):
    r = client.get(reverse("login"))
    assert "no-store" in r["Cache-Control"]


def test_los_estaticos_no_pasan_por_el_filtro_sin_cache():
    pedido = RequestFactory().get("/static/css/app.css")
    from django.http import HttpResponse

    respuesta = SinCacheMiddleware(lambda r: HttpResponse("x"))(pedido)
    assert "Cache-Control" not in respuesta


# --- mantener la sesión mientras se trabaja ---------------------------------------------------------


def test_mantener_sesion_responde_204_y_renueva_el_vencimiento(client):
    UsuarioFactory(username="ana", password=CLAVE)
    ingresar(client)
    Session.objects.update(expire_date=timezone.now() + timedelta(minutes=1))
    r = client.post(reverse("mantener_sesion"))
    assert r.status_code == 204
    restante = Session.objects.get().expire_date - timezone.now()
    assert restante > timedelta(minutes=10)  # volvió a ~15 minutos


def test_mantener_sesion_solo_por_post_con_csrf_y_con_sesion(client, db):
    assert client.get(reverse("mantener_sesion")).status_code in (302, 405)
    anonimo = client.post(reverse("mantener_sesion"))
    assert anonimo.status_code == 302 and anonimo["Location"].startswith("/login/")
    usuario = UsuarioFactory(username="ana", password=CLAVE)
    estricto = Client(enforce_csrf_checks=True)
    estricto.force_login(usuario)
    assert estricto.post(reverse("mantener_sesion")).status_code == 403
    sesion = Client()
    sesion.force_login(usuario)
    assert sesion.get(reverse("mantener_sesion")).status_code == 405


def test_la_pagina_trae_lo_necesario_para_el_aviso(client):
    client.force_login(UsuarioFactory())
    html = client.get(reverse("inicio")).content.decode()
    assert 'name="csrf-token"' in html and 'data-sesion-segundos="900"' in html
    assert 'id="aviso-sesion"' in html and "js/sesion.js" in html and "hidden" in html
    assert f'data-sesion-url="{reverse("mantener_sesion")}"' in html


def test_el_script_de_sesion_renueva_solo_con_actividad_y_es_seguro():
    js = (RAIZ / "static" / "js" / "sesion.js").read_text(encoding="utf-8")
    assert "innerHTML" not in js and "eval(" not in js and "textContent" in js
    for evento in ("keydown", "input", "pointerdown", "scroll"):
        assert evento in js
    assert "actividadPendiente" in js and "AVISAR_ANTES" in js and "RENOVAR_CADA" in js
    assert "htmx:afterRequest" in js and "r.redirected" in js


# --- desde dónde se ingresa -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "ua,esperado",
    [
        (IPHONE, "iPhone · Safari"),
        (WINDOWS, "Windows · Chrome"),
        ("Mozilla/5.0 (Linux; Android 13) Chrome/120.0 Mobile Safari/537.36", "Android · Chrome"),
        (
            "Mozilla/5.0 (X11; Linux x86_64; rv:120.0) Gecko/20100101 Firefox/120.0",
            "Linux · Firefox",
        ),
        ("Mozilla/5.0 (Windows NT 10.0) Chrome/120.0 Safari/537.36 Edg/120.0", "Windows · Edge"),
        ("", "Dispositivo desconocido"),
        ("curl/8.0", "Dispositivo desconocido"),
    ],
)
def test_dispositivo(ua, esperado):
    assert dispositivo(ua) == esperado


@pytest.mark.parametrize(
    "ip,esperado",
    [
        ("190.21.33.44", "190.21.x.x"),
        ("2800:300:6c10:1234::1", "2800:300:6c10:x:x"),
        ("", ""),
        (None, ""),
        ("raro", ""),
    ],
)
def test_ip_parcial(ip, esperado):
    assert ip_parcial(ip) == esperado


def test_el_origen_usa_las_cabeceras_de_cloudflare_y_las_limpia():
    pedido = RequestFactory().get(
        "/",
        HTTP_CF_IPCOUNTRY="cl",
        HTTP_CF_IPCITY="<script>Santiago</script>",
        HTTP_CF_REGION="RM",
        HTTP_USER_AGENT=IPHONE,
    )
    o = origen(pedido)
    assert (
        o["pais"] == "CL"
        and "<" not in o["ciudad"]
        and ">" not in o["ciudad"]
        and o["dispositivo"] == "iPhone · Safari"
    )
    largo = origen(RequestFactory().get("/", HTTP_CF_IPCITY="x" * 500))
    assert len(largo["ciudad"]) == 80
    assert origen(RequestFactory().get("/", HTTP_CF_IPCOUNTRY="C1"))["pais"] == ""
    assert origen(RequestFactory().get("/"))["ciudad"] == ""


def test_el_ingreso_queda_registrado_con_su_origen(client):
    UsuarioFactory(username="ana", password=CLAVE)
    ingresar(
        client,
        HTTP_CF_IPCOUNTRY="CL",
        HTTP_CF_IPCITY="Santiago",
        HTTP_USER_AGENT=IPHONE,
        REMOTE_ADDR="190.21.33.44",
    )
    evento = EventoAuditoria.objects.get(tipo="LOGIN_OK")
    assert evento.detalle["origen"] == {
        "pais": "CL",
        "ciudad": "Santiago",
        "region": "",
        "dispositivo": "iPhone · Safari",
    }
    assert evento.ip == "190.21.33.44"
    assert texto_origen(evento) == "Santiago, Chile · iPhone · Safari · IP 190.21.x.x"


def test_el_intento_fallido_tambien_guarda_el_origen(client):
    UsuarioFactory(username="ana", password=CLAVE)
    client.post(
        reverse("login"),
        {"username": "ana", "password": "mala"},
        HTTP_CF_IPCOUNTRY="AR",
        HTTP_USER_AGENT=WINDOWS,
    )
    evento = EventoAuditoria.objects.get(tipo="LOGIN_FALLIDO")
    assert (
        evento.detalle["origen"]["pais"] == "AR"
        and evento.detalle["origen"]["dispositivo"] == "Windows · Chrome"
    )


def test_el_inicio_muestra_desde_donde_se_ingreso_solo_en_desarrollo(client, settings):
    settings.DEBUG = True
    UsuarioFactory(username="ana", password=CLAVE)
    ingresar(
        client,
        HTTP_CF_IPCOUNTRY="CL",
        HTTP_CF_IPCITY="Valparaíso",
        HTTP_USER_AGENT=WINDOWS,
        REMOTE_ADDR="10.9.8.7",
    )
    html = client.get(reverse("inicio")).content.decode()
    assert (
        "Ingresó desde <strong>Valparaíso, Chile · Windows · Chrome" in html
        and "Ingreso anterior" not in html
    )
    client.post(reverse("logout"))
    ingresar(
        client,
        HTTP_CF_IPCOUNTRY="CL",
        HTTP_CF_IPCITY="Santiago",
        HTTP_USER_AGENT=IPHONE,
        REMOTE_ADDR="190.21.33.44",
    )
    html = client.get(reverse("inicio")).content.decode()
    assert "Ingresó desde <strong>Santiago, Chile · iPhone · Safari" in html
    assert (
        "Ingreso anterior:" in html
        and "Valparaíso, Chile · Windows · Chrome" in html
        and "10.9.x.x" in html
    )


def test_el_origen_en_pantalla_se_escapa(client):
    UsuarioFactory(username="ana", password=CLAVE)
    ingresar(client, HTTP_CF_IPCITY="<b>X</b>")
    html = client.get(reverse("inicio")).content.decode()
    assert "<b>X</b>" not in html


def test_el_inicio_publico_no_muestra_el_origen_del_ingreso(client, settings):
    settings.DEBUG = False
    UsuarioFactory(username="ana", password=CLAVE)
    ingresar(client, HTTP_CF_IPCOUNTRY="CL", HTTP_USER_AGENT=WINDOWS)
    html = client.get(reverse("inicio")).content.decode()
    assert "Ingresó desde" not in html and "Ingreso anterior" not in html
