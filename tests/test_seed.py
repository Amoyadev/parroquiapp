import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.auditoria.models import EventoAuditoria
from apps.cuentas.models import Usuario
from apps.sacramentos.models import Libro, Partida, Persona
from apps.territorial.models import Parroquia


@pytest.fixture
def clave_demo(monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", "clave-demo-de-prueba")


@pytest.mark.django_db
def test_seed_exige_demo_password(monkeypatch):
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    with pytest.raises(CommandError):
        call_command("seed_demo", partidas=5)


@pytest.mark.django_db
def test_seed_genera_datos_coherentes(clave_demo):
    call_command("seed_demo", partidas=60)
    assert Partida.objects.filter(es_demo=True).count() >= 60
    assert Usuario.objects.filter(es_demo=True).count() == 5
    secretaria = Usuario.objects.get(username="secretaria_sas")
    assert secretaria.check_password("clave-demo-de-prueba")
    visibles = Partida.objects.visibles_para(secretaria)
    assert visibles.exists()
    assert not visibles.exclude(libro__parroquia__codigo="SAS").exists()
    assert Persona.objects.filter(es_demo=True, rut__isnull=True).exists()
    assert not Usuario.objects.get(username="admin").parroquias.exists()


@pytest.mark.django_db
def test_seed_es_idempotente_y_reset_borra_solo_demo(clave_demo):
    call_command("seed_demo", partidas=20)
    cantidad = Partida.objects.count()
    call_command("seed_demo", partidas=20)  # sin --reset: no duplica
    assert Partida.objects.count() == cantidad

    real = Persona.objects.create(nombres="Real", apellido_paterno="Persona")
    EventoAuditoria.objects.create(tipo="LOGIN_OK", usuario=Usuario.objects.get(username="admin"))
    call_command("seed_demo", partidas=20, reset=True)
    assert Persona.objects.filter(pk=real.pk).exists()
    assert Parroquia.objects.filter(codigo="SAS").exists()
    assert Partida.objects.count() > 0
    assert EventoAuditoria.objects.filter(tipo="LOGIN_OK").exists()
    assert not Libro.objects.filter(es_demo=False).exists()
