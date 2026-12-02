from datetime import date

import pytest
from django.test import Client
from django.urls import reverse

from apps.auditoria.models import EventoAuditoria, OperacionNoPermitida
from apps.sacramentos.models import (
    CambioPartida,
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
    PersonaFactory,
    usuario_con_rol,
)

pytestmark = pytest.mark.django_db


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


@pytest.fixture
def partida(parroquia):
    persona = PersonaFactory(rut="11111111-1", nombres="Juan Carlos", apellido_paterno="Soto")
    p = PartidaBautismoFactory(
        libro=LibroFactory(parroquia=parroquia, numero=12),
        persona=persona,
        numero_partida=89,
        folio="45",
        fecha_sacramento=date(1962, 3, 14),
        ministro="Pbro. Luis Araya",
        nombre_padre="Manuel Soto",
        nombre_madre="Rosa Valdés",
        estado="VALIDADA",
    )
    Participante.objects.create(partida=p, rol="PADRINO", nombre_texto="Pedro Rojas")
    Participante.objects.create(partida=p, rol="MADRINA", nombre_texto="Elena Silva")
    return p


def datos(partida, **cambio):
    base = {
        "numero_partida": partida.numero_partida,
        "folio": partida.folio or "",
        "fecha_sacramento": partida.fecha_sacramento.isoformat(),
        "ministro": partida.ministro,
        "nombres": partida.persona.nombres,
        "apellido_paterno": partida.persona.apellido_paterno,
        "apellido_materno": partida.persona.apellido_materno,
        "fecha_nacimiento": "",
        "lugar_nacimiento": "",
        "padre": partida.nombre_padre,
        "madre": partida.nombre_madre,
        "padrino": "Pedro Rojas",
        "madrina": "Elena Silva",
    }
    base.update(cambio)
    return base


def editar(cliente, partida, **cambio):
    return cliente.post(reverse("editar", args=[partida.pk]), datos(partida, **cambio))


# --- el formulario ---------------------------------------------------------------------------------


def test_el_formulario_trae_los_valores_actuales_y_muestra_lo_que_no_se_toca(cliente, partida):
    html = cliente.get(reverse("editar", args=[partida.pk])).content.decode()
    assert "Editar un bautizo" in html and "Estos datos no se pueden modificar" in html
    assert "11.111.111-1" in html and "Libro" in html
    for valor in ("Juan Carlos", "Pbro. Luis Araya", "Manuel Soto", "Pedro Rojas", "1962-03-14"):
        assert f'value="{valor}"' in html
    for campo in ("rut", "parroquia", "libro"):
        assert f'name="{campo}"' not in html
    assert "se verá también en ellos" not in html


def test_avisa_si_la_persona_tiene_otros_sacramentos(cliente, partida):
    PartidaConfirmacion.objects.create(
        libro=LibroFactory(parroquia=partida.libro.parroquia, tipo_sacramento="CONFIRMACION"),
        numero_partida=1,
        fecha_sacramento=date(1975, 1, 1),
        persona=partida.persona,
    )
    html = cliente.get(reverse("editar", args=[partida.pk])).content.decode()
    assert "se verá también en ellos" in html


# --- guardar -----------------------------------------------------------------------------------------


def test_guardar_cambia_los_datos_y_deja_historial(cliente, secretaria, partida):
    r = editar(
        cliente,
        partida,
        nombres="Juan Carlos Alberto",
        ministro="Pbro. Manuel Vega",
        padre="Manuel A. Soto",
        folio="",
    )
    partida = PartidaBautismo.objects.get(pk=partida.pk)
    assert r.status_code == 302 and r["Location"] == reverse("ficha", args=[partida.pk])
    assert (
        partida.persona.nombres == "Juan Carlos Alberto"
        and partida.persona.nombre_normalizado.startswith("juan carlos alberto")
    )
    assert partida.ministro == "Pbro. Manuel Vega" and partida.nombre_padre == "Manuel A. Soto"
    assert partida.folio is None
    cambio = CambioPartida.objects.get()
    assert cambio.usuario == secretaria
    assert cambio.cambios["Nombres"] == ["Juan Carlos", "Juan Carlos Alberto"]
    assert cambio.cambios["Presbítero"] == ["Pbro. Luis Araya", "Pbro. Manuel Vega"]
    assert cambio.cambios["Folio"] == ["45", ""]


