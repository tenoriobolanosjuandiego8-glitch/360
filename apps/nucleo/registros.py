"""Piezas comunes de los registros que cuelgan de un animal (sanidad, reproducción, pesajes).

Cada módulo define su modelo y su formulario y hereda de aquí las vistas, el filtro y el
guardado con comprobaciones de permiso, alcance por finca y auditoría.
"""
from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import redirect
from django.utils import timezone
from django.views.generic import CreateView, ListView, UpdateView

from apps.auditoria.servicios import registrar_accion
from apps.fincas.models import Finca
from apps.ganaderia.models import Animal

from .permisos import MixinPermisoEmpresa


def input_fecha():
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


# ------------------------------------------------------------------ formularios

class FormularioRegistroAnimal(forms.ModelForm):
    """Base de los formularios de registros. La subclase define ``Meta`` con el campo ``animal``."""

    def __init__(self, *args, membresia, **kwargs):
        super().__init__(*args, **kwargs)
        self.membresia = membresia
        # Solo animales dentro del alcance de la persona (empresa y fincas asignadas).
        animales = Animal.objects.para_membresia(membresia).select_related("finca")
        campo = self.fields["animal"]
        if self.instance.pk:
            campo.disabled = True  # un registro no cambia de animal; se corrige creando otro
        else:
            animales = animales.filter(estado=Animal.Estado.ACTIVO)
        campo.queryset = animales.order_by("numero_arete")
        campo.empty_label = "Elige un animal"
        campo.label_from_instance = lambda a: f"{a.numero_arete} · {a.nombre or a.get_especie_display()} · {a.finca.nombre}"
        self.fields["fecha"].widget = input_fecha()
        self.fields["fecha"].initial = timezone.localdate
        if "observaciones" in self.fields:
            self.fields["observaciones"].widget = forms.Textarea(attrs={"rows": 2})

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if fecha > timezone.localdate():
            raise forms.ValidationError("La fecha no puede ser futura.")
        return fecha

    def clean(self):
        datos = super().clean()
        animal = datos.get("animal") or (self.instance.animal if self.instance.pk else None)
        fecha = datos.get("fecha")
        if animal and fecha and animal.fecha_nacimiento and fecha < animal.fecha_nacimiento:
            self.add_error("fecha", "La fecha es anterior al nacimiento del animal.")
        return datos


