from datetime import date

from django import forms

from apps.core.texto import limpiar_texto
from apps.territorial.models import Parroquia

from .busqueda import TerminoInvalido, interpretar_termino
from .models import TipoSacramento

MIN_CRITERIO = 3


class BusquedaForm(forms.Form):
    """Buscador para atención a público: un dato principal y filtros siempre visibles."""

    q = forms.CharField(
        label="Nombre, apellido o RUT",
        required=False,
        max_length=100,
        widget=forms.TextInput(
            attrs={
                "class": "form-control form-control-lg",
                "placeholder": "Ej.: Soto, Juan Soto o 12.345.678-5",
                "autocomplete": "off",
                "autofocus": True,
            }
        ),
    )
    parroquia = forms.ModelChoiceField(
        label="Parroquia",
        required=False,
        queryset=Parroquia.objects.none(),
        empty_label="Todas mis parroquias",
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    presbitero = forms.CharField(
        label="Presbítero",
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Ej.: Araya"}),
    )
    libro = forms.IntegerField(
        label="Libro N°",
        required=False,
        min_value=1,
        max_value=99999,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    partida = forms.IntegerField(
        label="Partida N°",
        required=False,
        min_value=1,
        max_value=999999,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    padres = forms.CharField(
        label="Nombre del padre o madre",
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Ej.: Rosa Valdés"}),
    )
    padrino = forms.CharField(
        label="Padrino o madrina",
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Ej.: María Soto"}),
    )
    testigo = forms.CharField(
        label="Testigo",
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Ej.: Pedro Rojas"}),
    )
    fecha_desde = forms.DateField(
        label="Desde (fecha)",
        required=False,
        min_value=date(1500, 1, 1),
        max_value=date(2100, 12, 31),
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}, format="%Y-%m-%d"),
    )
    fecha_hasta = forms.DateField(
        label="Hasta (fecha)",
        required=False,
        min_value=date(1500, 1, 1),
        max_value=date(2100, 12, 31),
        widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}, format="%Y-%m-%d"),
    )

    def __init__(self, *args, usuario, tipo=None, **kwargs):
        super().__init__(*args, **kwargs)
        # Solo las parroquias del usuario son elegibles (A01).
        self.fields["parroquia"].queryset = usuario.parroquias.filter(activa=True)
        self.varias_parroquias = self.fields["parroquia"].queryset.count() > 1
        if tipo != TipoSacramento.BAUTISMO:
            del self.fields["padres"]  # solo el bautismo registra a los padres
        if tipo != TipoSacramento.CONFIRMACION:
            del self.fields["padrino"]
        if tipo != TipoSacramento.MATRIMONIO:
            del self.fields["testigo"]

    def clean_q(self):
        termino = limpiar_texto(self.cleaned_data.get("q"))
        if not termino:
            return ""
        try:
            interpretar_termino(termino)
        except TerminoInvalido as error:
            raise forms.ValidationError(str(error)) from error
        return termino

    def clean_presbitero(self):
        return limpiar_texto(self.cleaned_data.get("presbitero"))

    def clean_padrino(self):
        return limpiar_texto(self.cleaned_data.get("padrino"))

    def clean_testigo(self):
        return limpiar_texto(self.cleaned_data.get("testigo"))

    def clean_padres(self):
        return limpiar_texto(self.cleaned_data.get("padres"))

    def clean(self):
        datos = super().clean()
        desde, hasta = datos.get("fecha_desde"), datos.get("fecha_hasta")
        if desde and hasta and desde > hasta:
            raise forms.ValidationError("La fecha inicial no puede ser posterior a la final.")
        if not self.errors:
            # Para no entregar listados completos hace falta un dato que acote la búsqueda.
            acota = (
                datos.get("q")
                or len(datos.get("presbitero") or "") >= MIN_CRITERIO
                or len(datos.get("padres") or "") >= MIN_CRITERIO
                or len(datos.get("padrino") or "") >= MIN_CRITERIO
                or len(datos.get("testigo") or "") >= MIN_CRITERIO
                or (datos.get("libro") and datos.get("partida"))
            )
            if not acota:
                raise forms.ValidationError(
                    "Escriba un nombre o RUT, o el presbítero, o el libro y el número de partida."
                )
        return datos
