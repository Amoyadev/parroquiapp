import pytest
from django.core.exceptions import ValidationError

from apps.core.rut import (
    calcular_dv,
    formatear_rut,
    limpiar_rut,
    normalizar_rut,
    validador_rut,
    validar_rut,
)


@pytest.mark.parametrize(
    "rut",
    ["12.345.678-5", "12345678-5", "123456785", "7.654.321-6", "11.111.111-1", "10.000.013-k"],
)
def test_ruts_validos(rut):
    assert validar_rut(rut)


@pytest.mark.parametrize(
    "rut", ["12.345.678-9", "12345678-0", "", None, "abc", "1-9", "123456789012-3", "12.345.678-KK"]
)
def test_ruts_invalidos(rut):
    assert not validar_rut(rut)


def test_calculo_dv_casos_conocidos():
    assert calcular_dv(12345678) == "5"
    assert calcular_dv(7654321) == "6"
    assert calcular_dv(10000013) == "K"  # resto 10 -> K
    assert calcular_dv(10000004) == "0"  # resto 11 -> 0


def test_normalizacion():
    assert normalizar_rut(" 12.345.678-5 ") == "12345678-5"
    assert normalizar_rut("10.000.013-k") == "10000013-K"
    assert limpiar_rut("12.345.678-5") == "123456785"


def test_normalizar_rut_invalido_falla():
    with pytest.raises(ValueError):
        normalizar_rut("12.345.678-0")


def test_formato_presentacion():
    assert formatear_rut("123456785") == "12.345.678-5"
    assert formatear_rut("7654321-6") == "7.654.321-6"


def test_validador_de_modelo():
    validador_rut("12.345.678-5")
    with pytest.raises(ValidationError):
        validador_rut("12.345.678-0")
