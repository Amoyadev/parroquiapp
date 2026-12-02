import json
import re
from pathlib import Path

import pytest
from django.urls import reverse

from apps.core import retratos
from tests.factories import UsuarioFactory

RAIZ = Path(__file__).resolve().parent.parent


def test_son_ocho_imagenes_que_existen_y_pesan_poco():
    assert len(retratos.ARCHIVOS) == 8 and len(set(retratos.ARCHIVOS)) == 8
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
    assert len(vistas) == 8  # con 60 sorteos aparecen todas (probabilidad de fallar < 1e-9)


def test_la_rotacion_es_cada_tres_minutos():
    assert retratos.SEGUNDOS_ENTRE_CAMBIOS == 180 and retratos.CANTIDAD_VISIBLE == 2


@pytest.mark.django_db
def test_el_inicio_trae_las_ocho_en_json_y_dos_visibles(client):
    client.force_login(UsuarioFactory())
    html = client.get(reverse("inicio")).content.decode()
    lista = json.loads(
        re.search(r'id="retratos-datos" type="application/json">(.*?)</script>', html, re.S).group(
            1
        )
    )
    assert len(lista) == 8 and all(u.endswith(".webp") for u in lista)
    visibles = re.findall(r'class="retrato" src="([^"]+)"', html)
    assert len(visibles) == 2 and set(visibles) <= set(lista)


def test_el_script_de_rotacion_es_seguro():
    js = (RAIZ / "static" / "js" / "retratos.js").read_text(encoding="utf-8")
    assert "innerHTML" not in js and "eval(" not in js
    assert "document.hidden" in js and "prefers-reduced-motion" in js


def test_el_script_nunca_rota_mas_rapido_que_cada_30_segundos():
    js = (RAIZ / "static" / "js" / "retratos.js").read_text(encoding="utf-8")
    assert "Math.max(" in js and "30000" in js
