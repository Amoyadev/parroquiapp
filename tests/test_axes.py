import pytest

from apps.auditoria.models import EventoAuditoria
from tests.factories import UsuarioFactory


@pytest.mark.django_db
def test_bloqueo_tras_cinco_intentos_fallidos(client):
    UsuarioFactory(username="ana", password="clave-larga-123")
    for _ in range(5):
        client.post("/login/", {"username": "ana", "password": "mala"})
    # Incluso con la clave correcta, la cuenta queda bloqueada.
    respuesta = client.post("/login/", {"username": "ana", "password": "clave-larga-123"})
    assert respuesta.status_code == 403
    assert "Demasiados intentos" in respuesta.content.decode()
    assert EventoAuditoria.objects.filter(tipo="LOGIN_FALLIDO").count() >= 5
    assert EventoAuditoria.objects.filter(
        tipo="LOGIN_FALLIDO", detalle__bloqueado=True
    ).exists()
