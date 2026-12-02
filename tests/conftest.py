import pytest


@pytest.fixture(autouse=True)
def _hasher_rapido(settings):
    """Argon2 es lento a propósito; en pruebas se usa MD5."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture(autouse=True)
def _sin_red_externa(settings):
    """Ninguna prueba consulta el proveedor de lecturas; las de liturgia lo activan a propósito."""
    settings.LITURGIA_HABILITADA = False
    settings.CLIMA_HABILITADO = False
