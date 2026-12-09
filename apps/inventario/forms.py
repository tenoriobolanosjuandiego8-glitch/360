from decimal import Decimal

from django import forms
from django.utils import timezone

from apps.fincas.models import Finca
from apps.nucleo.registros import input_fecha

from .models import MovimientoInventario, Producto


class FormularioProducto(forms.ModelForm):
    existencia_inicial = forms.DecimalField(
        label="Existencia inicial", required=False, min_value=Decimal("0"), max_digits=12, decimal_places=2,
        help_text="Lo que tienes hoy. Después la existencia solo cambia con entradas, salidas y ajustes.",
    )

    class Meta:
        model = Producto
        fields = ["finca", "nombre", "categoria", "unidad", "stock_minimo", "activo", "notas"]

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.membresia = membresia
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).order_by("nombre")
        self.fields["finca"].empty_label = "Elige una finca"
        if self.instance.pk:
            self.fields["finca"].disabled = True
            self.fields["finca"].help_text = "Un producto no cambia de finca."
            del self.fields["existencia_inicial"]

    def clean(self):
        datos = super().clean()
        nombre = (datos.get("nombre") or "").strip()
        finca = datos.get("finca") or (self.instance.finca if self.instance.pk else None)
        if nombre and finca:
            repetidos = Producto.objects.filter(finca=finca, nombre__iexact=nombre)
            if self.instance.pk:
                repetidos = repetidos.exclude(pk=self.instance.pk)
            if repetidos.exists():
                self.add_error("nombre", "Esa finca ya tiene un producto con ese nombre.")
        return datos


class FormularioMovimientoInventario(forms.Form):
    tipo = forms.ChoiceField(label="¿Qué pasó?", choices=MovimientoInventario.Tipo.choices)
    cantidad = forms.DecimalField(label="Cantidad", min_value=Decimal("0"), max_digits=12, decimal_places=2)
    fecha = forms.DateField(label="Fecha", widget=input_fecha(), initial=timezone.localdate)
    costo_unitario = forms.DecimalField(
        label="Costo por unidad", required=False, min_value=Decimal("0"), max_digits=12, decimal_places=2,
        help_text="Solo para entradas. Sirve después para calcular costos.",
    )
    detalle = forms.CharField(label="Detalle", max_length=200, required=False,
                              widget=forms.TextInput(attrs={"placeholder": "Ej. proveedor, motivo o factura"}))

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if fecha > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser futura.")
        return fecha

    def clean(self):
        datos = super().clean()
        if datos.get("tipo") in ("entrada", "salida") and datos.get("cantidad") is not None and datos["cantidad"] <= 0:
            self.add_error("cantidad", "La cantidad debe ser mayor que cero.")
        return datos


class FormularioFiltroProductos(forms.Form):
    q = forms.CharField(label="Buscar", required=False, widget=forms.TextInput(attrs={"placeholder": "Nombre del producto"}))
    finca = forms.ModelChoiceField(label="Finca", queryset=Finca.objects.none(), required=False, empty_label="Todas")
    categoria = forms.ChoiceField(label="Categoría", required=False, choices=[("", "Todas"), *Producto.Categoria.choices])
    bajo = forms.BooleanField(label="Solo con existencia baja", required=False)

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).order_by("nombre")

    def aplicar(self, consulta):
        if not self.is_valid():
            return consulta
        d = self.cleaned_data
        if d["q"]:
            consulta = consulta.filter(nombre__icontains=d["q"])
        if d["finca"]:
            consulta = consulta.filter(finca=d["finca"])
        if d["categoria"]:
            consulta = consulta.filter(categoria=d["categoria"])
        if d["bajo"]:
            from django.db.models import F, Q
            consulta = consulta.filter(Q(stock_minimo__gt=0) & Q(cantidad_actual__lte=F("stock_minimo")), activo=True)
        return consulta