def test_el_rut_no_se_puede_cambiar_ni_mandandolo_a_mano(cliente, partida):
    r = cliente.post(
        reverse("editar", args=[partida.pk]),
        datos(partida, nombres="Otro", rut="12345678-5", parroquia="x", libro="99"),
    )
    partida.refresh_from_db()
    partida.persona.refresh_from_db()
    assert r.status_code == 302
    assert partida.persona.rut == "11111111-1" and partida.persona.nombres == "Otro"
    assert partida.libro.numero == 12


def test_sin_cambios_no_crea_historial(cliente, partida):
    r = editar(cliente, partida)
    assert r.status_code == 302 and not CambioPartida.objects.exists()
    assert "No hubo cambios" in cliente.get(r["Location"]).content.decode()


def test_la_auditoria_registra_solo_los_nombres_de_los_campos(cliente, secretaria, partida):
    editar(cliente, partida, nombres="Secreto Nombre")
    evento = EventoAuditoria.objects.get(tipo="CAMBIO_DATOS", usuario=secretaria)
    assert evento.detalle["accion"] == "editar"
    assert evento.detalle["campos"] == ["Estado", "Nombres"]  # la partida estaba validada
    assert "Secreto" not in str(evento.detalle)


def test_la_fecha_corregida_amplia_los_anios_del_libro(cliente, partida):
    editar(cliente, partida, fecha_sacramento="1950-01-01")
    partida.libro.refresh_from_db()
    assert partida.libro.anio_inicio == 1950


@pytest.mark.parametrize(
    "cambio,mensaje",
    [
        ({"fecha_sacramento": "2999-01-01"}, "no puede ser futura"),
        ({"nombres": ""}, "obligatorio"),
        ({"fecha_nacimiento": "1999-01-01"}, "posterior a la fecha del bautismo"),
        ({"numero_partida": "0"}, "mayor o igual a 1"),
    ],
)
def test_validaciones_al_editar(cliente, partida, cambio, mensaje):
    r = editar(cliente, partida, **cambio)
    assert (
        r.status_code == 200
        and mensaje in r.content.decode()
        and not CambioPartida.objects.exists()
    )


def test_numero_de_partida_repetido_se_rechaza_pero_el_propio_es_valido(cliente, partida):
    PartidaBautismoFactory(libro=partida.libro, numero_partida=90)
    r = editar(cliente, partida, numero_partida="90")
    assert "Ya existe la partida N° 90 en el Libro 12" in r.content.decode()
    assert editar(cliente, partida, numero_partida="89").status_code == 302  # el suyo no choca
    assert editar(cliente, partida, numero_partida="91").status_code == 302
    partida.refresh_from_db()
    assert partida.numero_partida == 91


def test_padrinos_se_actualizan_se_agregan_y_se_quitan(cliente, partida):
    editar(cliente, partida, padrino="Pedro J. Rojas", madrina="")
    padrinos = partida.participantes.filter(rol__in=["PADRINO", "MADRINA"])
    assert dict(padrinos.values_list("rol", "nombre_texto")) == {"PADRINO": "Pedro J. Rojas"}
    cambio = CambioPartida.objects.get().cambios
    assert cambio["Padrino"] == ["Pedro Rojas", "Pedro J. Rojas"] and cambio["Madrina"] == [
        "Elena Silva",
        "",
    ]
    editar(cliente, partida, padrino="Pedro J. Rojas", madrina="Nueva Madrina")
    assert partida.participantes.filter(rol="MADRINA", nombre_texto="Nueva Madrina").exists()


def test_texto_con_html_se_guarda_como_texto(cliente, partida):
    editar(cliente, partida, lugar_nacimiento="<script>alert(1)</script>")
    html = cliente.get(reverse("ficha", args=[partida.pk])).content.decode()
    assert "<script>alert(1)" not in html


