"""Matriz rol × URL (spec §3 y §8 Sprint 4): resultado esperado por perfil."""

import pytest
from django.urls import reverse

from apps.certificados.models import EmisionCertificado
from tests.factories import LibroFactory, ParroquiaFactory, PartidaBautismoFactory, usuario_con_rol

pytestmark = pytest.mark.django_db

ROLES = ["Administrador del sistema", "Párroco", "Secretaría", "Digitador"]

# (acción, método) -> estado esperado por rol, en el orden de ROLES.
MATRIZ = {
    ("inicio", "get"): [200, 200, 200, 200],
    ("bautizos", "get"): [403, 200, 200, 200],
    ("confirmacion", "get"): [403, 200, 200, 200],
    ("matrimonio", "get"): [403, 200, 200, 200],
    ("ficha", "get"): [403, 200, 200, 200],
    ("emitir", "post"): [403, 302, 302, 403],
    ("certificado", "get"): [403, 200, 200, 403],
    ("anadir", "get"): [403, 200, 200, 200],
    ("anadir_bautizo", "get"): [403, 200, 200, 200],
    ("anadir_confirmacion", "get"): [403, 200, 200, 200],
    ("anadir_matrimonio", "get"): [403, 200, 200, 200],
    ("anadir_excel", "get"): [403, 200, 200, 200],
    ("anadir_excel_plantilla", "get"): [403, 200, 200, 200],
    ("informacion", "get"): [200, 200, 200, 200],
    ("editar", "get"): [403, 200, 200, 403],  # el digitador solo edita sus borradores
    ("fila", "get"): [403, 200, 200, 200],
    ("validar", "get"): [403, 200, 403, 403],  # solo el párroco
    ("revisar", "get"): [403, 200, 403, 403],
    ("anadir_excel_confirmacion", "get"): [403, 200, 200, 200],
    ("anadir_excel_matrimonio", "get"): [403, 200, 200, 200],
    ("anadir_excel_plantilla_confirmacion", "get"): [403, 200, 200, 200],
    ("anadir_excel_plantilla_matrimonio", "get"): [403, 200, 200, 200],
}


@pytest.fixture
def escenario():
    parroquia = ParroquiaFactory()
    partida = PartidaBautismoFactory(libro=LibroFactory(parroquia=parroquia))
    # Una emisión previa (hecha por una secretaría) para probar la hoja con todos los roles.
    from apps.certificados.servicios import emitir

    emision = emitir(partida, usuario_con_rol("Secretaría", parroquia), "PERSONAL")
    return parroquia, partida, emision


def _url(nombre, partida, emision):
    if nombre in ("ficha", "emitir", "editar", "fila", "revisar"):
        return reverse(nombre, args=[partida.pk])
    if nombre == "certificado":
        return reverse(nombre, args=[emision.pk])
    return reverse(nombre)


@pytest.mark.parametrize("rol_idx", range(len(ROLES)), ids=ROLES)
@pytest.mark.parametrize("accion", list(MATRIZ), ids=[f"{n}-{m}" for n, m in MATRIZ])
def test_matriz(client, escenario, accion, rol_idx):
    parroquia, partida, emision = escenario
    nombre, metodo = accion
    client.force_login(usuario_con_rol(ROLES[rol_idx], parroquia))
    antes = EmisionCertificado.objects.count()
    r = getattr(client, metodo)(
        _url(nombre, partida, emision), {"motivo": "PERSONAL"} if metodo == "post" else None
    )
    assert r.status_code == MATRIZ[accion][rol_idx]
    if nombre == "emitir" and r.status_code == 403:
        assert EmisionCertificado.objects.count() == antes  # nada se emitió


def test_navbar_de_sacramentos_solo_para_quien_puede_verlos(client, escenario):
    parroquia, *_ = escenario
    client.force_login(usuario_con_rol("Administrador del sistema", parroquia))
    html = client.get(reverse("inicio")).content.decode()
    assert "Bautizos" not in html


@pytest.mark.parametrize(
    "rol,ve_boton",
    [("Párroco", True), ("Secretaría", True), ("Digitador", False)],
)
def test_boton_emitir_solo_para_quien_puede_emitir(client, escenario, rol, ve_boton):
    parroquia, partida, _ = escenario
    client.force_login(usuario_con_rol(rol, parroquia))
    html = client.get(reverse("ficha", args=[partida.pk])).content.decode()
    assert ("Emitir certificado" in html) is ve_boton
