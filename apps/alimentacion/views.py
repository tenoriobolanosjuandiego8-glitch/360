from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import CreateView, ListView

from apps.nucleo.permisos import MixinPermisoEmpresa

from . import servicios
from .forms import FormularioAlimentacion, FormularioFiltroAlimentacion
from .models import RegistroAlimentacion


class VistaListaAlimentacion(MixinPermisoEmpresa, ListView):
    permiso_requerido = "alimentacion.ver"
    template_name = "alimentacion/lista.html"
    context_object_name = "registros"
    paginate_by = 25

    def get_queryset(self):
        self.filtro = FormularioFiltroAlimentacion(self.request.GET or None, membresia=self.request.membresia)
        consulta = RegistroAlimentacion.objects.para_membresia(self.request.membresia).select_related(
            "finca", "lote", "producto", "registrado_por"
        )
        return self.filtro.aplicar(consulta).order_by("-fecha", "-id")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        parametros = self.request.GET.copy()
        parametros.pop("page", None)
        contexto.update(
            filtro=self.filtro, parametros=parametros.urlencode(), hay_filtros=bool(parametros), seccion="alimentacion",
            puede_administrar="alimentacion.administrar" in self.request.membresia.permisos,
        )
        return contexto


class VistaCrearAlimentacion(MixinPermisoEmpresa, CreateView):
    permiso_requerido = "alimentacion.administrar"
    form_class = FormularioAlimentacion
    template_name = "registros/formulario.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["membresia"] = self.request.membresia
        kwargs["instance"] = RegistroAlimentacion(empresa=self.request.empresa)
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(
            titulo="Nueva alimentación", volver="alimentacion:lista", etiqueta_boton="Guardar alimentación",
            seccion="alimentacion", ayuda="Lo que registres aquí se descuenta del inventario.",
        )
        return contexto

    def form_valid(self, form):
        try:
            servicios.registrar_alimentacion(formulario=form, membresia=self.request.membresia, solicitud=self.request)
        except ValidationError as error:
            form.add_error(None, error.messages[0])
            return self.form_invalid(form)
        messages.success(self.request, "Registramos la alimentación y descontamos del inventario.")
        return redirect("alimentacion:lista", slug_empresa=self.request.empresa.slug)


class VistaAnularAlimentacion(MixinPermisoEmpresa, View):
    permiso_requerido = "alimentacion.administrar"
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        registro = get_object_or_404(RegistroAlimentacion.objects.para_membresia(request.membresia), pk=kwargs["pk"])
        try:
            servicios.anular_alimentacion(registro=registro, membresia=request.membresia, solicitud=request)
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            messages.success(request, "Anulamos el registro y devolvimos la cantidad al inventario.")
        return redirect("alimentacion:lista", slug_empresa=request.empresa.slug)
