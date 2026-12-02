import pytest
from django.contrib.auth.models import Group
from django.urls import URLPattern, URLResolver, get_resolver

from tests.factories import UsuarioFactory

PUBLICAS = ("login/", "health/")


def _rutas(patrones, prefijo=""):
    """Recorre el resolvedor y devuelve las rutas sin parámetros."""
    for patron in patrones:
        ruta = prefijo + str(patron.pattern)
        if isinstance(patron, URLResolver):
            yield from _rutas(patron.url_patterns, ruta)
        elif isinstance(patron, URLPattern) and not any(c in ruta for c in "<^$()[]\\"):
            yield "/" + ruta


RUTAS_PRIVADAS = sorted(
    {r for r in _rutas(get_resolver().url_patterns) if r.lstrip("/") not in PUBLICAS}
)


def test_hay_rutas_privadas_para_probar():
    assert "/" in RUTAS_PRIVADAS and len(RUTAS_PRIVADAS) > 5


@pytest.mark.django_db
@pytest.mark.parametrize("ruta", [*RUTAS_PRIVADAS, "/no-existe/"])
def test_anonimo_es_redirigido_al_login(client, ruta):
    respuesta = client.get(ruta)
    assert respuesta.status_code == 302
    assert respuesta["Location"].startswith("/login/")


@pytest.mark.django_db
@pytest.mark.parametrize("ruta", ["/login/", "/health/"])
def test_rutas_publicas(client, ruta):
    assert client.get(ruta).status_code == 200


@pytest.mark.django_db
def test_login_ok_lleva_al_inicio(client):
    UsuarioFactory(username="ana", password="clave-larga-123")
    respuesta = client.post("/login/", {"username": "ana", "password": "clave-larga-123"})
    assert respuesta.status_code == 302 and respuesta["Location"] == "/"
    assert client.get("/").status_code == 200


@pytest.mark.django_db
def test_login_error_es_generico(client):
    UsuarioFactory(username="ana", password="clave-larga-123")
    malo_clave = client.post("/login/", {"username": "ana", "password": "otra"})
    malo_usuario = client.post("/login/", {"username": "nadie", "password": "otra"})
    for r in (malo_clave, malo_usuario):
        assert "Usuario o contraseña incorrectos." in r.content.decode()


@pytest.mark.django_db
def test_login_muestra_textos_requeridos(client):
    html = client.get("/login/").content.decode()
    assert "Parroquia San Alberto de Sicilia" in html
    assert "Registro Sacramental" in html
    plano = html.replace("<br>", " ").replace("\n", " ")
    assert "Acceso exclusivo para personal autorizado. " in plano
    assert "Toda actividad queda registrada." in plano


@pytest.mark.django_db
def test_logout_solo_por_post(client):
    client.force_login(UsuarioFactory(username="ana"))
    assert client.get("/salir/").status_code == 405
    assert client.post("/salir/").status_code == 302
    assert client.get("/").status_code == 302


def test_grupos_de_roles_existen(db):
    nombres = set(Group.objects.values_list("name", flat=True))
    assert {"Administrador del sistema", "Párroco", "Secretaría", "Digitador"} <= nombres


@pytest.mark.django_db
def test_sin_html_inline(client):
    client.force_login(UsuarioFactory(username="ana"))
    html = client.get("/").content.decode() + client.get("/login/").content.decode()
    assert "style=" not in html and "onclick=" not in html
    assert "<script>" not in html


@pytest.mark.django_db
def test_htmx_sin_sesion_redirige_a_pagina_completa_y_no_inserta_el_login(client):
    """Sesión vencida durante una búsqueda parcial: HX-Redirect, nunca el login dentro del panel."""
    r = client.get("/bautizos/?q=moya", headers={"HX-Request": "true"})
    assert r.status_code == 200 and r.content == b""
    assert r["HX-Redirect"].startswith("/login/?next=/bautizos/")
    assert "<form" not in r.content.decode()


@pytest.mark.django_db
def test_htmx_con_sesion_vencida_tambien_redirige(client):
    client.force_login(UsuarioFactory(username="ana"))
    client.logout()
    r = client.get("/matrimonio/?q=moya", headers={"HX-Request": "true"})
    assert r["HX-Redirect"].startswith("/login/?next=/matrimonio/")


@pytest.mark.django_db
def test_sin_htmx_sigue_siendo_302(client):
    r = client.get("/bautizos/?q=moya")
    assert r.status_code == 302 and "HX-Redirect" not in r
