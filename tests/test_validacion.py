import uuid
from datetime import date

import pytest
from django.test import Client
from django.urls import reverse

from apps.auditoria.models import EventoAuditoria
from apps.certificados.models import EmisionCertificado
from apps.core.estadisticas import registros_anadidos
from apps.sacramentos import validacion
from apps.sacramentos.models import (
    CambioPartida,
    Partida,
    PartidaBautismo,
    PartidaConfirmacion,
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
def parroco(parroquia):
    return usuario_con_rol("Párroco", parroquia, first_name="Luis", last_name="Araya")


@pytest.fixture
def cliente(client, parroco):
    client.force_login(parroco)
    return client


def borrador(parroquia, numero=1, nombres="Juan Carlos", paterno="Soto", **extra):
    persona = PersonaFactory(nombres=nombres, apellido_paterno=paterno, rut=extra.pop("rut", None))
    libro = extra.pop("libro", None) or LibroFactory(parroquia=parroquia, numero=numero + 50)
    extra.setdefault("estado", "BORRADOR")
    return PartidaBautismoFactory(libro=libro, persona=persona, numero_partida=numero, **extra)


# --- servicio ------------------------------------------------------------------------------------


def test_validar_marca_quien_cuando_y_deja_historial(parroco, parroquia):
    p = borrador(parroquia)
    validacion.validar(p.pk, parroco)
    p.refresh_from_db()
    assert p.estado == "VALIDADA" and p.validada_por == parroco and p.validada_en is not None
    assert CambioPartida.objects.get().cambios == {"Estado": ["Sin validar", "Validada"]}


def test_la_auditoria_de_validar_no_lleva_datos_personales(parroco, parroquia):
    p = borrador(parroquia, nombres="Secreto")
    validacion.validar(p.pk, parroco)
    evento = EventoAuditoria.objects.get(tipo="CAMBIO_DATOS")
    assert evento.detalle == {"accion": "validar", "sacramento": "BAUTISMO"}


def test_no_se_valida_dos_veces(parroco, parroquia):
    p = borrador(parroquia)
    validacion.validar(p.pk, parroco)
    with pytest.raises(validacion.NoValidable):
        validacion.validar(p.pk, parroco)
    assert CambioPartida.objects.count() == 1


def test_no_se_valida_una_partida_ajena(parroco):
    ajena = borrador(ParroquiaFactory())
    with pytest.raises(validacion.NoValidable):
        validacion.validar(ajena.pk, parroco)
    ajena.refresh_from_db()
    assert ajena.estado == "BORRADOR"


def test_rechazar_exige_motivo_y_anula(parroco, parroquia):
    p = borrador(parroquia)
    with pytest.raises(ValueError, match="motivo"):
        validacion.rechazar(p.pk, parroco, "  ab ")
    validacion.rechazar(p.pk, parroco, "No se realizó en esta parroquia")
    p.refresh_from_db()
    assert p.estado == "ANULADA"
    assert CambioPartida.objects.get().cambios["Motivo"] == ["", "No se realizó en esta parroquia"]


def test_lo_anulado_desaparece_de_busqueda_y_estadisticas(client, parroco, parroquia):
    p = borrador(parroquia)
    antes = registros_anadidos(parroco)["total"]
    validacion.rechazar(p.pk, parroco, "Dato inválido")
    assert registros_anadidos(parroco)["total"] == antes - 1
    client.force_login(parroco)
    assert "No se encontraron" in client.get(reverse("bautizos"), {"q": "soto"}).content.decode()


def test_conteo_y_siguiente_siguen_el_orden_de_ingreso(parroco, parroquia):
    a, b = borrador(parroquia, 1), borrador(parroquia, 2)
    assert validacion.conteo_pendientes(parroco) == {"BAUTISMO": 2}
    assert validacion.siguiente(parroco).pk == a.pk
    assert validacion.siguiente(parroco, excluyendo=a.pk).pk == b.pk


# --- la cola ----------------------------------------------------------------------------------------


def test_la_cola_lista_solo_borradores_de_su_parroquia(cliente, parroquia):
    borrador(parroquia, 1, nombres="Pendiente")
    borrador(parroquia, 2, nombres="Ya Validada", estado="VALIDADA")
    borrador(ParroquiaFactory(), 3, nombres="Ajena")
    html = cliente.get(reverse("validar")).content.decode()
    assert "Pendiente Soto" in html and "Ya Validada" not in html and "Ajena" not in html
    assert "Registros por validar" in html and "Todos (1)" in html and "Bautizos (1)" in html


def test_la_cola_filtra_por_sacramento_y_pagina(cliente, parroquia):
    for n in range(1, 31):
        borrador(parroquia, n, nombres=f"Nombre{n:02d}")
    PartidaConfirmacion.objects.create(
        libro=LibroFactory(parroquia=parroquia, tipo_sacramento="CONFIRMACION"),
        numero_partida=1, fecha_sacramento=date(1975, 1, 1), persona=PersonaFactory(nombres="Zzconfirmada"),
    )  # fmt: skip
    html = cliente.get(reverse("validar"), {"tipo": "BAUTISMO"}).content.decode()
    assert html.count('name="ids"') == 25 and "Zzconfirmada" not in html and "Página 1 de 2" in html
    assert (
        cliente.get(reverse("validar"), {"tipo": "BAUTISMO", "page": 2})
        .content.decode()
        .count('name="ids"')
        == 5
    )
    assert (
        "Zzconfirmada" in cliente.get(reverse("validar"), {"tipo": "CONFIRMACION"}).content.decode()
    )


def test_la_cola_vacia_dice_que_todo_esta_al_dia(cliente):
    assert "Todo al día" in cliente.get(reverse("validar")).content.decode()


def test_la_cola_muestra_el_rut_parcial(cliente, parroquia):
    borrador(parroquia, rut="11111111-1")
    html = cliente.get(reverse("validar")).content.decode()
    assert "11.***.***-1" in html and "11.111.111-1" not in html


# --- quién puede ---------------------------------------------------------------------------------


@pytest.mark.parametrize("rol", ["Secretaría", "Digitador", "Administrador del sistema"])
def test_solo_el_parroco_puede_validar(client, parroquia, rol):
    p = borrador(parroquia)
    client.force_login(usuario_con_rol(rol, parroquia))
    assert client.get(reverse("validar")).status_code == 403
    assert client.get(reverse("revisar", args=[p.pk])).status_code == 403
    assert client.post(reverse("validar_confirmar", args=[p.pk])).status_code == 403
    assert (
        client.post(reverse("validar_rechazar", args=[p.pk]), {"motivo": "xxxxxx"}).status_code
        == 403
    )
    assert (
        client.post(reverse("validar_varios"), {"ids": [str(p.pk)], "confirmo": "1"}).status_code
        == 403
    )
    p.refresh_from_db()
    assert p.estado == "BORRADOR"
    assert EventoAuditoria.objects.filter(tipo="ACCESO_DENEGADO").count() >= 5


def test_un_parroco_ajeno_recibe_404(client, parroquia):
    p = borrador(parroquia)
    client.force_login(usuario_con_rol("Párroco", ParroquiaFactory()))
    assert client.get(reverse("revisar", args=[p.pk])).status_code == 404
    assert client.post(reverse("validar_confirmar", args=[p.pk])).status_code == 404
    assert (
        client.post(reverse("validar_rechazar", args=[p.pk]), {"motivo": "xxxxxx"}).status_code
        == 404
    )
    p.refresh_from_db()
    assert p.estado == "BORRADOR"


def test_validar_exige_post_y_csrf(parroco, parroquia):
    p = borrador(parroquia)
    estricto = Client(enforce_csrf_checks=True)
    estricto.force_login(parroco)
    assert estricto.post(reverse("validar_confirmar", args=[p.pk])).status_code == 403
    assert estricto.get(reverse("validar_confirmar", args=[p.pk])).status_code == 405
    p.refresh_from_db()
    assert p.estado == "BORRADOR"


# --- revisión de un registro -----------------------------------------------------------------------


def test_la_revision_muestra_todo_lo_necesario_para_decidir(cliente, parroquia, parroco):
    p = borrador(
        parroquia, rut="11111111-1", folio="45", ministro="Pbro. Luis Araya",
        nombre_padre="Manuel Soto", nombre_madre="Rosa Valdés",
        texto_transcrito="1 | 05/01/1929 | Juan Carlos Soto | ...", creado_por=parroco,
    )  # fmt: skip
    PartidaConfirmacion.objects.create(
        libro=LibroFactory(parroquia=parroquia, tipo_sacramento="CONFIRMACION"),
        numero_partida=3, fecha_sacramento=date(1975, 5, 20), persona=p.persona,
    )  # fmt: skip
    html = cliente.get(reverse("revisar", args=[p.pk])).content.decode()
    for esperado in (
        "Revisar para validar", "Juan Carlos Soto", "11.111.111-1", "Manuel Soto", "Pbro. Luis Araya",
        "Luis Araya", "Planilla / transcripción", "Texto original transcrito", "05/01/1929",
        "Confirmación", "Validar: el sacramento se realizó", "Rechazar este registro",
        "nombre, fecha del sacramento y número de partida",
    ):  # fmt: skip
        assert esperado in html
    assert reverse("validar_confirmar", args=[p.pk]) in html


def test_revisar_una_partida_ya_validada_lleva_a_la_ficha(cliente, parroquia):
    p = borrador(parroquia, estado="VALIDADA")
    r = cliente.get(reverse("revisar", args=[p.pk]))
    assert r.status_code == 302 and r["Location"] == reverse("ficha", args=[p.pk])


def test_confirmar_valida_y_pasa_al_siguiente(cliente, parroco, parroquia):
    a, b = borrador(parroquia, 1), borrador(parroquia, 2)
    r = cliente.post(reverse("validar_confirmar", args=[a.pk]))
    assert r.status_code == 302 and r["Location"] == reverse("revisar", args=[b.pk])
    assert "Registro validado" in cliente.get(r["Location"]).content.decode()
    a.refresh_from_db()
    assert a.estado == "VALIDADA" and a.validada_por == parroco


def test_al_validar_el_ultimo_vuelve_a_la_cola(cliente, parroquia):
    a = borrador(parroquia)
    r = cliente.post(reverse("validar_confirmar", args=[a.pk]), follow=True)
    assert "No quedan más registros por validar" in r.content.decode()


def test_confirmar_dos_veces_avisa_y_no_duplica(cliente, parroquia):
    a = borrador(parroquia)
    cliente.post(reverse("validar_confirmar", args=[a.pk]))
    r = cliente.post(reverse("validar_confirmar", args=[a.pk]), follow=True)
    assert "ya no estaba pendiente" in r.content.decode() and CambioPartida.objects.count() == 1


def test_rechazar_sin_motivo_no_anula(cliente, parroquia):
    a = borrador(parroquia)
    r = cliente.post(reverse("validar_rechazar", args=[a.pk]), {"motivo": "no"}, follow=True)
    assert "Escriba el motivo" in r.content.decode()
    a.refresh_from_db()
    assert a.estado == "BORRADOR"


def test_rechazar_con_motivo_anula_y_queda_en_el_historial(cliente, parroquia):
    a = borrador(parroquia)
    cliente.post(
        reverse("validar_rechazar", args=[a.pk]), {"motivo": "El bautizo no consta en el libro"}
    )
    a.refresh_from_db()
    assert a.estado == "ANULADA"
    assert CambioPartida.objects.get().cambios["Motivo"][1] == "El bautizo no consta en el libro"


def test_el_motivo_se_escapa(cliente, parroquia, parroco):
    a = borrador(parroquia)
    cliente.post(
        reverse("validar_rechazar", args=[a.pk]), {"motivo": "<script>alert(1)</script> falso"}
    )
    html = cliente.get(reverse("ficha", args=[a.pk])).content.decode()
    assert "<script>alert(1)" not in html


# --- validar varios ------------------------------------------------------------------------------------


def test_validar_varios_exige_confirmar_y_valida_solo_lo_marcado(cliente, parroquia):
    a, b, c = (borrador(parroquia, n) for n in (1, 2, 3))
    r = cliente.post(reverse("validar_varios"), {"ids": [str(a.pk), str(b.pk)]}, follow=True)
    assert "Marque la casilla" in r.content.decode()
    assert Partida.objects.filter(estado="VALIDADA").count() == 0
    r = cliente.post(
        reverse("validar_varios"), {"ids": [str(a.pk), str(b.pk)], "confirmo": "1"}, follow=True
    )
    assert "Se validaron 2 registros" in r.content.decode()
    c.refresh_from_db()
    assert Partida.objects.filter(estado="VALIDADA").count() == 2 and c.estado == "BORRADOR"


def test_validar_varios_ignora_ajenos_basura_y_repetidos(cliente, parroquia):
    a, ajena = borrador(parroquia, 1), borrador(ParroquiaFactory(), 2)
    datos = {
        "ids": [str(a.pk), str(a.pk), str(ajena.pk), "no-es-uuid", str(uuid.uuid4())],
        "confirmo": "1",
    }
    r = cliente.post(reverse("validar_varios"), datos, follow=True)
    ajena.refresh_from_db()
    assert "Se validaron 1 registros" in r.content.decode() and ajena.estado == "BORRADOR"


def test_validar_varios_sin_seleccion(cliente):
    r = cliente.post(reverse("validar_varios"), {"confirmo": "1"}, follow=True)
    assert "Seleccione al menos un registro" in r.content.decode()


# --- menú, inicio, ficha ----------------------------------------------------------------------------


def test_el_menu_muestra_validar_con_la_cantidad_solo_al_parroco(client, parroquia, parroco):
    borrador(parroquia, 1)
    borrador(parroquia, 2)
    client.force_login(parroco)
    html = client.get(reverse("inicio")).content.decode()
    assert (
        "nav-validar" in html
        and 'class="nav-insignia"' in html
        and "Tiene <strong>2</strong>" in html
    )
    client.force_login(usuario_con_rol("Secretaría", parroquia))
    html = client.get(reverse("inicio")).content.decode()
    assert "nav-validar" not in html and "por validar" not in html


def test_sin_pendientes_no_hay_insignia_ni_aviso(cliente):
    html = cliente.get(reverse("inicio")).content.decode()
    assert "nav-validar" in html and "nav-insignia" not in html and "aviso-validacion" not in html


def test_la_ficha_ofrece_revisar_y_muestra_quien_valido(cliente, parroquia, parroco):
    p = borrador(parroquia)
    assert (
        reverse("revisar", args=[p.pk])
        in cliente.get(reverse("ficha", args=[p.pk])).content.decode()
    )
    validacion.validar(p.pk, parroco)
    html = cliente.get(reverse("ficha", args=[p.pk])).content.decode()
    assert "Validada por Luis Araya" in html and reverse("revisar", args=[p.pk]) not in html


def test_corregir_una_partida_validada_sin_ser_parroco_borra_quien_la_valido(
    client, parroquia, parroco
):
    p = borrador(parroquia)
    validacion.validar(p.pk, parroco)
    client.force_login(usuario_con_rol("Secretaría", parroquia))
    client.post(reverse("editar", args=[p.pk]), {
        "numero_partida": p.numero_partida, "folio": "", "fecha_sacramento": p.fecha_sacramento.isoformat(),
        "ministro": "", "nombres": "Otro", "apellido_paterno": "Soto", "apellido_materno": "",
        "fecha_nacimiento": "", "lugar_nacimiento": "", "padre": "", "madre": "", "padrino": "", "madrina": "",
    })  # fmt: skip
    p.refresh_from_db()
    assert p.estado == "BORRADOR" and p.validada_por is None and p.validada_en is None
    assert PartidaBautismo.objects.filter(pk=p.pk, estado="BORRADOR").exists()


# --- certificados exigen validación fuera de la demo ----------------------------------------------


def test_en_la_demo_se_certifica_aunque_no_este_validada(client, parroquia):
    p = borrador(parroquia)
    client.force_login(usuario_con_rol("Secretaría", parroquia))
    client.post(reverse("emitir", args=[p.pk]), {"motivo": "PERSONAL"})
    assert EmisionCertificado.objects.count() == 1


def test_con_datos_reales_solo_se_certifica_lo_validado(client, parroquia, settings, parroco):
    settings.CERTIFICADOS_EXIGEN_VALIDACION = True
    p = borrador(parroquia)
    secretaria = usuario_con_rol("Secretaría", parroquia)
    client.force_login(secretaria)
    html = client.get(reverse("ficha", args=[p.pk])).content.decode()
    assert "Emitir certificado" not in html and "el párroco debe validar" in html
    r = client.post(reverse("emitir", args=[p.pk]), {"motivo": "PERSONAL"}, follow=True)
    assert "Solo se pueden emitir certificados de partidas validadas" in r.content.decode()
    assert not EmisionCertificado.objects.exists()
    validacion.validar(p.pk, parroco)
    client.post(reverse("emitir", args=[p.pk]), {"motivo": "PERSONAL"})
    assert EmisionCertificado.objects.count() == 1


# --- registros sin usuario (cargas, datos iniciales) no rompen ninguna pantalla --------------------


def test_registros_sin_creador_ni_validador_se_muestran_bien(cliente, parroquia, parroco):
    p = borrador(parroquia, creado_por=None)
    assert Partida.objects.get(pk=p.pk).creado_por is None
    assert "No consta" in cliente.get(reverse("validar")).content.decode()
    assert "No consta" in cliente.get(reverse("revisar", args=[p.pk])).content.decode()
    validacion.validar(p.pk, parroco)
    CambioPartida.objects.filter(partida=p).first()  # historial con usuario
    from django.db import connection

    with connection.cursor() as c:  # el usuario del historial puede quedar nulo (SET_NULL)
        c.execute("UPDATE sacramentos_cambiopartida SET usuario_id = NULL")
    assert cliente.get(reverse("ficha", args=[p.pk])).status_code == 200


def test_el_aviso_del_inicio_marca_su_icono_sin_afectar_a_la_flecha(cliente, parroquia):
    borrador(parroquia)
    html = cliente.get(reverse("inicio")).content.decode()
    assert "aviso-validacion-icono" in html and "aviso-validacion-accion" in html
