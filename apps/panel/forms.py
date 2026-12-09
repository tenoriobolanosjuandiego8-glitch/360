from django import forms
from django.utils import timezone

from apps.fincas.models import Finca
from apps.nucleo.registros import input_fecha


class FormularioReporte(forms.Form):
    desde = forms.DateField(label="Desde", widget=input_fecha())
    hasta = forms.DateField(label="Hasta", widget=input_fecha())
    finca = forms.ModelChoiceField(label="Finca", queryset=Finca.objects.none(), required=False, empty_label="Todas")

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).order_by("nombre")
        hoy = timezone.localdate()
        self.fields["desde"].initial = hoy.replace(day=1)
        self.fields["hasta"].initial = hoy

    def clean(self):
        datos = super().clean()
        if datos.get("desde") and datos.get("hasta") and datos["desde"] > datos["hasta"]:
            self.add_error("hasta", "La fecha final debe ser igual o posterior a la inicial.")
        return datos
