from django import forms
from django.contrib.auth.forms import AuthenticationForm

MENSAJE_GENERICO = "Usuario o contraseña incorrectos."


class FormularioLogin(AuthenticationForm):
    """Formulario de ingreso con mensaje de error genérico (no revela qué falló)."""

    error_messages = {"invalid_login": MENSAJE_GENERICO, "inactive": MENSAJE_GENERICO}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget = forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Usuario",
                "autocomplete": "username",
                "autofocus": True,
            }
        )
        self.fields["password"].widget = forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "Contraseña",
                "autocomplete": "current-password",
            }
        )
