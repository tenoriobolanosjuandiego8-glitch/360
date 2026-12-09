from django import forms

from apps.fincas.models import Finca
from apps.nucleo.archivos import MixinArchivosReemplazables

from .models import Empresa, Membresia
from .roles import DESCRIPCION_DE_ROL, ROLES_CON_TODAS_LAS_FINCAS, Rol


class FormularioCrearEmpresa(forms.ModelForm):
    class Meta:
        model = Empresa
        fields = ["nombre", "nit", "departamento", "municipio"]
        labels = {"nombre": "Nombre de la empresa", "nit": "NIT (opcional)"}
        widgets = {"nombre": forms.TextInput(attrs={"placeholder": "Ej. Ganadería El Roble"})}


class FormularioConfiguracionEmpresa(MixinArchivosReemplazables, forms.ModelForm):
    campos_archivo = ("logo",)

    class Meta:
        model = Empresa
        fields = [
            "nombre", "razon_social", "nit", "descripcion", "telefono", "correo",
            "direccion", "departamento", "municipio", "logo",
        ]
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 3})}


class FormularioUnirse(forms.Form):
    codigo = forms.CharField(
        label="Código de invitación", max_length=12,
        widget=forms.TextInput(attrs={"placeholder": "Ej. K7M2QX9A", "autocomplete": "off"}),
    )


class CampoFincas(forms.ModelMultipleChoiceField):
    def label_from_instance(self, finca):
        return finca.nombre


class _FormularioRolYFincas(forms.Form):
    """Base para invitar y editar miembros: rol (limitado a lo que el actor puede otorgar) y fincas."""

    rol = forms.ChoiceField(label="Rol")
    fincas = CampoFincas(
        label="Fincas a las que tendrá acceso",
        queryset=Finca.objects.none(),
        required=False,
        widget=forms.CheckboxSelectMultiple(attrs={"class": "lista-casillas"}),
        help_text="Solo aplica a mayordomo, veterinario y trabajador. Propietario, administrador "
                  "y financiero ven todas las fincas.",
    )

    def __init__(self, *args, empresa, roles_permitidos, **kwargs):
        super().__init__(*args, **kwargs)
        self.empresa = empresa
        self.fields["rol"].choices = [(r, Rol(r).label) for r in roles_permitidos]
        self.fields["fincas"].queryset = Finca.objects.filter(empresa=empresa).order_by("nombre")

    def clean(self):
        datos = super().clean()
        rol = datos.get("rol")
        fincas = datos.get("fincas")
        if rol and rol not in ROLES_CON_TODAS_LAS_FINCAS and not fincas:
            self.add_error("fincas", "Elige al menos una finca para este rol.")
        return datos

    @property
    def opciones_de_rol(self):
        """Lista para dibujar el selector de rol con su descripción."""
        return [
            {
                "valor": valor,
                "etiqueta": etiqueta,
                "descripcion": DESCRIPCION_DE_ROL[Rol(valor)],
                "todas_las_fincas": valor in ROLES_CON_TODAS_LAS_FINCAS,
            }
            for valor, etiqueta in self.fields["rol"].choices
        ]


class FormularioInvitacion(_FormularioRolYFincas):
    correo = forms.EmailField(
        label="Correo de la persona",
        widget=forms.EmailInput(attrs={"placeholder": "nombre@correo.com", "autocomplete": "off"}),
        help_text="Debe ser el mismo correo con el que ella creará o ya tiene su cuenta.",
    )
    field_order = ["correo", "rol", "fincas"]


class FormularioMiembro(_FormularioRolYFincas):
    pass


class FormularioTransferirPropiedad(forms.Form):
    nuevo_propietario = forms.ModelChoiceField(label="Nuevo propietario", queryset=Membresia.objects.none())
    clave = forms.CharField(
        label="Tu contraseña", widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
        help_text="La pedimos para confirmar que eres tú quien transfiere la empresa.",
    )
    confirmar = forms.BooleanField(
        label="Entiendo que dejaré de ser el propietario y pasaré a ser administrador."
    )

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.membresia = membresia
        self.fields["nuevo_propietario"].queryset = (
            Membresia.objects.filter(empresa=membresia.empresa, estado=Membresia.Estado.ACTIVA)
            .exclude(pk=membresia.pk)
            .select_related("usuario")
        )
        self.fields["nuevo_propietario"].label_from_instance = (
            lambda m: f"{m.usuario.nombre_completo} ({m.get_rol_display()})"
        )

    def clean_clave(self):
        clave = self.cleaned_data["clave"]
        if not self.membresia.usuario.check_password(clave):
            raise forms.ValidationError("La contraseña no es correcta.")
        return clave
