import pytest
from django.db import IntegrityError, transaction

from apps.sacramentos.models import TipoSacramento
from tests.factories import LibroFactory, PartidaBautismoFactory


@pytest.mark.django_db
def test_numero_de_partida_es_unico_por_libro():
    libro = LibroFactory()
    PartidaBautismoFactory(libro=libro, numero_partida=7)
    with pytest.raises(IntegrityError), transaction.atomic():
        PartidaBautismoFactory(libro=libro, numero_partida=7, folio="2")


@pytest.mark.django_db
def test_folio_es_opcional_y_el_mismo_numero_vale_en_otro_libro():
    a = PartidaBautismoFactory(numero_partida=1, folio=None)
    b = PartidaBautismoFactory(numero_partida=1, folio="3")
    assert a.folio is None and b.folio == "3"


@pytest.mark.django_db
def test_tipo_sacramento_se_fija_en_la_subclase():
    assert PartidaBautismoFactory().tipo_sacramento == TipoSacramento.BAUTISMO
