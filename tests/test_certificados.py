from datetime import date

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.auditoria.models import EventoAuditoria, OperacionNoPermitida
from apps.certificados.models import EmisionCertificado, calcular_hash
from apps.sacramentos.models import Participante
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
    return ParroquiaFactory(codigo="TST", parroco_actual="Pbro. Luis Araya")


@pytest.fixture
def partida(parroquia):
    p = PartidaBautismoFactory(
        libro=LibroFactory(parroquia=parroquia),
        persona=PersonaFactory(rut="12345678-5"),
        numero_partida=89,
        folio="45",
        fecha_sacramento=date(1962, 3, 14),
        ministro="Pbro. Juan Morales",
    )
    Participante.objects.create(partida=p, rol="PADRE", nombre_texto="Antonio Soto")
    Participante.objects.create(partida=p, rol="MADRE", nombre_texto="Rosa Valdés")
    return p


@pytest.fixture
def secretaria(parroquia):
    return usuario_con_rol("Secretaría", parroquia, first_name="María", last_name="Pérez")


@pytest.fixture
def cliente(client, secretaria):
    client.force_login(secretaria)
    return client


def emitir(cliente, partida, motivo="PERSONAL"):
    return cliente.post(reverse("emitir", args=[partida.pk]), {"motivo": motivo})


def test_emitir_crea_registro_y_redirige_a_la_hoja(cliente, partida, secretaria):
    r = emitir(cliente, partida)
    emision = EmisionCertificado.objects.get()
    assert r.status_code == 302 and r["Location"] == reverse("certificado", args=[emision.pk])
    anio = timezone.localdate().year
    assert emision.folio_emision == f"TST-{anio}-000001"
    assert emision.emitido_por == secretaria and emision.es_demo is True
    assert emision.integridad_ok()


def test_el_correlativo_avanza_y_es_por_parroquia(cliente, partida, parroquia):
    emitir(cliente, partida)
    emitir(cliente, partida)
    otra = ParroquiaFactory(codigo="OTR")
    ajena = PartidaBautismoFactory(libro=LibroFactory(parroquia=otra))
    cliente2 = Client()
    cliente2.force_login(usuario_con_rol("Secretaría", otra))
    emitir(cliente2, ajena)
    folios = sorted(EmisionCertificado.objects.values_list("folio_emision", flat=True))
    anio = timezone.localdate().year
    assert folios == [f"OTR-{anio}-000001", f"TST-{anio}-000001", f"TST-{anio}-000002"]


def test_la_hoja_tiene_marca_de_agua_folio_y_datos(cliente, partida):
    emitir(cliente, partida)
    emision = EmisionCertificado.objects.get()
    html = cliente.get(reverse("certificado", args=[emision.pk])).content.decode()
    for esperado in (
        "SIN VALIDEZ",
        "DOCUMENTO DE DEMOSTRACIÓN",
        emision.folio_emision,
        "Certificado de Bautismo",
        partida.libro.parroquia.nombre,
        "Juan Carlos Soto Valdés",
        "12.345.678-5",
        "Libro N° ",
        "folio 45, partida N° 89",
        "Pbro. Luis Araya",
        "María Pérez",
        "Antonio Soto y Rosa Valdés",
    ):
        assert esperado in html
    assert "data-imprimir" in html and "style=" not in html and "<script>" not in html


def test_sin_marca_de_agua_cuando_deja_de_ser_demo(cliente, partida, settings):
    settings.CERTIFICADOS_ES_DEMO = False
    emitir(cliente, partida)
    emision = EmisionCertificado.objects.get()
    assert emision.es_demo is False
    assert (
        "SIN VALIDEZ" not in cliente.get(reverse("certificado", args=[emision.pk])).content.decode()
    )


def test_la_emision_conserva_lo_emitido_aunque_la_partida_cambie(cliente, partida):
    emitir(cliente, partida)
    emision = EmisionCertificado.objects.get()
    partida.persona.nombres = "Otro Nombre"
    partida.persona.save()
    html = cliente.get(reverse("certificado", args=[emision.pk])).content.decode()
    assert "Juan Carlos Soto Valdés" in html and "Otro Nombre" not in html
    assert emision.integridad_ok()


