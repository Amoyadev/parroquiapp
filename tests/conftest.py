import pytest


@pytest.fixture(autouse=True)
def _hasher_rapido(settings):
    """Argon2 es lento a propósito; en pruebas se usa MD5."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
