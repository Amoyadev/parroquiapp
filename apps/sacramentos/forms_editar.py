"""Formularios de edición: los de alta sin la ubicación (parroquia y libro) ni el RUT."""

from django.core.exceptions import ValidationError

from .forms_anadir import (
    AnadirBautismoForm,
    AnadirConfirmacionForm,
    AnadirMatrimonioForm,
)
from .models import Participante, Partida, TipoSacramento

# Campos que una corrección nunca toca.
INTOCABLES = ("parroquia", "libro")


def participantes_por_campo(partida, especificacion):
    """{campo del formulario: Participante o None}; los campos con el mismo rol van en orden."""
    existentes = {}
    for p in partida.participantes.order_by("creado_en"):
        existentes.setdefault(p.rol, []).append(p)
    usados = {}
    resultado = {}
    for campo, rol in especificacion:
        indice = usados.get(rol, 0)
        lista = existentes.get(rol, [])
        resultado[campo] = lista[indice] if indice < len(lista) else None
        usados[rol] = indice + 1
    return resultado


def valores_actuales(partida):
    """Valores del formulario a partir de la partida (clase concreta) guardada."""
    inicial = {
        "numero_partida": partida.numero_partida,
        "folio": partida.folio or "",
        "fecha_sacramento": partida.fecha_sacramento,
        "ministro": partida.ministro,
    }
    persona = partida.persona
    if partida.tipo_sacramento == TipoSacramento.MATRIMONIO:
        for prefijo, p in (("c1_", partida.contrayente_1), ("c2_", partida.contrayente_2)):
            inicial[f"{prefijo}nombres"] = p.nombres
            inicial[f"{prefijo}apellido_paterno"] = p.apellido_paterno
            inicial[f"{prefijo}apellido_materno"] = p.apellido_materno
    else:
        inicial.update(
            nombres=persona.nombres,
            apellido_paterno=persona.apellido_paterno,
            apellido_materno=persona.apellido_materno,
        )
    if partida.tipo_sacramento == TipoSacramento.BAUTISMO:
        inicial.update(
            fecha_nacimiento=partida.fecha_nacimiento,
            lugar_nacimiento=partida.lugar_nacimiento,
            padre=partida.nombre_padre,
            madre=partida.nombre_madre,
        )
    if partida.tipo_sacramento == TipoSacramento.CONFIRMACION:
        inicial.update(
            obispo=partida.obispo,
            parroquia_bautismo_declarada=partida.parroquia_bautismo_declarada,
        )
    return inicial


class EditarMixin:
    """Convierte un formulario de alta en uno de edición sobre ``instance``.

    ``solo`` limita los campos (edición en la fila de una tabla): los demás no se tocan.
    """

    def __init__(self, *args, instance, usuario, solo=None, **kwargs):
        self.instance = instance
        super().__init__(*args, usuario=usuario, **kwargs)
        self.sin_parroquia = False
        actuales = valores_actuales(instance)
        for campo, participante in participantes_por_campo(instance, self.participantes).items():
            if participante:  # los padres del bautizo ya vienen de la partida
                actuales[campo] = participante.nombre_texto
            else:
                actuales.setdefault(campo, "")
        self.initial = {**actuales, **self.initial}
        for nombre in list(self.fields):
            if nombre in INTOCABLES or nombre.endswith("rut"):
                del self.fields[nombre]
            elif solo is not None and nombre not in solo:
                del self.fields[nombre]

    def secciones_renderizadas(self):
        secciones = []
        for titulo, ayuda, campos in self.secciones:
            presentes = [self[c] for c in campos if c in self.fields]
            if presentes:
                secciones.append((titulo, ayuda, presentes))
        return secciones

    def clean(self):
        datos = super().clean()
        numero = datos.get("numero_partida")
        if numero and numero != self.instance.numero_partida:
            repetida = (
                Partida.objects.filter(libro=self.instance.libro, numero_partida=numero)
                .exclude(pk=self.instance.pk)
                .exists()
            )
            if repetida:
                self.add_error(
                    "numero_partida",
                    f"Ya existe la partida N° {numero} en el Libro {self.instance.libro.numero}.",
                )
        return datos


class EditarBautismoForm(EditarMixin, AnadirBautismoForm):
    titulo = "Editar un bautizo"


class EditarConfirmacionForm(EditarMixin, AnadirConfirmacionForm):
    titulo = "Editar una confirmación"


class EditarMatrimonioForm(EditarMixin, AnadirMatrimonioForm):
    titulo = "Editar un matrimonio"


FORMULARIOS_EDICION = {
    TipoSacramento.BAUTISMO: EditarBautismoForm,
    TipoSacramento.CONFIRMACION: EditarConfirmacionForm,
    TipoSacramento.MATRIMONIO: EditarMatrimonioForm,
}

__all__ = ["FORMULARIOS_EDICION", "Participante", "ValidationError", "participantes_por_campo"]
