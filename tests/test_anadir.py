from datetime import date, timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.auditoria.models import EventoAuditoria
from apps.core.estadisticas import registros_anadidos
from apps.sacramentos.models import (
    Libro,
    Participante,
    Partida,
    PartidaBautismo,
    PartidaConfirmacion,
    PartidaMatrimonio,
    Persona,
)
from tests.factories import (
    LibroFactory,
    ParroquiaFactory,
    PartidaBautismoFactory,
    usuario_con_rol,
)

pytestmark = pytest.mark.django_db

RUT_A, RUT_B = "12345678-5", "11111111-1"


@pytest.fixture
def parroquia():
    return ParroquiaFactory()


@pytest.fixture
def secretaria(parroquia):
    return usuario_con_rol("Secretaría", parroquia, first_name="María")


@pytest.fixture
def cliente(client, secretaria):
    client.force_login(secretaria)
    return client


def bautizo(parroquia, **extra):
    datos = {
        "parroquia": str(parroquia.pk),
        "libro": "12",
        "folio": "45",
        "numero_partida": "89",
        "nombres": "Juan Carlos",
        "apellido_paterno": "Soto",
        "apellido_materno": "Valdés",
        "rut": "",
        "fecha_nacimiento": "1961-12-20",
        "lugar_nacimiento": "Santiago",
        "fecha_sacramento": "1962-03-14",
        "ministro": "Pbro. Luis Araya",
        "padre": "Manuel Soto",
        "madre": "Rosa Valdés",
        "padrino": "Pedro Rojas",
        "madrina": "Elena Silva",
    }
    datos.update(extra)
    return datos


# --- menú y pantalla de inicio de "Añadir" ---------------------------------------


def test_menu_mantiene_las_consultas_y_agrega_anadir(cliente):
    html = cliente.get(reverse("inicio")).content.decode()
    for destino in ("bautizos", "confirmacion", "matrimonio"):
        assert f'href="{reverse(destino)}"' in html
    assert f'href="{reverse("anadir")}"' in html and "nav-anadir" in html
    assert html.index("nav-separador") > html.index(reverse("matrimonio"))


@pytest.mark.parametrize("rol,ve", [("Párroco", True), ("Secretaría", True), ("Digitador", True)])
def test_roles_que_pueden_crear_ven_anadir(client, parroquia, rol, ve):
    client.force_login(usuario_con_rol(rol, parroquia))
    assert ("nav-anadir" in client.get(reverse("inicio")).content.decode()) is ve


def test_administrador_del_sistema_no_ve_anadir_ni_entra(client):
    client.force_login(usuario_con_rol("Administrador del sistema"))
    assert "nav-anadir" not in client.get(reverse("inicio")).content.decode()
    assert client.get(reverse("anadir")).status_code == 403
    assert client.get(reverse("anadir_bautizo")).status_code == 403


def test_pantalla_anadir_ofrece_los_tres_tipos(cliente):
    html = cliente.get(reverse("anadir")).content.decode()
    for destino in ("anadir_bautizo", "anadir_confirmacion", "anadir_matrimonio"):
        assert reverse(destino) in html
    assert "borrador" in html and "style=" not in html
    assert reverse("anadir_excel") not in html  # el Excel vive dentro de cada opción


# --- registrar un bautizo -----------------------------------------------------------


def test_guardar_bautizo_crea_todo_y_redirige_a_la_ficha(cliente, secretaria, parroquia, settings):
    r = cliente.post(reverse("anadir_bautizo"), bautizo(parroquia))
    partida = PartidaBautismo.objects.get()
    assert r.status_code == 302 and r["Location"] == reverse("ficha", args=[partida.pk])
    assert partida.estado == Partida.Estado.BORRADOR and partida.creado_por == secretaria
    assert (partida.libro.numero, partida.folio, partida.numero_partida) == (12, "45", 89)
    assert partida.persona.nombre_completo == "Juan Carlos Soto Valdés"
    assert (partida.nombre_padre, partida.nombre_madre) == ("Manuel Soto", "Rosa Valdés")
    assert partida.libro.anio_inicio == partida.libro.anio_fin == 1962
    assert partida.es_demo is settings.MODO_DEMO
    roles = set(partida.participantes.values_list("rol", flat=True))
    assert roles == {"PADRE", "MADRE", "PADRINO", "MADRINA"}


def test_tras_guardar_la_ficha_muestra_el_aviso_y_el_registro_es_buscable(cliente, parroquia):
    r = cliente.post(reverse("anadir_bautizo"), bautizo(parroquia), follow=True)
    html = r.content.decode()
    assert "se guardó como borrador" in html and "Juan Carlos Soto Valdés" in html
    assert "Juan Carlos Soto" in cliente.get(reverse("bautizos"), {"q": "soto"}).content.decode()


