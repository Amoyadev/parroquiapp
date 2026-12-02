"""Formularios para añadir partidas una a una (Fase 0, Sprint "Añadir").

Pensados para personal parroquial sin experiencia técnica: campos con nombre claro,
"(opcional)" explícito y mensajes de error en lenguaje cotidiano.
"""

import re

from django import forms
from django.urls import reverse_lazy
from django.utils import timezone

from apps.core.rut import validador_rut
from apps.territorial.models import Parroquia

from .models import Participante, Partida, TipoSacramento

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_FECHAS = ["%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"]
ANIO_MINIMO = 1500


class TextoLimpio(forms.CharField):
    """Texto sin caracteres de control y con los espacios normalizados."""

    def to_python(self, value):
        value = super().to_python(value)
        return " ".join(_CONTROL.sub("", value).split()) if value else value


def _texto(etiqueta, *, obligatorio=False, maximo=150, ayuda="", **extra):
    etiqueta = etiqueta if obligatorio else f"{etiqueta} (opcional)"
    return TextoLimpio(
        label=etiqueta,
        required=obligatorio,
        max_length=maximo,
        help_text=ayuda,
        widget=forms.TextInput(attrs={"class": "form-control", "autocomplete": "off"}),
        **extra,
    )


def _fecha(etiqueta, *, obligatoria=False, ayuda=""):
    return forms.DateField(
        label=etiqueta if obligatoria else f"{etiqueta} (opcional)",
        required=obligatoria,
        help_text=ayuda,
        input_formats=_FECHAS,
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}, format="%Y-%m-%d"),
    )


def campos_persona(prefijo, sufijo=""):
    return {
        f"{prefijo}nombres": _texto(f"Nombres{sufijo}", obligatorio=True),
        f"{prefijo}apellido_paterno": _texto(
            f"Primer apellido{sufijo}", obligatorio=True, maximo=100
        ),
        f"{prefijo}apellido_materno": _texto(f"Segundo apellido{sufijo}", maximo=100),
        f"{prefijo}rut": _texto(
            f"RUT{sufijo}",
            maximo=12,
            ayuda="Si no lo tiene, déjelo en blanco. Ejemplo: 12.345.678-5",
            validators=[validador_rut],
        ),
    }


