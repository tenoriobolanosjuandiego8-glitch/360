from datetime import date

from django import forms
from django.utils import timezone

from apps.fincas.models import Finca
from apps.nucleo.archivos import MixinArchivosReemplazables

from .models import Animal, Especie, Lote, MovimientoAnimal, Raza


def _input_fecha():
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class FormularioAnimal(MixinArchivosReemplazables, forms.ModelForm):
    campos_archivo = ("foto",)

    class Meta:
        model = Animal
        fields = [
            "numero_arete", "nombre", "especie", "raza", "sexo", "fecha_nacimiento",
            "finca", "lote", "madre", "padre", "procedencia", "observaciones", "foto",
        ]
        widgets = {"fecha_nacimiento": _input_fecha(), "observaciones": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.membresia = membresia
        empresa = membresia.empresa

        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).order_by("nombre")
        self.fields["finca"].empty_label = "Elige una finca"
        self.fields["raza"].queryset = Raza.objects.filter(empresa=empresa)
        self.fields["raza"].label_from_instance = lambda r: f"{r.nombre} ({r.get_especie_display()})"

        lotes = Lote.objects.para_membresia(membresia).filter(activo=True).select_related("finca")
        if self.instance.pk:
            lotes = lotes.filter(finca_id=self.instance.finca_id)
        self.fields["lote"].queryset = lotes
        self.fields["lote"].label_from_instance = lambda lote: f"{lote.nombre} · {lote.finca.nombre}"

        parientes = Animal.objects.para_membresia(membresia)
        if self.instance.pk:
            parientes = parientes.exclude(pk=self.instance.pk)
        self.fields["madre"].queryset = parientes.filter(sexo=Animal.Sexo.HEMBRA)
        self.fields["padre"].queryset = parientes.filter(sexo=Animal.Sexo.MACHO)

        if self.instance.pk:
            # La finca solo cambia con un traslado, para que quede en el historial.
            self.fields["finca"].disabled = True
            self.fields["finca"].help_text = "Para cambiarla, usa «Registrar movimiento» en la ficha del animal."

    def clean_numero_arete(self):
        arete = self.cleaned_data["numero_arete"].strip()
        repetidos = Animal.objects.filter(empresa=self.membresia.empresa, numero_arete__iexact=arete)
        if self.instance.pk:
            repetidos = repetidos.exclude(pk=self.instance.pk)
        if repetidos.exists():
            raise forms.ValidationError("Ya hay un animal con ese número de arete en tu empresa.")
        return arete

    def clean_fecha_nacimiento(self):
        fecha = self.cleaned_data.get("fecha_nacimiento")
        if fecha and fecha > timezone.localdate():
            raise forms.ValidationError("La fecha de nacimiento no puede ser futura.")
        return fecha

    def clean(self):
        datos = super().clean()
        finca, lote, raza, especie = (datos.get(k) for k in ("finca", "lote", "raza", "especie"))
        if lote and finca and lote.finca_id != finca.id:
            self.add_error("lote", "Ese lote es de otra finca.")
        if raza and especie and raza.especie != especie:
            self.add_error("raza", "Esa raza no corresponde a la especie elegida.")
        return datos