def test_guardar_queda_auditado_sin_datos_personales(cliente, secretaria, parroquia):
    cliente.post(reverse("anadir_bautizo"), bautizo(parroquia))
    evento = EventoAuditoria.objects.get(tipo="CAMBIO_DATOS", usuario=secretaria)
    assert evento.detalle == {"accion": "crear", "sacramento": "BAUTISMO", "origen": "formulario"}
    assert "Soto" not in str(evento.detalle)


def test_el_registro_nuevo_suma_a_las_estadisticas(cliente, secretaria, parroquia):
    antes = registros_anadidos(secretaria)
    cliente.post(reverse("anadir_bautizo"), bautizo(parroquia))
    despues = registros_anadidos(secretaria)
    assert despues["total"] == antes["total"] + 1
    assert despues["mes_actual"] == antes["mes_actual"] + 1
    assert despues["semana_actual"] == antes["semana_actual"] + 1


def test_el_segundo_registro_reutiliza_el_libro(cliente, parroquia):
    cliente.post(reverse("anadir_bautizo"), bautizo(parroquia))
    cliente.post(
        reverse("anadir_bautizo"),
        bautizo(parroquia, numero_partida="90", fecha_sacramento="1963-01-01"),
    )
    libro = Libro.objects.get()
    assert libro.partidas.count() == 2 and (libro.anio_inicio, libro.anio_fin) == (1962, 1963)


def test_partida_repetida_en_el_mismo_libro_se_rechaza(cliente, parroquia):
    cliente.post(reverse("anadir_bautizo"), bautizo(parroquia))
    r = cliente.post(reverse("anadir_bautizo"), bautizo(parroquia, nombres="Otro"))
    assert (
        r.status_code == 200 and "Ya existe la partida N° 89 en el Libro 12" in r.content.decode()
    )
    assert PartidaBautismo.objects.count() == 1


@pytest.mark.parametrize(
    "cambio,mensaje",
    [
        (
            {"fecha_sacramento": (timezone.localdate() + timedelta(days=2)).isoformat()},
            "no puede ser futura",
        ),
        ({"fecha_sacramento": "1200-01-01"}, "anterior al año 1500"),
        ({"fecha_nacimiento": "1970-01-01"}, "No puede ser posterior a la fecha del bautismo"),
        ({"rut": "12.345.678-9"}, "RUT inválido"),
        ({"nombres": ""}, "obligatorio"),
        ({"libro": "0"}, "mayor o igual a 1"),
    ],
    ids=["futura", "antigua", "nacimiento", "rut", "sin_nombre", "libro_cero"],
)
def test_validaciones_con_mensajes_claros(cliente, parroquia, cambio, mensaje):
    r = cliente.post(reverse("anadir_bautizo"), bautizo(parroquia, **cambio))
    html = r.content.decode()
    assert r.status_code == 200 and "Revise los datos" in html and mensaje in html
    assert "is-invalid" in html and not PartidaBautismo.objects.exists()


def test_rut_se_normaliza_y_reutiliza_a_la_persona(cliente, parroquia):
    cliente.post(reverse("anadir_bautizo"), bautizo(parroquia, rut="12.345.678-5"))
    cliente.post(
        reverse("anadir_confirmacion"),
        {
            "parroquia": str(parroquia.pk),
            "libro": "3",
            "numero_partida": "7",
            "fecha_sacramento": "1975-05-20",
            "nombres": "Juan",
            "apellido_paterno": "Soto",
            "rut": RUT_A,
        },
    )
    assert Persona.objects.filter(rut=RUT_A).count() == 1  # una sola persona, dos sacramentos
    persona = Persona.objects.get(rut=RUT_A)
    assert persona.partidas.count() == 2


def test_no_se_puede_guardar_en_una_parroquia_ajena(cliente, parroquia):
    ajena = ParroquiaFactory()
    r = cliente.post(reverse("anadir_bautizo"), bautizo(ajena))
    assert r.status_code == 200 and not PartidaBautismo.objects.exists()
    assert not Libro.objects.exists()


def test_el_formulario_solo_ofrece_las_parroquias_del_usuario(cliente, parroquia):
    ParroquiaFactory(nombre="Parroquia Ajena")
    html = cliente.get(reverse("anadir_bautizo")).content.decode()
    assert parroquia.nombre in html and "Parroquia Ajena" not in html


