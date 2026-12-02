from django import forms

from apps.territorial.models import Parroquia

from .busqueda import TerminoInvalido, interpretar_termino


class BusquedaForm(forms.Form):
    q = forms.CharField(
        label="¿Qué dato recuerda?",
        max_length=100,
        widget=forms.TextInput(
            attrs={
                "class": "form-control form-control-lg",
                "placeholder": "nombre, apellido o RUT",
                "autocomplete": "off",
                "autofocus": True,
            }
        ),
    )
    anio_desde = forms.IntegerField(
        label="Año desde",
        required=False,
        min_value=1500,
        max_value=2100,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    anio_hasta = forms.IntegerField(
        label="Año hasta",
        required=False,
        min_value=1500,
        max_value=2100,
        widget=forms.NumberInput(attrs={"class": "form-control"}),
    )
    parroquia = forms.ModelChoiceField(
        label="Parroquia",
        required=False,
        queryset=Parroquia.objects.none(),
        empty_label="Todas mis parroquias",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        # Solo las parroquias del usuario son elegibles (A01).
        self.fields["parroquia"].queryset = usuario.parroquias.filter(activa=True)

    def clean_q(self):
        termino = self.cleaned_data["q"]
        try:
            interpretar_termino(termino)
        except TerminoInvalido as error:
            raise forms.ValidationError(str(error)) from error
        return termino

    def clean(self):
        datos = super().clean()
        desde, hasta = datos.get("anio_desde"), datos.get("anio_hasta")
        if desde and hasta and desde > hasta:
            raise forms.ValidationError("El año inicial no puede ser mayor que el final.")
        return datos
