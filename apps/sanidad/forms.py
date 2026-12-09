from django import forms
from django.utils import timezone

from apps.ganaderia.models import Lote
from apps.nucleo.registros import FormularioRegistroAnimal, input_fecha

from .models import EventoSanitario

Tipo = EventoSanitario.Tipo
TIPOS_CON_PRODUCTO = (Tipo.VACUNACION, Tipo.DESPARASITACION, Tipo.VITAMINAS)


def validar_reglas_sanitarias(*, tipo, producto, diagnostico, fecha, proxima_fecha, agregar_error):
    """Reglas compartidas por el formulario individual y el de aplicación a un lote."""
    if tipo in TIPOS_CON_PRODUCTO and not producto:
        agregar_error("producto", "Escribe qué producto se aplicó.")
    if tipo == Tipo.TRATAMIENTO and not diagnostico:
        agregar_error("diagnostico", "Escribe el diagnóstico o el motivo del tratamiento.")
    if proxima_fecha and fecha and proxima_fecha <= fecha:
        agregar_error("proxima_fecha", "La próxima fecha debe ser posterior a la aplicación.")


class FormularioEventoSanitario(FormularioRegistroAnimal):
    class Meta:
        model = EventoSanitario
        fields = [
            "animal", "tipo", "fecha", "producto", "dosis", "diagnostico",
            "periodo_retiro_dias", "proxima_fecha", "aplicado_por", "observaciones",
        ]
        widgets = {"proxima_fecha": input_fecha()}

    def clean_periodo_retiro_dias(self):
        dias = self.cleaned_data["periodo_retiro_dias"]
        if dias > 365:
            raise forms.ValidationError("El retiro no puede pasar de 365 días.")
        return dias

    def clean(self):
        datos = super().clean()
        validar_reglas_sanitarias(
            tipo=datos.get("tipo"), producto=datos.get("producto"), diagnostico=datos.get("diagnostico"),
            fecha=datos.get("fecha"), proxima_fecha=datos.get("proxima_fecha"), agregar_error=self.add_error,
        )
        return datos


class FormularioAplicacionEnLote(forms.Form):
    """Aplica el mismo evento a todos los animales activos de un lote."""

    lote = forms.ModelChoiceField(label="Lote", queryset=Lote.objects.none(), empty_label="Elige un lote")
    tipo = forms.ChoiceField(label="Tipo", choices=EventoSanitario.Tipo.choices)
    fecha = forms.DateField(label="Fecha", widget=input_fecha(), initial=timezone.localdate)
    producto = forms.CharField(label="Producto o medicamento", max_length=120, required=False)
    dosis = forms.CharField(label="Dosis", max_length=60, required=False)
    diagnostico = forms.CharField(label="Diagnóstico o motivo", max_length=200, required=False)
    periodo_retiro_dias = forms.IntegerField(label="Días de retiro", min_value=0, max_value=365, initial=0)
    proxima_fecha = forms.DateField(label="Próxima aplicación o control", required=False, widget=input_fecha())
    aplicado_por = forms.CharField(label="Aplicado por", max_length=120, required=False)
    observaciones = forms.CharField(label="Observaciones", max_length=300, required=False, widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["lote"].queryset = Lote.objects.para_membresia(membresia).filter(activo=True).select_related("finca")
        self.fields["lote"].label_from_instance = lambda lote: f"{lote.nombre} · {lote.finca.nombre}"

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if fecha > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser futura.")
        return fecha

    def clean(self):
        datos = super().clean()
        validar_reglas_sanitarias(
            tipo=datos.get("tipo"), producto=datos.get("producto"), diagnostico=datos.get("diagnostico"),
            fecha=datos.get("fecha"), proxima_fecha=datos.get("proxima_fecha"), agregar_error=self.add_error,
        )
        return datos
