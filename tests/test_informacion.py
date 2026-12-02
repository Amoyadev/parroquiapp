from datetime import date
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.urls import reverse

from apps.liturgia import servicios
from apps.liturgia.models import LecturaDia
from tests.factories import UsuarioFactory, usuario_con_rol
from tests.test_liturgia import XML

pytestmark = pytest.mark.django_db

SANTOS = b"""
  <a href="/v2/display_saint.php?id=1&amp;language=SP" target="_blank">San Habacuc (A.T.)</a>
  <a href="/v2/display_saint.php?id=2&amp;language=SP" target="_blank">Beata Mar\xc3\xada \xc3\x81ngela Astorch *</a>
  <a href="/v2/display_saint.php?id=3&amp;language=SP" target="_blank">Santa Bibiana de Roma</a>
  <a href="/v2/display_saint.php?id=3&amp;language=SP" target="_blank">Santa Bibiana de Roma</a>
"""


@pytest.fixture(autouse=True)
def _activa(settings):
    settings.LITURGIA_HABILITADA = True
    cache.clear()
    yield
    cache.clear()


def _descarga(tipo_xml=XML, tipo_santos=SANTOS):
    return lambda fecha, tipo="xml": tipo_xml if tipo == "xml" else tipo_santos


def test_parsear_santos_limpia_quita_asterisco_y_repetidos():
    assert servicios.parsear_santos(SANTOS) == [
        "San Habacuc (A.T.)",
        "Beata María Ángela Astorch",
        "Santa Bibiana de Roma",
    ]


def test_parsear_santos_ignora_html_y_acota():
    crudo = "".join(
        f'<a href="x">San <b>Nombre{i}</b></a><a href="y">Santo {i}</a>' for i in range(40)
    )
    nombres = servicios.parsear_santos(crudo)
    assert len(nombres) == 15 and all("<" not in n for n in nombres)


def test_santos_se_piden_una_vez_y_se_guardan_con_la_lectura():
    with patch.object(servicios, "_descargar", side_effect=_descarga()) as pedir:
        servicios.obtener_lectura(date(2026, 12, 2))
        primera = servicios.obtener_santos(date(2026, 12, 2))
        segunda = servicios.obtener_santos(date(2026, 12, 2))
    assert primera == segunda and "Santa Bibiana de Roma" in primera
    assert pedir.call_count == 2  # una por la lectura y una por los santos
    assert LecturaDia.objects.get().santos == primera


def test_si_fallan_los_santos_devuelve_lista_vacia():
    with patch.object(servicios, "_descargar", side_effect=OSError):
        assert servicios.obtener_santos(date(2026, 12, 2)) == []


def test_pagina_requiere_sesion(client):
    r = client.get(reverse("informacion"))
    assert r.status_code == 302 and r["Location"].startswith("/login/")


def test_pagina_muestra_los_cuatro_toggles_las_fuentes_y_no_tiene_leer_mas(client):
    client.force_login(UsuarioFactory())
    with patch.object(servicios, "_descargar", side_effect=_descarga()):
        html = client.get(reverse("informacion")).content.decode()
    for titulo in (
        "Fiesta del día",
        "Meditación del día",
        "Evangelio del día",
        "Oraciones del día",
    ):
        assert titulo in html
    assert html.count('<details class="info-toggle"') == 4
    assert "Hoy celebramos a" in html and "San Habacuc (A.T.)" in html
    assert "Santa Bibiana de Roma" in html and "Evangelio según San Mateo" in html
    assert "Padre nuestro" in html and "Ángelus" in html and "Salve" in html
    assert "Leer más" not in html and "leer más" not in html
    assert "Evangelizo.org" in html


@pytest.mark.parametrize(
    "url", ["https://www.vatican.va/content/vatican/es.html", "https://es.aleteia.org/"]
)
def test_enlaces_recomendados_abren_en_pestana_nueva_y_sin_referrer(client, url):
    client.force_login(UsuarioFactory())
    html = client.get(reverse("informacion")).content.decode()
    assert f'href="{url}" target="_blank" rel="noopener noreferrer"' in html


def test_documentos_de_referencia_en_vatican(client):
    client.force_login(UsuarioFactory())
    html = client.get(reverse("informacion")).content.decode()
    assert "ESL0020/_INDEX.HTM" in html and "catechism_sp/index_sp.html" in html
    assert "Código de Derecho Canónico" in html and "Catecismo de la Iglesia Católica" in html


def test_sin_proveedor_la_pagina_funciona_con_oraciones_y_enlaces(client):
    client.force_login(UsuarioFactory())
    with patch.object(servicios, "_descargar", side_effect=OSError):
        r = client.get(reverse("informacion"))
    html = r.content.decode()
    assert r.status_code == 200 and "no está disponible" in html and "No disponible" in html
    assert "Padre nuestro" in html and "es.aleteia.org" in html


def test_contenido_del_proveedor_se_escapa(client):
    malo = (
        XML.decode()
        .replace("San Habacuc (A.T.)", "San &lt;script&gt;alert(1)&lt;/script&gt;")
        .encode()
    )
    client.force_login(UsuarioFactory())
    with patch.object(servicios, "_descargar", side_effect=_descarga(tipo_xml=malo)):
        html = client.get(reverse("informacion")).content.decode()
    assert "<script>alert(1)" not in html


def test_html_sin_estilos_ni_scripts_en_linea(client):
    client.force_login(UsuarioFactory())
    with patch.object(servicios, "_descargar", side_effect=_descarga()):
        html = client.get(reverse("informacion")).content.decode()
    assert "style=" not in html and "onclick=" not in html and "<script>" not in html


@pytest.mark.parametrize("rol", ["Administrador del sistema", "Párroco", "Secretaría", "Digitador"])
def test_todos_los_perfiles_ven_info_en_el_menu(client, rol):
    client.force_login(usuario_con_rol(rol))
    html = client.get(reverse("inicio")).content.decode()
    assert f'href="{reverse("informacion")}"' in html and "nav-info" in html


def test_el_boton_info_queda_activo_en_su_pagina(client):
    client.force_login(UsuarioFactory())
    html = client.get(reverse("informacion")).content.decode()
    assert "nav-info activo" in html
