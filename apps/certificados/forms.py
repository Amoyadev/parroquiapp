from django import forms

from .constantes import MOTIVOS


class EmitirForm(forms.Form):
    motivo = forms.ChoiceField(choices=MOTIVOS)
