import pytest

from apps.sacramentos.models import Partida, PartidaBautismo
from tests.factories import LibroFactory, ParroquiaFactory, PartidaBautismoFactory, UsuarioFactory


@pytest.fixture
def escenario(db):
    parroquia_a, parroquia_b = ParroquiaFactory(), ParroquiaFactory()
    pa = PartidaBautismoFactory(libro=LibroFactory(parroquia=parroquia_a))
    pb = PartidaBautismoFactory(libro=LibroFactory(parroquia=parroquia_b))
    usuario_a = UsuarioFactory()
    usuario_a.parroquias.add(parroquia_a)
    usuario_b = UsuarioFactory()
    usuario_b.parroquias.add(parroquia_b)
    return pa, pb, usuario_a, usuario_b


def test_usuario_a_no_ve_parroquia_b(escenario):
    pa, pb, usuario_a, usuario_b = escenario
    assert list(Partida.objects.visibles_para(usuario_a).values_list("pk", flat=True)) == [pa.pk]
    assert list(PartidaBautismo.objects.visibles_para(usuario_b)) == [pb]
    assert not Partida.objects.visibles_para(usuario_a).filter(pk=pb.pk).exists()


def test_usuario_sin_parroquias_no_ve_nada(escenario, db):
    assert Partida.objects.visibles_para(UsuarioFactory()).count() == 0


def test_usuario_anonimo_no_ve_nada(escenario):
    from django.contrib.auth.models import AnonymousUser

    assert Partida.objects.visibles_para(AnonymousUser()).count() == 0


def test_superusuario_tampoco_salta_el_alcance(escenario):
    admin = UsuarioFactory(is_superuser=True, is_staff=True)
    assert Partida.objects.visibles_para(admin).count() == 0


def test_home_cuenta_solo_lo_visible(escenario, client):
    from django.contrib.auth.models import Group

    pa, pb, usuario_a, _ = escenario
    usuario_a.groups.add(Group.objects.get(name="Secretaría"))
    client.force_login(usuario_a)
    html = client.get("/").content.decode()
    assert html.count('class="cifra">1<') == 1  # bautizos: solo el de su parroquia
    assert html.count('class="cifra">0<') == 2


def test_admin_del_sistema_no_ve_datos_sacramentales(escenario, client):
    from django.contrib.auth.models import Group

    _, _, usuario_a, _ = escenario
    usuario_a.groups.set([Group.objects.get(name="Administrador del sistema")])
    client.force_login(usuario_a)
    assert client.get("/bautizos/").status_code == 403
    assert "cifra" not in client.get("/").content.decode()