def test_editar_exige_csrf(secretaria, partida):
    estricto = Client(enforce_csrf_checks=True)
    estricto.force_login(secretaria)
    r = estricto.post(reverse("editar", args=[partida.pk]), datos(partida, nombres="X"))
    assert r.status_code == 403
    partida.persona.refresh_from_db()
    assert partida.persona.nombres == "Juan Carlos"


# --- estado de validación ------------------------------------------------------------------------------


def test_una_secretaria_que_corrige_una_partida_validada_la_deja_sin_validar(cliente, partida):
    assert partida.estado == "VALIDADA"
    r = editar(cliente, partida, nombres="Otro")
    partida.refresh_from_db()
    assert partida.estado == Partida.Estado.BORRADOR
    assert CambioPartida.objects.get().cambios["Estado"] == ["Validada", "Sin validar"]
    assert "vuelve a quedar sin validar" in cliente.get(r["Location"]).content.decode()


def test_el_parroco_la_corrige_y_sigue_validada(client, parroquia, partida):
    client.force_login(usuario_con_rol("Párroco", parroquia))
    editar(client, partida, nombres="Otro")
    partida.refresh_from_db()
    assert partida.estado == Partida.Estado.VALIDADA


def test_el_aviso_de_validada_se_muestra_en_el_formulario(cliente, partida):
    assert (
        "está <strong>validada</strong>"
        in cliente.get(reverse("editar", args=[partida.pk])).content.decode()
    )


# --- quién puede ---------------------------------------------------------------------------------------


def test_digitador_edita_solo_sus_propios_borradores(client, parroquia, partida):
    digitador = usuario_con_rol("Digitador", parroquia)
    client.force_login(digitador)
    # ajena y validada: no
    assert client.get(reverse("editar", args=[partida.pk])).status_code == 403
    # propia pero validada: no
    Partida.objects.filter(pk=partida.pk).update(creado_por=digitador)
    assert client.get(reverse("editar", args=[partida.pk])).status_code == 403
    # propia y borrador: sí
    Partida.objects.filter(pk=partida.pk).update(estado="BORRADOR")
    assert client.get(reverse("editar", args=[partida.pk])).status_code == 200
    assert editar(client, partida, nombres="Corregido").status_code == 302


def test_el_intento_no_autorizado_queda_registrado(client, parroquia, partida):
    client.force_login(usuario_con_rol("Digitador", parroquia))
    client.get(reverse("editar", args=[partida.pk]))
    assert EventoAuditoria.objects.filter(
        tipo="ACCESO_DENEGADO", objeto_id=str(partida.pk)
    ).exists()


def test_el_administrador_del_sistema_no_puede(client, partida):
    client.force_login(usuario_con_rol("Administrador del sistema"))
    assert client.get(reverse("editar", args=[partida.pk])).status_code == 403


def test_otra_parroquia_recibe_404_y_queda_registrado(client, partida):
    client.force_login(usuario_con_rol("Secretaría", ParroquiaFactory()))
    assert client.get(reverse("editar", args=[partida.pk])).status_code == 404
    assert (
        client.post(reverse("editar", args=[partida.pk]), datos(partida, nombres="X")).status_code
        == 404
    )
    partida.persona.refresh_from_db()
    assert partida.persona.nombres == "Juan Carlos"
    assert EventoAuditoria.objects.filter(tipo="ACCESO_DENEGADO").count() == 2


def test_la_ficha_ofrece_editar_solo_a_quien_puede(client, parroquia, partida):
    client.force_login(usuario_con_rol("Secretaría", parroquia))
    assert (
        reverse("editar", args=[partida.pk])
        in client.get(reverse("ficha", args=[partida.pk])).content.decode()
    )
    client.force_login(usuario_con_rol("Digitador", parroquia))
    assert (
        reverse("editar", args=[partida.pk])
        not in client.get(reverse("ficha", args=[partida.pk])).content.decode()
    )


def test_la_ficha_muestra_el_historial(cliente, partida):
    editar(cliente, partida, ministro="Pbro. Manuel Vega")
    html = cliente.get(reverse("ficha", args=[partida.pk])).content.decode()
    assert (
        "Historial de cambios" in html
        and "Pbro. Luis Araya" in html
        and "Pbro. Manuel Vega" in html
    )
    assert "María" in html