def test_usuario_sin_parroquia_no_puede_guardar(client):
    client.force_login(usuario_con_rol("Secretaría"))
    html = client.get(reverse("anadir_bautizo")).content.decode()
    assert "no tiene una parroquia asignada" in html and "disabled" in html
    r = client.post(reverse("anadir_bautizo"), bautizo(ParroquiaFactory()))
    assert r.status_code == 200 and not PartidaBautismo.objects.exists()


def test_guardar_exige_csrf(secretaria, parroquia):
    estricto = Client(enforce_csrf_checks=True)
    estricto.force_login(secretaria)
    assert estricto.post(reverse("anadir_bautizo"), bautizo(parroquia)).status_code == 403
    assert not PartidaBautismo.objects.exists()


def test_texto_con_html_se_guarda_como_texto_y_se_escapa(cliente, parroquia):
    cliente.post(
        reverse("anadir_bautizo"),
        bautizo(parroquia, nombres="<script>alert(1)</script>", padre="<b>Manuel</b>\x00"),
    )
    partida = PartidaBautismo.objects.get()
    assert "\x00" not in partida.nombre_padre
    html = cliente.get(reverse("ficha", args=[partida.pk])).content.decode()
    assert "<script>alert(1)" not in html and "&lt;script&gt;" in html


def test_los_espacios_se_normalizan(cliente, parroquia):
    cliente.post(reverse("anadir_bautizo"), bautizo(parroquia, nombres="  Juan    Carlos  "))
    assert PartidaBautismo.objects.get().persona.nombres == "Juan Carlos"


# --- confirmación y matrimonio ----------------------------------------------------------


def test_guardar_confirmacion(cliente, parroquia):
    r = cliente.post(
        reverse("anadir_confirmacion"),
        {
            "parroquia": str(parroquia.pk),
            "libro": "3",
            "folio": "",
            "numero_partida": "7",
            "fecha_sacramento": "1975-05-20",
            "nombres": "Juan Carlos",
            "apellido_paterno": "Soto",
            "obispo": "Mons. Pérez",
            "parroquia_bautismo_declarada": "San José",
            "padrino": "Luis Soto",
            "madrina": "",
        },
    )
    partida = PartidaConfirmacion.objects.get()
    assert r.status_code == 302 and partida.obispo == "Mons. Pérez" and partida.folio is None
    assert list(partida.participantes.values_list("rol", flat=True)) == ["PADRINO"]


def matrimonio(parroquia, **extra):
    datos = {
        "parroquia": str(parroquia.pk),
        "libro": "2",
        "numero_partida": "5",
        "fecha_sacramento": "1985-11-02",
        "c1_nombres": "Pedro",
        "c1_apellido_paterno": "Rojas",
        "c1_rut": RUT_A,
        "c2_nombres": "Carmen",
        "c2_apellido_paterno": "Valdés",
        "c2_rut": "",
        "testigo1": "José Díaz",
        "testigo2": "Ana Muñoz",
    }
    datos.update(extra)
    return datos


def test_guardar_matrimonio_con_dos_contrayentes_y_testigos(cliente, parroquia):
    r = cliente.post(reverse("anadir_matrimonio"), matrimonio(parroquia))
    partida = PartidaMatrimonio.objects.get()
    assert r.status_code == 302
    assert partida.contrayente_1.nombre_completo == "Pedro Rojas"
    assert partida.contrayente_2.nombre_completo == "Carmen Valdés"
    assert partida.persona == partida.contrayente_1
    assert partida.participantes.filter(rol="TESTIGO").count() == 2


def test_matrimonio_rechaza_el_mismo_rut_en_ambos(cliente, parroquia):
    r = cliente.post(reverse("anadir_matrimonio"), matrimonio(parroquia, c2_rut="12.345.678-5"))
    assert "no pueden tener el mismo RUT" in r.content.decode()
    assert not PartidaMatrimonio.objects.exists()


# --- el mismo número en otro libro u otra parroquia sí es válido ------------------------


def test_mismo_numero_en_otro_libro_es_valido(cliente, parroquia):
    cliente.post(reverse("anadir_bautizo"), bautizo(parroquia))
    r = cliente.post(reverse("anadir_bautizo"), bautizo(parroquia, libro="13"))
    assert r.status_code == 302 and PartidaBautismo.objects.count() == 2


def test_numero_existente_en_otra_parroquia_no_bloquea(cliente, parroquia):
    PartidaBautismoFactory(
        libro=LibroFactory(parroquia=ParroquiaFactory(), numero=12), numero_partida=89
    )
    r = cliente.post(reverse("anadir_bautizo"), bautizo(parroquia))
    assert r.status_code == 302
    assert Participante.objects.exists()
    assert date.today().year >= 2026
