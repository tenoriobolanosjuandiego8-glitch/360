from django import forms
from django.utils import timezone

from apps.fincas.models import Finca
from apps.nucleo.registros import input_fecha

from .models import Empleado


class FormularioEmpleado(forms.ModelForm):
    class Meta:
        model = Empleado
        fields = [
            "nombres", "apellidos", "documento", "cargo", "finca", "telefono",
            "fecha_ingreso", "estado", "fecha_retiro", "salario_mensual", "notas",
        ]
        widgets = {"fecha_ingreso": input_fecha(), "fecha_retiro": input_fecha()}

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.membresia = membresia
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).order_by("nombre")
        self.fields["finca"].empty_label = "Sin finca fija"
        self.fields["fecha_ingreso"].initial = timezone.localdate
        # El salario solo lo ve y lo cambia quien administra las finanzas.
        if not membresia.tiene_permiso("finanzas.administrar"):
            del self.fields["salario_mensual"]

    def clean_documento(self):
        documento = "".join(self.cleaned_data["documento"].split())
        if documento:
            digitos = "".join(caracter for caracter in documento if caracter.isdigit())
            repetidos = Empleado.objects.filter(empresa=self.membresia.empresa).exclude(documento="")
            if self.instance.pk:
                repetidos = repetidos.exclude(pk=self.instance.pk)
            if any("".join(caracter for caracter in existente.documento if caracter.isdigit()) == digitos for existente in repetidos):
                raise forms.ValidationError("Ya hay un empleado con esa cédula.")
        return documento

    def clean(self):
        datos = super().clean()
        ingreso, retiro, estado = datos.get("fecha_ingreso"), datos.get("fecha_retiro"), datos.get("estado")
        if estado == Empleado.Estado.RETIRADO and not retiro:
            self.add_error("fecha_retiro", "Indica cuándo se retiró.")
        if estado == Empleado.Estado.ACTIVO:
            datos["fecha_retiro"] = None
        if ingreso and retiro and retiro < ingreso:
            self.add_error("fecha_retiro", "No puede ser anterior a la fecha de ingreso.")
        if ingreso and ingreso > timezone.localdate():
            self.add_error("fecha_ingreso", "La fecha de ingreso no puede ser futura.")
        return datos


class FormularioFiltroEmpleados(forms.Form):
    q = forms.CharField(label="Buscar", required=False, widget=forms.TextInput(attrs={"placeholder": "Nombre o cargo"}))
    finca = forms.ModelChoiceField(label="Finca", queryset=Finca.objects.none(), required=False, empty_label="Todas")
    estado = forms.ChoiceField(label="Estado", required=False, choices=[("", "Todos"), *Empleado.Estado.choices])

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).order_by("nombre")

    def aplicar(self, consulta):
        if not self.is_valid():
            return consulta
        d = self.cleaned_data
        if d["q"]:
            from django.db.models import Q
            consulta = consulta.filter(Q(nombres__icontains=d["q"]) | Q(apellidos__icontains=d["q"]) | Q(cargo__icontains=d["q"]))
        if d["finca"]:
            consulta = consulta.filter(finca=d["finca"])
        if d["estado"]:
            consulta = consulta.filter(estado=d["estado"])
        return consulta
