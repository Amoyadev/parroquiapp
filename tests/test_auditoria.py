import pytest

from apps.auditoria.models import EventoAuditoria, OperacionNoPermitida
from apps.auditoria.servicios import registrar
from tests.factories import UsuarioFactory


@pytest.mark.django_db
def test_no_se_puede_actualizar_un_evento():
    evento = registrar(EventoAuditoria.Tipo.BUSQUEDA, detalle={"q": "x"})
    evento.detalle = {"q": "alterado"}
    with pytest.raises(OperacionNoPermitida):
        evento.save()


@pytest.mark.django_db
def test_no_se_puede_borrar_un_evento():
    evento = registrar(EventoAuditoria.Tipo.BUSQUEDA)
    with pytest.raises(OperacionNoPermitida):
        evento.delete()


@pytest.mark.django_db
def test_no_se_puede_actualizar_ni_borrar_por_queryset():
    registrar(EventoAuditoria.Tipo.BUSQUEDA)
    with pytest.raises(OperacionNoPermitida):
        EventoAuditoria.objects.all().update(tipo="LOGOUT")
    with pytest.raises(OperacionNoPermitida):
        EventoAuditoria.objects.all().delete()


@pytest.mark.django_db
def test_admin_sin_permisos_de_cambio(admin_client):
    from django.contrib import admin

    modelo_admin = admin.site._registry[EventoAuditoria]
    assert not modelo_admin.has_add_permission(None)
    assert not modelo_admin.has_change_permission(None)
    assert not modelo_admin.has_delete_permission(None)


@pytest.mark.django_db
def test_login_y_logout_quedan_registrados(client):
    UsuarioFactory(username="ana", password="clave-larga-123")
    client.post("/login/", {"username": "ana", "password": "mala"})
    client.post("/login/", {"username": "ana", "password": "clave-larga-123"})
    client.post("/salir/")
    tipos = list(EventoAuditoria.objects.order_by("creado_en").values_list("tipo", flat=True))
    assert tipos == ["LOGIN_FALLIDO", "LOGIN_OK", "LOGOUT"]
