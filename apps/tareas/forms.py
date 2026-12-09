from django import forms
from django.db.models import Q
from django.utils import timezone

from apps.empresas.models import Membresia
from apps.empresas.roles import ROLES_CON_TODAS_LAS_FINCAS
from apps.fincas.models import Finca
from apps.nucleo.registros import input_fecha

from .models import Tarea


def personas_asignables(membresia, finca=None):
    """Miembros activos de la empresa a quienes ``membresia`` puede asignar tareas.

    Si la tarea es de una finca, solo quien tiene acceso a esa finca (o ve todas).
    """
    personas = Membresia.objects.filter(empresa_id=membresia.empresa_id, estado=Membresia.Estado.ACTIVA).select_related("usuario")
    if not membresia.ve_todas_las_fincas:
        # Un mayordomo solo ve y asigna a quienes comparten alguna de sus fincas (y a sí mismo).
        personas = personas.filter(
            Q(pk=membresia.pk) | Q(acceso_fincas__finca__in=membresia.ids_fincas_accesibles())
        )
    if finca is not None:
        personas = personas.filter(Q(rol__in=ROLES_CON_TODAS_LAS_FINCAS) | Q(acceso_fincas__finca=finca))
    return personas.distinct()


class FormularioTarea(forms.ModelForm):
    class Meta:
        model = Tarea
        fields = ["titulo", "descripcion", "finca", "asignada_a", "prioridad", "fecha_limite"]
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 3}), "fecha_limite": input_fecha()}

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.membresia = membresia
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).filter(estado=Finca.Estado.ACTIVA).order_by("nombre")
        self.fields["finca"].empty_label = "Toda la empresa" if membresia.ve_todas_las_fincas else "Elige una finca"
        self.fields["finca"].required = not membresia.ve_todas_las_fincas
        self.fields["asignada_a"].queryset = personas_asignables(membresia).order_by("usuario__apellidos")
        self.fields["asignada_a"].label_from_instance = lambda m: f"{m.usuario.nombre_completo} · {m.get_rol_display()}"
        self.fields["asignada_a"].empty_label = "Sin asignar"
        # El estado no se edita aquí: cambia con los botones de la lista, que validan quién puede hacerlo.

    def clean_fecha_limite(self):
        fecha = self.cleaned_data["fecha_limite"]
        if fecha and not self.instance.pk and fecha < timezone.localdate():
            raise forms.ValidationError("La fecha límite no puede estar en el pasado.")
        return fecha

    def clean(self):
        datos = super().clean()
        persona, finca = datos.get("asignada_a"), datos.get("finca")
        if persona and finca and not personas_asignables(self.membresia, finca).filter(pk=persona.pk).exists():
            self.add_error("asignada_a", "Esa persona no tiene acceso a la finca elegida.")
        return datos


class FormularioFiltroTareas(forms.Form):
    q = forms.CharField(label="Buscar", required=False, widget=forms.TextInput(attrs={"placeholder": "Título"}))
    estado = forms.ChoiceField(label="Estado", required=False, choices=[("", "Todos"), ("abiertas", "Abiertas"), *Tarea.Estado.choices])
    prioridad = forms.ChoiceField(label="Prioridad", required=False, choices=[("", "Todas"), *Tarea.Prioridad.choices])
    finca = forms.ModelChoiceField(label="Finca", queryset=Finca.objects.none(), required=False, empty_label="Todas")
    mias = forms.BooleanField(label="Solo mis tareas", required=False)

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.membresia = membresia
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).order_by("nombre")

    def aplicar(self, consulta):
        if not self.is_valid():
            return consulta
        d = self.cleaned_data
        if d["q"]:
            consulta = consulta.filter(titulo__icontains=d["q"])
        if d["estado"] == "abiertas":
            consulta = consulta.filter(estado__in=[Tarea.Estado.PENDIENTE, Tarea.Estado.EN_CURSO])
        elif d["estado"]:
            consulta = consulta.filter(estado=d["estado"])
        if d["prioridad"]:
            consulta = consulta.filter(prioridad=d["prioridad"])
        if d["finca"]:
            consulta = consulta.filter(finca=d["finca"])
        if d["mias"]:
            consulta = consulta.filter(asignada_a=self.membresia)
        return consulta
