from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from apps.auditoria.servicios import registrar_accion
from apps.nucleo.permisos import MixinPermisoEmpresa

from .forms import FormularioEmpleado, FormularioFiltroEmpleados
from .models import Empleado


class MixinConsultaDeEmpleados:
    def get_queryset(self):
        return Empleado.objects.para_membresia(self.request.membresia).select_related("finca")


class VistaListaEmpleados(MixinPermisoEmpresa, MixinConsultaDeEmpleados, ListView):
    permiso_requerido = "empleados.ver"
    template_name = "empleados/lista.html"
    context_object_name = "empleados"
    paginate_by = 30

    def get_queryset(self):
        self.filtro = FormularioFiltroEmpleados(self.request.GET or None, membresia=self.request.membresia)
        return self.filtro.aplicar(super().get_queryset())

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        parametros = self.request.GET.copy()
        parametros.pop("page", None)
        contexto.update(filtro=self.filtro, parametros=parametros.urlencode(), hay_filtros=bool(parametros), seccion="empleados")
        return contexto


class VistaDetalleEmpleado(MixinPermisoEmpresa, MixinConsultaDeEmpleados, DetailView):
    permiso_requerido = "empleados.ver"
    template_name = "empleados/detalle.html"
    context_object_name = "empleado"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["seccion"] = "empleados"
        return contexto


class MixinFormularioEmpleado:
    form_class = FormularioEmpleado
    template_name = "registros/formulario.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["membresia"] = self.request.membresia
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(volver="empleados:lista", seccion="empleados", etiqueta_boton="Guardar empleado")
        return contexto

    def get_success_url(self):
        return reverse("empleados:detalle", kwargs={"slug_empresa": self.request.empresa.slug, "pk": self.object.pk})


class VistaCrearEmpleado(MixinPermisoEmpresa, MixinFormularioEmpleado, CreateView):
    permiso_requerido = "empleados.administrar"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = Empleado(empresa=self.request.empresa)
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = "Nuevo empleado"
        return contexto

    def form_valid(self, form):
        self.object = form.save()
        registrar_accion(
            accion="empleados.creado", modulo="empleados", usuario=self.request.user, empresa=self.request.empresa,
            instancia=self.object, resumen=f"Empleado creado: {self.object.nombre_completo}", solicitud=self.request,
        )
        messages.success(self.request, "Guardamos al empleado.")
        return redirect(self.get_success_url())


class VistaEditarEmpleado(MixinPermisoEmpresa, MixinConsultaDeEmpleados, MixinFormularioEmpleado, UpdateView):
    permiso_requerido = "empleados.administrar"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = f"Editar a {self.object.nombre_completo}"
        return contexto

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        registrar_accion(
            accion="empleados.actualizado", modulo="empleados", usuario=self.request.user, empresa=self.request.empresa,
            instancia=self.object, cambios={"campos": sorted(form.changed_data)}, solicitud=self.request,
        )
        messages.success(self.request, "Guardamos los cambios.")
        return respuesta
