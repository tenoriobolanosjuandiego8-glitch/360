from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, BaseUserCreationForm, PasswordResetForm

Usuario = get_user_model()


class FormularioIngreso(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Correo electrónico"
        self.fields["username"].widget = forms.EmailInput(
            attrs={"autofocus": True, "placeholder": "nombre@empresa.com", "autocomplete": "email"}
        )
        self.fields["password"].label = "Contraseña"
        self.fields["password"].widget = forms.PasswordInput(
            attrs={"placeholder": "Tu contraseña", "autocomplete": "current-password"}
        )
        self.error_messages = {
            **self.error_messages,
            "invalid_login": "El correo o la contraseña no coinciden. Revisa los datos e inténtalo de nuevo.",
        }


class FormularioRegistro(BaseUserCreationForm):
    class Meta:
        model = Usuario
        fields = ("nombres", "apellidos", "correo", "telefono")
        labels = {"telefono": "Teléfono (opcional)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["password1"].label = "Contraseña"
        self.fields["password2"].label = "Confirmar contraseña"
        self.fields["telefono"].required = False

    def clean_correo(self):
        correo = self.cleaned_data["correo"].strip().lower()
        if Usuario.objects.filter(correo__iexact=correo).exists():
            raise forms.ValidationError("Ya existe una cuenta con este correo electrónico.")
        return correo


class FormularioPerfil(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ("nombres", "apellidos", "telefono")
        labels = {"telefono": "Teléfono (opcional)"}


class FormularioRecuperarClave(PasswordResetForm):
    """Igual al de Django, pero busca por el campo ``correo`` y ``esta_activo``."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].label = "Correo electrónico"
        self.fields["email"].widget = forms.EmailInput(
            attrs={"autofocus": True, "placeholder": "nombre@empresa.com", "autocomplete": "email"}
        )

    def get_users(self, email):
        usuarios = Usuario._default_manager.filter(correo__iexact=email, esta_activo=True)
        return (u for u in usuarios if u.has_usable_password())