class FormularioMovimiento(forms.Form):
    tipo = forms.ChoiceField(
        label="¿Qué pasó?",
        choices=[(t, MovimientoAnimal.Tipo(t).label) for t in ("traslado", "venta", "salida", "muerte")],
    )
    fecha = forms.DateField(label="Fecha", widget=_input_fecha())
    finca_destino = forms.ModelChoiceField(
        label="Finca de destino", queryset=Finca.objects.none(), required=False,
        help_text="Solo para traslados.",
    )
    detalle = forms.CharField(
        label="Detalle", max_length=300, required=False,
        widget=forms.TextInput(attrs={"placeholder": "Ej. comprador, motivo o causa"}),
    )

    def __init__(self, *args, membresia, animal, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fecha"].initial = timezone.localdate
        self.fields["finca_destino"].queryset = (
            Finca.objects.para_membresia(membresia)
            .filter(estado=Finca.Estado.ACTIVA)
            .exclude(pk=animal.finca_id)
            .order_by("nombre")
        )

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if fecha > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser futura.")
        return fecha

    def clean(self):
        datos = super().clean()
        if datos.get("tipo") == MovimientoAnimal.Tipo.TRASLADO and not datos.get("finca_destino"):
            self.add_error("finca_destino", "Elige a qué finca se traslada.")
        return datos


def _hace_anios(anios):
    hoy = timezone.localdate()
    try:
        return hoy.replace(year=hoy.year - anios)
    except ValueError:  # 29 de febrero
        return date(hoy.year - anios, 2, 28)


class FormularioFiltroAnimales(forms.Form):
    EDADES = [
        ("", "Cualquier edad"),
        ("menos_1", "Menos de 1 año"),
        ("1_2", "De 1 a 2 años"),
        ("2_4", "De 2 a 4 años"),
        ("mas_4", "Más de 4 años"),
    ]

    q = forms.CharField(label="Buscar", required=False, widget=forms.TextInput(attrs={"placeholder": "Arete o nombre"}))
    finca = forms.ModelChoiceField(label="Finca", queryset=Finca.objects.none(), required=False, empty_label="Todas")
    especie = forms.ChoiceField(label="Especie", choices=[("", "Todas"), *Especie.choices], required=False)
    raza = forms.ModelChoiceField(label="Raza", queryset=Raza.objects.none(), required=False, empty_label="Todas")
    sexo = forms.ChoiceField(label="Sexo", choices=[("", "Todos"), *Animal.Sexo.choices], required=False)
    estado = forms.ChoiceField(label="Estado", choices=[("", "Todos"), *Animal.Estado.choices], required=False)
    edad = forms.ChoiceField(label="Edad", choices=EDADES, required=False)

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).order_by("nombre")
        self.fields["raza"].queryset = Raza.objects.filter(empresa=membresia.empresa)

    def aplicar(self, consulta):
        if not self.is_valid():
            return consulta
        d = self.cleaned_data
        if d["q"]:
            from django.db.models import Q
            consulta = consulta.filter(Q(numero_arete__icontains=d["q"]) | Q(nombre__icontains=d["q"]))
        for campo in ("finca", "especie", "raza", "sexo", "estado"):
            if d[campo]:
                consulta = consulta.filter(**{campo: d[campo]})
        edad = d["edad"]
        if edad == "menos_1":
            consulta = consulta.filter(fecha_nacimiento__gt=_hace_anios(1))
        elif edad == "1_2":
            consulta = consulta.filter(fecha_nacimiento__lte=_hace_anios(1), fecha_nacimiento__gt=_hace_anios(2))
        elif edad == "2_4":
            consulta = consulta.filter(fecha_nacimiento__lte=_hace_anios(2), fecha_nacimiento__gt=_hace_anios(4))
        elif edad == "mas_4":
            consulta = consulta.filter(fecha_nacimiento__lte=_hace_anios(4))
        return consulta


class FormularioRaza(forms.ModelForm):
    class Meta:
        model = Raza
        fields = ["nombre", "especie", "descripcion"]

    def __init__(self, *args, empresa, **kwargs):
        super().__init__(*args, **kwargs)
        self.empresa = empresa
        if self.instance.pk:
            self.fields["especie"].disabled = True
            self.fields["especie"].help_text = "No se puede cambiar: ya puede haber animales con esta raza."

    def clean(self):
        datos = super().clean()
        nombre = (datos.get("nombre") or "").strip()
        especie = datos.get("especie") or self.instance.especie
        if nombre:
            repetidas = Raza.objects.filter(empresa=self.empresa, especie=especie, nombre__iexact=nombre)
            if self.instance.pk:
                repetidas = repetidas.exclude(pk=self.instance.pk)
            if repetidas.exists():
                self.add_error("nombre", "Ya tienes una raza con ese nombre para esa especie.")
        return datos


class FormularioLote(forms.ModelForm):
    class Meta:
        model = Lote
        fields = ["finca", "nombre", "descripcion", "activo"]

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).order_by("nombre")
        if self.instance.pk:
            self.fields["finca"].disabled = True
            self.fields["finca"].help_text = "Un lote no cambia de finca."

    def clean(self):
        datos = super().clean()
        nombre = (datos.get("nombre") or "").strip()
        finca = datos.get("finca") or (self.instance.finca if self.instance.pk else None)
        if nombre and finca:
            repetidos = Lote.objects.filter(finca=finca, nombre__iexact=nombre)
            if self.instance.pk:
                repetidos = repetidos.exclude(pk=self.instance.pk)
            if repetidos.exists():
                self.add_error("nombre", "Esa finca ya tiene un lote con ese nombre.")
        return datos