class FormularioFiltroRegistros(forms.Form):
    q = forms.CharField(label="Buscar animal", required=False, widget=forms.TextInput(attrs={"placeholder": "Arete o nombre"}))
    finca = forms.ModelChoiceField(label="Finca", queryset=Finca.objects.none(), required=False, empty_label="Todas")
    tipo = forms.ChoiceField(label="Tipo", required=False)
    desde = forms.DateField(label="Desde", required=False, widget=input_fecha())
    hasta = forms.DateField(label="Hasta", required=False, widget=input_fecha())

    def __init__(self, *args, membresia, tipos=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["finca"].queryset = Finca.objects.para_membresia(membresia).order_by("nombre")
        if tipos:
            self.fields["tipo"].choices = [("", "Todos"), *tipos]
        else:
            del self.fields["tipo"]

    def aplicar(self, consulta):
        if not self.is_valid():
            return consulta
        d = self.cleaned_data
        if d["q"]:
            from django.db.models import Q
            consulta = consulta.filter(Q(animal__numero_arete__icontains=d["q"]) | Q(animal__nombre__icontains=d["q"]))
        if d["finca"]:
            consulta = consulta.filter(animal__finca=d["finca"])
        if d.get("tipo"):
            consulta = consulta.filter(tipo=d["tipo"])
        if d["desde"]:
            consulta = consulta.filter(fecha__gte=d["desde"])
        if d["hasta"]:
            consulta = consulta.filter(fecha__lte=d["hasta"])
        return consulta


# --------------------------------------------------------------------- servicio

@transaction.atomic
def guardar_registro(*, formulario, membresia, permiso, modulo, solicitud=None):
    """Guarda el registro validado por ``formulario`` comprobando permiso y alcance."""
    if not membresia.tiene_permiso(permiso):
        raise PermissionDenied
    animal = formulario.cleaned_data["animal"]
    if not Animal.objects.para_membresia(membresia).filter(pk=animal.pk).exists():
        raise PermissionDenied
    nuevo = formulario.instance.pk is None
    if nuevo and animal.estado != Animal.Estado.ACTIVO:
        raise ValidationError("Solo se pueden registrar datos de animales activos.")
    formulario.instance.empresa = membresia.empresa
    if nuevo:
        formulario.instance.registrado_por = membresia.usuario
    registro = formulario.save()
    registrar_accion(
        accion=f"{modulo}.{'creado' if nuevo else 'actualizado'}", modulo=modulo,
        usuario=membresia.usuario, empresa=membresia.empresa, instancia=registro,
        resumen=f"{registro._meta.verbose_name.capitalize()}: {animal.numero_arete}",
        cambios={} if nuevo else {"campos": sorted(formulario.changed_data)}, solicitud=solicitud,
    )
    return registro


# ------------------------------------------------------------------------ vistas

class VistaListaRegistros(MixinPermisoEmpresa, ListView):
    """Lista paginada y filtrable. La subclase define ``modelo``, ``espacio`` y textos."""

    modelo = None
    espacio = ""                 # espacio de nombres de las URL: "sanidad:lista", "sanidad:crear"...
    titulo = ""
    tipos = None                 # opciones del filtro «Tipo», o None si el módulo no tiene tipos
    permiso_administrar = ""
    permiso_editar = ""          # si se omite, se usa permiso_administrar
    etiqueta_nuevo = "Registrar"
    texto_vacio = "Aún no hay registros."
    acciones_extra = ()          # (etiqueta, nombre de url, permiso)
    template_name = "registros/lista.html"
    context_object_name = "registros"
    paginate_by = 25

    def get_queryset(self):
        self.filtro = FormularioFiltroRegistros(
            self.request.GET or None, membresia=self.request.membresia, tipos=self.tipos
        )
        consulta = self.modelo.objects.para_membresia(self.request.membresia).select_related(
            "animal", "animal__finca", "registrado_por"
        )
        return self.filtro.aplicar(consulta).order_by("-fecha", "-id")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        parametros = self.request.GET.copy()
        parametros.pop("page", None)
        permisos = self.request.membresia.permisos
        contexto.update(
            filtro=self.filtro, parametros=parametros.urlencode(), hay_filtros=bool(parametros),
            espacio=self.espacio, seccion=self.espacio, titulo=self.titulo, tiene_tipo=bool(self.tipos),
            puede_administrar=self.permiso_administrar in permisos,
            puede_editar=(self.permiso_editar or self.permiso_administrar) in permisos, etiqueta_nuevo=self.etiqueta_nuevo,
            texto_vacio=self.texto_vacio,
            acciones_extra=[(e, u) for e, u, p in self.acciones_extra if p in permisos],
        )
        return contexto


class MixinFormularioRegistro:
    modelo = None
    espacio = ""
    titulo = ""
    etiqueta_boton = "Guardar"
    template_name = "registros/formulario.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["membresia"] = self.request.membresia
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(
            titulo=self.titulo, espacio=self.espacio, seccion=self.espacio, etiqueta_boton=self.etiqueta_boton,
            volver=f"{self.espacio}:lista",
        )
        return contexto

    def despues_de_guardar(self, registro):
        """Gancho para avisos extra (por ejemplo, leche en periodo de retiro)."""

    def form_valid(self, form):
        try:
            self.object = guardar_registro(
                formulario=form, membresia=self.request.membresia, permiso=self.permiso_requerido,
                modulo=self.espacio, solicitud=self.request,
            )
        except ValidationError as error:
            form.add_error(None, error.messages[0])
            return self.form_invalid(form)
        messages.success(self.request, "Guardamos el registro.")
        self.despues_de_guardar(self.object)
        return redirect(f"{self.espacio}:lista", slug_empresa=self.request.empresa.slug)


class VistaCrearRegistro(MixinPermisoEmpresa, MixinFormularioRegistro, CreateView):
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = self.modelo(empresa=self.request.empresa)
        return kwargs

    def get_initial(self):
        inicial = super().get_initial()
        animal = self.request.GET.get("animal", "")
        if animal.isdigit():  # solo precarga; el campo ya limita las opciones al alcance de la persona
            inicial["animal"] = int(animal)
        return inicial


class VistaEditarRegistro(MixinPermisoEmpresa, MixinFormularioRegistro, UpdateView):
    def get_queryset(self):
        return self.modelo.objects.para_membresia(self.request.membresia).select_related("animal")