# --- otros sacramentos ----------------------------------------------------------------------------------


def test_editar_confirmacion(cliente, parroquia):
    persona = PersonaFactory(rut="11111111-1")
    c = PartidaConfirmacion.objects.create(
        libro=LibroFactory(parroquia=parroquia, tipo_sacramento="CONFIRMACION"),
        numero_partida=3,
        fecha_sacramento=date(1975, 5, 20),
        persona=persona,
        obispo="Mons. Pérez",
    )
    r = cliente.post(
        reverse("editar", args=[c.pk]),
        {
            "numero_partida": 3, "folio": "", "fecha_sacramento": "1975-05-21", "ministro": "",
            "nombres": persona.nombres, "apellido_paterno": persona.apellido_paterno,
            "apellido_materno": persona.apellido_materno, "obispo": "Mons. Gómez",
            "parroquia_bautismo_declarada": "San José", "padrino": "Luis Soto", "madrina": "",
        },
    )  # fmt: skip
    c.refresh_from_db()
    assert (
        r.status_code == 302
        and c.obispo == "Mons. Gómez"
        and c.parroquia_bautismo_declarada == "San José"
    )
    assert (
        c.fecha_sacramento == date(1975, 5, 21)
        and c.participantes.get().nombre_texto == "Luis Soto"
    )


def test_editar_matrimonio_corrige_a_cada_contrayente(cliente, parroquia):
    uno = PersonaFactory(nombres="Pedro", apellido_paterno="Rojas", rut="11111111-1")
    dos = PersonaFactory(nombres="Carmen", apellido_paterno="Valdez")
    m = PartidaMatrimonio.objects.create(
        libro=LibroFactory(parroquia=parroquia, tipo_sacramento="MATRIMONIO"),
        numero_partida=5, fecha_sacramento=date(1985, 11, 2),
        persona=uno, contrayente_1=uno, contrayente_2=dos,
    )  # fmt: skip
    Participante.objects.create(partida=m, rol="TESTIGO", nombre_texto="José Díaz")
    r = cliente.post(
        reverse("editar", args=[m.pk]),
        {
            "numero_partida": 5, "folio": "", "fecha_sacramento": "1985-11-02", "ministro": "",
            "c1_nombres": "Pedro", "c1_apellido_paterno": "Rojas", "c1_apellido_materno": "",
            "c2_nombres": "Carmen", "c2_apellido_paterno": "Valdés", "c2_apellido_materno": "",
            "testigo1": "José Díaz", "testigo2": "Ana Muñoz",
        },
    )  # fmt: skip
    dos.refresh_from_db()
    assert r.status_code == 302 and dos.apellido_paterno == "Valdés"
    assert m.participantes.filter(rol="TESTIGO").count() == 2
    assert uno.rut == Persona.objects.get(pk=uno.pk).rut == "11111111-1"


# --- inmutabilidad del historial -----------------------------------------------------------------------


def test_el_historial_no_se_puede_alterar(cliente, partida):
    editar(cliente, partida, nombres="Otro")
    cambio = CambioPartida.objects.get()
    cambio.cambios = {}
    with pytest.raises(OperacionNoPermitida):
        cambio.save()
    with pytest.raises(OperacionNoPermitida):
        cambio.delete()
    with pytest.raises(OperacionNoPermitida):
        CambioPartida.objects.update(cambios={})


def test_los_padres_quedan_iguales_en_la_partida_y_en_los_participantes(cliente, partida):
    editar(cliente, partida, padre="Manuel A. Soto", madre="")
    partida = PartidaBautismo.objects.get(pk=partida.pk)
    assert partida.nombre_padre == "Manuel A. Soto" and partida.nombre_madre == ""
    filas = dict(
        partida.participantes.filter(rol__in=["PADRE", "MADRE"]).values_list("rol", "nombre_texto")
    )
    assert filas == {"PADRE": "Manuel A. Soto"}
    assert CambioPartida.objects.get().cambios["Madre"] == ["Rosa Valdés", ""]