def test_detecta_alteracion_del_contenido(cliente, partida):
    emitir(cliente, partida)
    emision = EmisionCertificado.objects.get()
    manipulado = {**emision.contenido, "texto": "otro texto"}
    assert calcular_hash(manipulado, emision.folio_emision) != emision.hash_contenido
    # Simula una alteración directa en BD (sin pasar por el modelo) y la hoja lo advierte.
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE certificados_emisioncertificado SET contenido = %s::jsonb WHERE id = %s",
            ['{"alterado": true}', str(emision.pk)],
        )
    emision.refresh_from_db()
    assert not emision.integridad_ok()


def test_emitir_registra_auditoria_imprimir(cliente, partida, secretaria):
    emitir(cliente, partida, motivo="MATRIMONIO")
    evento = EventoAuditoria.objects.get(tipo="IMPRIMIR", usuario=secretaria)
    assert evento.detalle["folio"].startswith("TST-") and evento.detalle["motivo"] == "MATRIMONIO"
    assert "Soto" not in str(evento.detalle)  # sin datos personales


def test_motivo_invalido_es_400(cliente, partida):
    assert emitir(cliente, partida, motivo="inventado").status_code == 400
    assert not EmisionCertificado.objects.exists()


def test_emitir_exige_post(cliente, partida):
    assert cliente.get(reverse("emitir", args=[partida.pk])).status_code == 405


def test_emitir_exige_csrf(partida, secretaria):
    estricto = Client(enforce_csrf_checks=True)
    estricto.force_login(secretaria)
    assert (
        estricto.post(reverse("emitir", args=[partida.pk]), {"motivo": "PERSONAL"}).status_code
        == 403
    )
    assert not EmisionCertificado.objects.exists()


def test_otra_parroquia_no_puede_emitir_ni_ver(cliente, partida):
    emitir(cliente, partida)
    emision = EmisionCertificado.objects.get()
    otra = ParroquiaFactory()
    intruso = Client()
    intruso.force_login(usuario_con_rol("Secretaría", otra))
    assert emitir(intruso, partida).status_code == 404
    assert intruso.get(reverse("certificado", args=[emision.pk])).status_code == 404
    assert EmisionCertificado.objects.count() == 1
    assert EventoAuditoria.objects.filter(tipo="ACCESO_DENEGADO").count() == 2


def test_la_emision_es_inmutable(cliente, partida):
    emitir(cliente, partida)
    emision = EmisionCertificado.objects.get()
    emision.motivo = "OTRO"
    with pytest.raises(OperacionNoPermitida):
        emision.save()
    with pytest.raises(OperacionNoPermitida):
        emision.delete()
    with pytest.raises(OperacionNoPermitida):
        EmisionCertificado.objects.update(motivo="OTRO")
    with pytest.raises(OperacionNoPermitida):
        EmisionCertificado.objects.all().delete()


def test_certificado_de_partida_en_borrador_lleva_advertencia(cliente, partida):
    assert partida.estado == "BORRADOR"
    emitir(cliente, partida)
    emision = EmisionCertificado.objects.get()
    assert (
        "pendiente de validación"
        in cliente.get(reverse("certificado", args=[emision.pk])).content.decode()
    )


# --- páginas de error ------------------------------------------------------------


def test_404_propio_sin_trazas(cliente):
    r = cliente.get("/no-existe/")
    html = r.content.decode()
    assert r.status_code == 404 and "No encontrado" in html and "Traceback" not in html


def test_403_propio_para_perfil_sin_permiso(client, parroquia):
    client.force_login(usuario_con_rol("Administrador del sistema"))
    r = client.get(reverse("bautizos"))
    assert r.status_code == 403 and "Acceso no autorizado" in r.content.decode()
    assert EventoAuditoria.objects.filter(tipo="ACCESO_DENEGADO").exists()