class AnadirForm(forms.Form):
    """Datos comunes: dónde está anotada la partida y cuándo se celebró."""

    tipo = None
    titulo = ""
    etiqueta_fecha = "Fecha"
    masivo_url = None  # enlace a la carga masiva (Excel) del mismo sacramento
    secciones = ()  # [(título, ayuda, [campos])]
    participantes = ()  # [(campo, rol)]

    parroquia = forms.ModelChoiceField(
        label="Parroquia",
        queryset=Parroquia.objects.none(),
        empty_label=None,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    libro = forms.IntegerField(
        label="Libro N°",
        min_value=1,
        max_value=99999,
        help_text="Número del libro donde está anotada la partida.",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    folio = _texto("Folio", maximo=10, ayuda="Si el libro no lo indica, déjelo en blanco.")
    numero_partida = forms.IntegerField(
        label="Partida N°",
        min_value=1,
        max_value=999999,
        help_text="Número de la partida dentro del libro.",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    ministro = _texto("Sacerdote o ministro")

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.usuario = usuario
        # Solo sus parroquias (A01): un valor ajeno enviado a mano no es una opción válida.
        self.fields["parroquia"].queryset = usuario.parroquias.filter(activa=True)
        self.sin_parroquia = not self.fields["parroquia"].queryset.exists()
        self.fields["fecha_sacramento"] = _fecha(self.etiqueta_fecha, obligatoria=True)
        self.fields.update(self.campos_extra())
        self.order_fields([c for _, _, campos in self.secciones for c in campos])

    def campos_extra(self):
        return {}

    def full_clean(self):
        super().full_clean()
        # Marca en rojo los campos con error (clase de Bootstrap).
        for nombre in self.errors:
            if nombre in self.fields:
                atributos = self.fields[nombre].widget.attrs
                atributos["class"] = f"{atributos.get('class', '')} is-invalid".strip()

    def secciones_renderizadas(self):
        return [
            (titulo, ayuda, [self[nombre] for nombre in campos])
            for titulo, ayuda, campos in self.secciones
        ]

    def clean(self):
        datos = super().clean()
        fecha = datos.get("fecha_sacramento")
        if fecha and (fecha > timezone.localdate() or fecha.year < ANIO_MINIMO):
            self.add_error(
                "fecha_sacramento", "Revise la fecha: no puede ser futura ni anterior al año 1500."
            )
        parroquia, libro, numero = (datos.get(c) for c in ("parroquia", "libro", "numero_partida"))
        if parroquia and libro and numero:
            existe = Partida.objects.filter(
                libro__parroquia=parroquia,
                libro__tipo_sacramento=self.tipo,
                libro__numero=libro,
                numero_partida=numero,
            ).exists()
            if existe:
                self.add_error(
                    "numero_partida", f"Ya existe la partida N° {numero} en el Libro {libro}."
                )
        return datos


class AnadirBautismoForm(AnadirForm):
    tipo = TipoSacramento.BAUTISMO
    masivo_url = reverse_lazy("anadir_excel")
    titulo = "Registrar un bautizo"
    etiqueta_fecha = "Fecha del bautismo"
    secciones = (
        (
            "¿Dónde está anotado?",
            "Estos datos están escritos en el libro parroquial.",
            ["parroquia", "libro", "folio", "numero_partida"],
        ),
        (
            "Persona bautizada",
            "",
            [
                "nombres",
                "apellido_paterno",
                "apellido_materno",
                "rut",
                "fecha_nacimiento",
                "lugar_nacimiento",
            ],
        ),
        ("El bautismo", "", ["fecha_sacramento", "ministro"]),
        (
            "Padres y padrinos",
            "Escriba nombre y apellido.",
            ["padre", "madre", "padrino", "madrina"],
        ),
    )
    participantes = (
        ("padre", Participante.Rol.PADRE),
        ("madre", Participante.Rol.MADRE),
        ("padrino", Participante.Rol.PADRINO),
        ("madrina", Participante.Rol.MADRINA),
    )

    def campos_extra(self):
        return {
            **campos_persona(""),
            "fecha_nacimiento": _fecha("Fecha de nacimiento"),
            "lugar_nacimiento": _texto("Lugar de nacimiento"),
            "padre": _texto("Padre", maximo=200),
            "madre": _texto("Madre", maximo=200),
            "padrino": _texto("Padrino", maximo=200),
            "madrina": _texto("Madrina", maximo=200),
        }

    def clean(self):
        datos = super().clean()
        nacimiento, fecha = datos.get("fecha_nacimiento"), datos.get("fecha_sacramento")
        if nacimiento and fecha and nacimiento > fecha:
            self.add_error("fecha_nacimiento", "No puede ser posterior a la fecha del bautismo.")
        return datos


class AnadirConfirmacionForm(AnadirForm):
    tipo = TipoSacramento.CONFIRMACION
    masivo_url = reverse_lazy("anadir_excel_confirmacion")
    titulo = "Registrar una confirmación"
    etiqueta_fecha = "Fecha de la confirmación"
    secciones = (
        (
            "¿Dónde está anotado?",
            "Estos datos están escritos en el libro parroquial.",
            ["parroquia", "libro", "folio", "numero_partida"],
        ),
        ("Persona confirmada", "", ["nombres", "apellido_paterno", "apellido_materno", "rut"]),
        (
            "La confirmación",
            "",
            ["fecha_sacramento", "ministro", "obispo", "parroquia_bautismo_declarada"],
        ),
        ("Padrinos", "Escriba nombre y apellido.", ["padrino", "madrina"]),
    )
    participantes = (
        ("padrino", Participante.Rol.PADRINO),
        ("madrina", Participante.Rol.MADRINA),
    )

    def campos_extra(self):
        return {
            **campos_persona(""),
            "obispo": _texto("Obispo"),
            "parroquia_bautismo_declarada": _texto(
                "Parroquia donde fue bautizado/a", maximo=200, ayuda="Si la partida lo indica."
            ),
            "padrino": _texto("Padrino", maximo=200),
            "madrina": _texto("Madrina", maximo=200),
        }


class AnadirMatrimonioForm(AnadirForm):
    tipo = TipoSacramento.MATRIMONIO
    masivo_url = reverse_lazy("anadir_excel_matrimonio")
    titulo = "Registrar un matrimonio"
    etiqueta_fecha = "Fecha del matrimonio"
    secciones = (
        (
            "¿Dónde está anotado?",
            "Estos datos están escritos en el libro parroquial.",
            ["parroquia", "libro", "folio", "numero_partida"],
        ),
        (
            "Primer contrayente",
            "",
            ["c1_nombres", "c1_apellido_paterno", "c1_apellido_materno", "c1_rut"],
        ),
        (
            "Segundo contrayente",
            "",
            ["c2_nombres", "c2_apellido_paterno", "c2_apellido_materno", "c2_rut"],
        ),
        ("El matrimonio", "", ["fecha_sacramento", "ministro"]),
        ("Testigos", "Escriba nombre y apellido.", ["testigo1", "testigo2"]),
    )
    participantes = (
        ("testigo1", Participante.Rol.TESTIGO),
        ("testigo2", Participante.Rol.TESTIGO),
    )

    def campos_extra(self):
        return {
            **campos_persona("c1_"),
            **campos_persona("c2_"),
            "testigo1": _texto("Primer testigo", maximo=200),
            "testigo2": _texto("Segundo testigo", maximo=200),
        }

    def clean(self):
        datos = super().clean()
        r1, r2 = datos.get("c1_rut"), datos.get("c2_rut")
        if r1 and r2 and re.sub(r"[.\-\s]", "", r1).upper() == re.sub(r"[.\-\s]", "", r2).upper():
            self.add_error("c2_rut", "Los dos contrayentes no pueden tener el mismo RUT.")
        return datos


FORMULARIOS = {
    TipoSacramento.BAUTISMO: AnadirBautismoForm,
    TipoSacramento.CONFIRMACION: AnadirConfirmacionForm,
    TipoSacramento.MATRIMONIO: AnadirMatrimonioForm,
}


class SubirExcelForm(forms.Form):
    """Parroquia, libro y archivo de la carga masiva de bautizos."""

    parroquia = forms.ModelChoiceField(
        label="Parroquia",
        queryset=Parroquia.objects.none(),
        empty_label=None,
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    libro = forms.IntegerField(
        label="Libro N°",
        min_value=1,
        max_value=99999,
        help_text="Todas las filas de la planilla se guardan en este libro.",
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    archivo = forms.FileField(
        label="Planilla completada",
        help_text="Archivo .xlsx de hasta 2 MB y 2.000 filas.",
        widget=forms.ClearableFileInput(attrs={"class": "form-control", "accept": ".xlsx"}),
    )

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["parroquia"].queryset = usuario.parroquias.filter(activa=True)
        self.sin_parroquia = not self.fields["parroquia"].queryset.exists()
        self.datos_archivo = None

    def clean_archivo(self):
        from .excel import ArchivoInvalido, validar_archivo

        archivo = self.cleaned_data["archivo"]
        try:
            self.datos_archivo = validar_archivo(archivo)
        except ArchivoInvalido as error:
            raise forms.ValidationError(str(error)) from error
        return archivo

    def full_clean(self):
        super().full_clean()
        for nombre in self.errors:
            if nombre in self.fields:
                atributos = self.fields[nombre].widget.attrs
                atributos["class"] = f"{atributos.get('class', '')} is-invalid".strip()
