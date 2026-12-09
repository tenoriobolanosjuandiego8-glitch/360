from django.contrib import messages
from django.urls import reverse
from django.shortcuts import get_object_or_404
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.auditoria.servicios import registrar_accion
from apps.ganaderia.models import Animal
from apps.nucleo.archivos import respuesta_de_imagen
from apps.nucleo.permisos import MixinPermisoEmpresa

from .forms import FormularioFinca
from .models import Finca


class MixinConsultaDeFincas:
    def get_queryset(self):
        return Finca.objects.para_membresia(self.request.membresia).select_related("responsable__usuario")


class MixinFormularioFinca:
    form_class = FormularioFinca
    template_name = "fincas/formulario.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["empresa"] = self.request.empresa
        return kwargs

    def get_success_url(self):
        return reverse(
            "fincas:detalle", kwargs={"slug_empresa": self.request.empresa.slug, "pk": self.object.pk}
        )


class VistaListaFincas(MixinPermisoEmpresa, MixinConsultaDeFincas, ListView):
    permiso_requerido = "fincas.ver"
    template_name = "fincas/lista.html"
    context_object_name = "fincas"


class VistaDetalleFinca(MixinPermisoEmpresa, MixinConsultaDeFincas, DetailView):
    permiso_requerido = "fincas.ver"
    template_name = "fincas/detalle.html"
    context_object_name = "finca"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        membresia = self.request.membresia
        if membresia.tiene_permiso("animales.ver"):
            animales = Animal.objects.para_membresia(membresia).filter(finca=self.object)
            contexto["total_animales"] = animales.count()
            contexto["animales_recientes"] = animales.order_by("-creado_en")[:5]
        return contexto


class VistaFotoFinca(MixinPermisoEmpresa, MixinConsultaDeFincas, View):
    permiso_requerido = "fincas.ver"

    def get(self, request, *args, **kwargs):
        finca = get_object_or_404(self.get_queryset(), pk=kwargs["pk"])
        return respuesta_de_imagen(finca.foto)


class VistaCrearFinca(MixinPermisoEmpresa, MixinFormularioFinca, CreateView):
    permiso_requerido = "fincas.administrar"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = "Nueva finca"
        return contexto

    def form_valid(self, form):
        form.instance.empresa = self.request.empresa
        respuesta = super().form_valid(form)
        registrar_accion(
            accion="finca.creada", modulo="fincas", usuario=self.request.user,
            empresa=self.request.empresa, instancia=self.object,
            resumen=f"Finca creada: {self.object.nombre}", solicitud=self.request,
        )
        messages.success(self.request, "Creamos la finca.")
        return respuesta


class VistaEditarFinca(MixinPermisoEmpresa, MixinConsultaDeFincas, MixinFormularioFinca, UpdateView):
    permiso_requerido = "fincas.administrar"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = f"Editar {self.object.nombre}"
        return contexto

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        registrar_accion(
            accion="finca.actualizada", modulo="fincas", usuario=self.request.user,
            empresa=self.request.empresa, instancia=self.object,
            cambios={"campos": sorted(form.changed_data)}, solicitud=self.request,
        )
        messages.success(self.request, "Guardamos los cambios de la finca.")
        return respuesta
