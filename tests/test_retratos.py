import json
import re
from pathlib import Path

import pytest
from django.urls import reverse

from apps.core import retratos
from tests.factories import UsuarioFactory

RAIZ = Path(__file__).resolve().parent.parent


def test_son_siete_imagenes_que_existen_y_pesan_poco():
    assert len(retratos.ARCHIVOS) == 7 and len(set(retratos.ARCHIVOS)) == 7
    for archivo in retratos.ARCHIVOS:
        ruta = RAIZ / "static" / archivo
        assert ruta.exists() and ruta.read_bytes()[8:12] == b"WEBP"
        assert ruta.stat().st_size < 60_000


def test_se_eligen_dos_distintas_y_con_variedad():
    vistas = set()
    for _ in range(60):
        a, b = retratos.elegir()
        assert a != b and a in retratos.todos() and b in retratos.todos()
        vistas.update((a, b))
    assert len(vistas) == 7  # con 60 sorteos aparecen todas (probabilidad de fallar < 1e-6)


def test_la_rotacion_es_cada_tres_minutos():
    assert retratos.SEGUNDOS_ENTRE_CAMBIOS == 180 and retratos.CANTIDAD_VISIBLE == 2


@pytest.mark.django_db
def test_el_inicio_trae_las_siete_en_json_y_dos_visibles(client):
    client.force_login(UsuarioFactory())
    html = client.get(reverse("inicio")).content.decode()
    lista = json.loads(
        re.search(r'id="retratos-datos" type="application/json">(.*?)</script>', html, re.S).group(
            1
        )
    )
    assert len(lista) == 7 and all(u.endswith(".webp") for u in lista)
    visibles = re.findall(r'class="retrato" src="([^"]+)"', html)
    assert len(visibles) == 2 and set(visibles) <= set(lista)


def test_el_script_de_rotacion_es_seguro():
    js = (RAIZ / "static" / "js" / "retratos.js").read_text(encoding="utf-8")
    assert "innerHTML" not in js and "eval(" not in js
    assert "document.hidden" in js and "prefers-reduced-motion" in js


def test_el_script_nunca_rota_mas_rapido_que_cada_30_segundos():
    js = (RAIZ / "static" / "js" / "retratos.js").read_text(encoding="utf-8")
    assert "Math.max(" in js and "30000" in js


@pytest.mark.django_db
def test_el_afiche_es_fijo_y_solo_rotan_las_miniaturas(client):
    client.force_login(UsuarioFactory())
    juntos = set()
    for _ in range(12):
        html = client.get(reverse("inicio")).content.decode()
        assert "san-alberto-principal" in html  # siempre el mismo afiche arriba
        assert html.count('class="retrato-principal"') == 1
        visibles = re.findall(r'class="retrato" src="([^"]+)"', html)
        assert len(visibles) == 2 and all("principal" not in v for v in visibles)
        juntos.update(visibles)
    assert len(juntos) > 2  # las miniaturas sí varían entre visitas


def test_el_script_solo_toca_las_miniaturas():
    js = (RAIZ / "static" / "js" / "retratos.js").read_text(encoding="utf-8")
    assert 'img.retrato"' in js and "retrato-principal" not in js


def test_el_certificado_tiene_reglas_para_celular():
    css = (RAIZ / "static" / "css" / "certificado.css").read_text(encoding="utf-8")
    assert "@media (max-width: 640px)" in css and "flex-direction: column" in css


@pytest.mark.django_db
def test_la_imagen_principal_lleva_nombre_y_fecha_como_leyenda(client):
    client.force_login(UsuarioFactory())
    html = client.get(reverse("inicio")).content.decode()
    assert "retrato-leyenda" in html and "San Alberto de Sicilia" in html and "7 de agosto" in html
    assert (RAIZ / "static" / "img" / "parroquia" / "san-alberto-principal.webp").exists()
    assert not (RAIZ / "static" / "img" / "parroquia" / "san-alberto-trapani.webp").exists()


def test_la_pintura_del_retrato_principal_no_esta_en_la_rotacion():
    assert "retrato-2.webp" not in " ".join(retratos.ARCHIVOS)
    assert not (RAIZ / "static" / "img" / "parroquia" / "retratos" / "retrato-2.webp").exists()
