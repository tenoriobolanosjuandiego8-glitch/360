from django import forms

from apps.empresas.models import Membresia
from apps.nucleo.archivos import MixinArchivosReemplazables

from .models import Finca


class FormularioFinca(MixinArchivosReemplazables, forms.ModelForm):
    campos_archivo = ("foto",)

    class Meta:
        model = Finca
        fields = [
            "nombre", "departamento", "municipio", "direccion",
            "area_hectareas", "capacidad", "responsable", "descripcion", "estado", "foto",
        ]
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, empresa, **kwargs):
        super().__init__(*args, **kwargs)
        self.empresa = empresa
        campo = self.fields["responsable"]
        # Solo miembros activos de ESTA empresa pueden ser responsables.
        campo.queryset = Membresia.objects.filter(
            empresa=empresa, estado=Membresia.Estado.ACTIVA
        ).select_related("usuario")
        campo.label_from_instance = lambda m: f"{m.usuario.nombre_completo} ({m.get_rol_display()})"
        campo.required = False

    def clean_nombre(self):
        nombre = self.cleaned_data["nombre"].strip()
        repetidas = Finca.objects.filter(empresa=self.empresa, nombre__iexact=nombre)
        if self.instance.pk:
            repetidas = repetidas.exclude(pk=self.instance.pk)
        if repetidas.exists():
            raise forms.ValidationError("Ya tienes una finca con ese nombre.")
        return nombre
