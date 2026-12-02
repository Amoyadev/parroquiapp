import pytest

from apps.core.texto import normalizar_nombre
from tests.factories import PersonaFactory


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("José Pérez", "jose perez"),
        ("  MARÍA   del  Carmen ", "maria del carmen"),
        ("Muñoz Núñez", "munoz nunez"),
        ("", ""),
        (None, ""),
    ],
)
def test_normalizar_nombre(entrada, esperado):
    assert normalizar_nombre(entrada) == esperado


@pytest.mark.django_db
def test_persona_calcula_nombre_normalizado_y_rut():
    persona = PersonaFactory(
        nombres="José Antonio",
        apellido_paterno="Pérez",
        apellido_materno="Soto",
        rut="12.345.678-5",
    )
    assert persona.nombre_normalizado == "jose antonio perez soto"
    assert persona.rut == "12345678-5"


@pytest.mark.django_db
def test_persona_rut_vacio_queda_nulo():
    assert PersonaFactory(rut="").rut is None
