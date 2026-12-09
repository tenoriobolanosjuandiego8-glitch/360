from django import forms
from django.db.models import Q
from django.utils import timezone

from apps.fincas.models import Finca
from apps.ganaderia.models import Animal
from apps.nucleo.registros import input_fecha

from .models import Transaccion

Tipo = Transaccion.Tipo


class FormularioTransaccion(forms.ModelForm):
    class Meta:
        model = Transaccion
        fields = ["tipo", "categoria", "fecha", "monto", "descripcion", "tercero", "comprobante", "finca", "animal"]

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.membresia = membresia
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).order_by("nombre")
        self.fields["finca"].empty_label = "Toda la empresa"
        self.fields["animal"].queryset = Animal.objects.para_membresia(membresia).order_by("numero_arete")
        self.fields["animal"].label_from_instance = lambda a: f"{a.numero_arete} · {a.nombre or a.get_especie_display()}"
        self.fields["animal"].empty_label = "Ninguno"
        self.fields["animal"].help_text = "Útil en la venta o compra de un animal."
        self.fields["fecha"].widget = input_fecha()
        self.fields["fecha"].initial = timezone.localdate
        self.fields["categoria"].choices = [
            ("", "Elige una categoría"),
            ("Ingresos", [(c, Transaccion.Categoria(c).label) for c in Transaccion.CATEGORIAS_DE_INGRESO]),
            ("Gastos", [(v, e) for v, e in Transaccion.Categoria.choices if v not in Transaccion.CATEGORIAS_DE_INGRESO]),
        ]

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if fecha > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser futura.")
        return fecha

    def clean(self):
        datos = super().clean()
        tipo, categoria = datos.get("tipo"), datos.get("categoria")
        if tipo and categoria and (tipo == Tipo.INGRESO) != (categoria in Transaccion.CATEGORIAS_DE_INGRESO):
            self.add_error("categoria", "Esa categoría no corresponde a un " + ("ingreso." if tipo == Tipo.INGRESO else "gasto."))
        return datos


class FormularioFiltroTransacciones(forms.Form):
    q = forms.CharField(label="Buscar", required=False, widget=forms.TextInput(attrs={"placeholder": "Descripción o tercero"}))
    tipo = forms.ChoiceField(label="Tipo", required=False, choices=[("", "Todos"), *Transaccion.Tipo.choices])
    categoria = forms.ChoiceField(label="Categoría", required=False, choices=[("", "Todas"), *Transaccion.Categoria.choices])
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
        if d["q"]:
            consulta = consulta.filter(Q(descripcion__icontains=d["q"]) | Q(tercero__icontains=d["q"]))
        for campo in ("tipo", "categoria", "finca"):
            if d[campo]:
                consulta = consulta.filter(**{campo: d[campo]})
        if d["desde"]:
            consulta = consulta.filter(fecha__gte=d["desde"])
        if d["hasta"]:
            consulta = consulta.filter(fecha__lte=d["hasta"])
        return consulta
