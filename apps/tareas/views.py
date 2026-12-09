from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import CreateView, ListView, UpdateView

from apps.nucleo.permisos import MixinPermisoEmpresa

from . import servicios
from .forms import FormularioFiltroTareas, FormularioTarea
from .models import Tarea


class MixinConsultaDeTareas:
    def get_queryset(self):
        return Tarea.objects.para_membresia(self.request.membresia).select_related("finca", "asignada_a__usuario")


class VistaListaTareas(MixinPermisoEmpresa, MixinConsultaDeTareas, ListView):
    permiso_requerido = "tareas.ver"
    template_name = "tareas/lista.html"
    context_object_name = "tareas"
    paginate_by = 30

    def get_queryset(self):
        self.filtro = FormularioFiltroTareas(self.request.GET or None, membresia=self.request.membresia)
        return self.filtro.aplicar(super().get_queryset()).order_by("estado", "fecha_limite", "-id")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        parametros = self.request.GET.copy()
        parametros.pop("page", None)
        membresia = self.request.membresia
        for tarea in contexto["tareas"]:  # qué botones mostrar a esta persona
            tarea.acciones = [
                (accion, etiqueta) for accion, etiqueta, estado in (
                    ("iniciar", "Empezar", Tarea.Estado.EN_CURSO), ("completar", "Completar", Tarea.Estado.COMPLETADA),
                    ("cancelar", "Cancelar", Tarea.Estado.CANCELADA), ("reabrir", "Reabrir", Tarea.Estado.PENDIENTE),
                )
                if tarea.estado != estado and tarea.estado in servicios.TRANSICIONES[estado]
                and servicios.puede_cambiar_estado(tarea, membresia, estado)
            ]
        contexto.update(
            filtro=self.filtro, parametros=parametros.urlencode(), hay_filtros=bool(parametros), seccion="tareas",
            puede_administrar="tareas.administrar" in membresia.permisos,
        )
        return contexto


class MixinFormularioTarea:
    form_class = FormularioTarea
    template_name = "registros/formulario.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["membresia"] = self.request.membresia
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(volver="tareas:lista", seccion="tareas", etiqueta_boton="Guardar tarea")
        return contexto

    def form_valid(self, form):
        try:
            servicios.guardar_tarea(formulario=form, membresia=self.request.membresia, solicitud=self.request)
        except ValidationError as error:
            form.add_error(None, error.messages[0])
            return self.form_invalid(form)
        messages.success(self.request, "Guardamos la tarea.")
        return redirect("tareas:lista", slug_empresa=self.request.empresa.slug)


class VistaCrearTarea(MixinPermisoEmpresa, MixinFormularioTarea, CreateView):
    permiso_requerido = "tareas.administrar"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = Tarea(empresa=self.request.empresa)
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = "Nueva tarea"
        return contexto


class VistaEditarTarea(MixinPermisoEmpresa, MixinConsultaDeTareas, MixinFormularioTarea, UpdateView):
    permiso_requerido = "tareas.administrar"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = "Editar tarea"
        return contexto


class VistaCambiarEstadoTarea(MixinPermisoEmpresa, View):
    permiso_requerido = "tareas.ver"
    http_method_names = ["post"]
    ACCIONES = {
        "iniciar": Tarea.Estado.EN_CURSO, "completar": Tarea.Estado.COMPLETADA,
        "cancelar": Tarea.Estado.CANCELADA, "reabrir": Tarea.Estado.PENDIENTE,
    }

    def post(self, request, *args, **kwargs):
        nuevo = self.ACCIONES.get(kwargs["accion"])
        if nuevo is None:
            messages.error(request, "Acción no válida.")
            return redirect("tareas:lista", slug_empresa=request.empresa.slug)
        tarea = get_object_or_404(Tarea.objects.para_membresia(request.membresia), pk=kwargs["pk"])
        try:
            servicios.cambiar_estado(tarea=tarea, membresia=request.membresia, nuevo_estado=nuevo, solicitud=request)
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            messages.success(request, "Actualizamos la tarea.")
        return redirect("tareas:lista", slug_empresa=request.empresa.slug)
