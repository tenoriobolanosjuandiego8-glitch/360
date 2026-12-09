from decimal import Decimal

from django import forms
from django.utils import timezone

from apps.fincas.models import Finca
from apps.ganaderia.models import Lote
from apps.inventario.models import Producto
from apps.nucleo.registros import input_fecha

from .models import RegistroAlimentacion


class FormularioAlimentacion(forms.ModelForm):
    class Meta:
        model = RegistroAlimentacion
        fields = ["finca", "lote", "producto", "fecha", "cantidad", "animales_atendidos", "observaciones"]

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.membresia = membresia
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).filter(estado=Finca.Estado.ACTIVA).order_by("nombre")
        self.fields["finca"].empty_label = "Elige una finca"
        self.fields["lote"].queryset = Lote.objects.para_membresia(membresia).filter(activo=True).select_related("finca")
        self.fields["lote"].label_from_instance = lambda lote: f"{lote.nombre} · {lote.finca.nombre}"
        self.fields["lote"].empty_label = "Toda la finca"
        self.fields["producto"].queryset = Producto.objects.para_membresia(membresia).filter(
            categoria=Producto.Categoria.ALIMENTO, activo=True
        ).select_related("finca")
        self.fields["producto"].label_from_instance = (
            lambda p: f"{p.nombre} · {p.finca.nombre} (quedan {p.cantidad_actual:g} {p.get_unidad_display().lower()})"
        )
        self.fields["fecha"].widget = input_fecha()
        self.fields["fecha"].initial = timezone.localdate
        self.fields["observaciones"].widget = forms.Textarea(attrs={"rows": 2})

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if fecha > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser futura.")
        return fecha

    def clean(self):
        datos = super().clean()
        finca, lote, producto = datos.get("finca"), datos.get("lote"), datos.get("producto")
        if finca and lote and lote.finca_id != finca.id:
            self.add_error("lote", "Ese lote es de otra finca.")
        if finca and producto and producto.finca_id != finca.id:
            self.add_error("producto", "Ese alimento está guardado en otra finca.")
        return datos


class FormularioFiltroAlimentacion(forms.Form):
    finca = forms.ModelChoiceField(label="Finca", queryset=Finca.objects.none(), required=False, empty_label="Todas")
    desde = forms.DateField(label="Desde", required=False, widget=input_fecha())
    hasta = forms.DateField(label="Hasta", required=False, widget=input_fecha())

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).order_by("nombre")

    def aplicar(self, consulta):
        if not self.is_valid():
            return consulta
        d = self.cleaned_data
        if d["finca"]:
            consulta = consulta.filter(finca=d["finca"])
        if d["desde"]:
            consulta = consulta.filter(fecha__gte=d["desde"])
        if d["hasta"]:
            consulta = consulta.filter(fecha__lte=d["hasta"])
        return consulta
