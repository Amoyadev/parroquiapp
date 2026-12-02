"""Quién puede corregir una partida."""

from .models import Partida

_MODELO = {
    "BAUTISMO": "partidabautismo",
    "CONFIRMACION": "partidaconfirmacion",
    "MATRIMONIO": "partidamatrimonio",
}


def puede_editar(usuario, partida):
    """Párroco y secretaría: cualquier partida de su alcance. Digitador: solo sus borradores."""
    if usuario.has_perm("sacramentos.change_partida") and usuario.has_perm(
        f"sacramentos.change_{_MODELO[partida.tipo_sacramento]}"
    ):
        return True
    return (
        usuario.has_perm("sacramentos.add_partida")
        and partida.creado_por_id == usuario.pk
        and partida.estado == Partida.Estado.BORRADOR
    )
