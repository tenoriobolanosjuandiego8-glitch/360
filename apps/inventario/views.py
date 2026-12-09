from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.generic import CreateView, DetailView, FormView, ListView, UpdateView

from apps.auditoria.servicios import registrar_accion
from apps.nucleo.permisos import MixinPermisoEmpresa

from . import servicios
from .forms import FormularioFiltroProductos, FormularioMovimientoInventario, FormularioProducto
from .models import Producto


class MixinConsultaDeProductos:
    def get_queryset(self):
        return Producto.objects.para_membresia(self.request.membresia).select_related("finca")


class VistaListaProductos(MixinPermisoEmpresa, MixinConsultaDeProductos, ListView):
    permiso_requerido = "inventario.ver"
    template_name = "inventario/lista.html"
    context_object_name = "productos"
    paginate_by = 30

    def get_queryset(self):
        self.filtro = FormularioFiltroProductos(self.request.GET or None, membresia=self.request.membresia)
        return self.filtro.aplicar(super().get_queryset())

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        parametros = self.request.GET.copy()
        parametros.pop("page", None)
        contexto.update(filtro=self.filtro, parametros=parametros.urlencode(), hay_filtros=bool(parametros), seccion="inventario")
        return contexto


class VistaDetalleProducto(MixinPermisoEmpresa, MixinConsultaDeProductos, DetailView):
    permiso_requerido = "inventario.ver"
    template_name = "inventario/detalle.html"
    context_object_name = "producto"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["movimientos"] = self.object.movimientos.select_related("registrado_por")[:100]
        contexto["seccion"] = "inventario"
        return contexto


class MixinFormularioProducto:
    form_class = FormularioProducto
    template_name = "registros/formulario.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["membresia"] = self.request.membresia
        return kwargs

    def get_success_url(self):
        return reverse("inventario:detalle", kwargs={"slug_empresa": self.request.empresa.slug, "pk": self.object.pk})


class VistaCrearProducto(MixinPermisoEmpresa, MixinFormularioProducto, CreateView):
    permiso_requerido = "inventario.administrar"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = Producto(empresa=self.request.empresa)
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(titulo="Nuevo producto", volver="inventario:lista", etiqueta_boton="Guardar producto", seccion="inventario")
        return contexto

    def form_valid(self, form):
        try:
            self.object = servicios.crear_producto(formulario=form, membresia=self.request.membresia, solicitud=self.request)
        except ValidationError as error:
            form.add_error(None, error.messages[0])
            return self.form_invalid(form)
        messages.success(self.request, "Guardamos el producto.")
        return redirect(self.get_success_url())


class VistaEditarProducto(MixinPermisoEmpresa, MixinConsultaDeProductos, MixinFormularioProducto, UpdateView):
    permiso_requerido = "inventario.administrar"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(titulo=f"Editar {self.object.nombre}", volver="inventario:lista", etiqueta_boton="Guardar cambios", seccion="inventario")
        return contexto

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        registrar_accion(
            accion="inventario.producto_actualizado", modulo="inventario", usuario=self.request.user,
            empresa=self.request.empresa, instancia=self.object,
            cambios={"campos": sorted(form.changed_data)}, solicitud=self.request,
        )
        messages.success(self.request, "Guardamos los cambios del producto.")
        return respuesta


class VistaMovimientoProducto(MixinPermisoEmpresa, MixinConsultaDeProductos, FormView):
    permiso_requerido = "inventario.administrar"
    form_class = FormularioMovimientoInventario
    template_name = "registros/formulario.html"

    def _producto(self):
        if not hasattr(self, "_producto_cache"):
            self._producto_cache = get_object_or_404(self.get_queryset(), pk=self.kwargs["pk"])
        return self._producto_cache

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        p = self._producto()
        contexto.update(
            titulo=f"Movimiento de {p.nombre}", volver="inventario:lista", etiqueta_boton="Registrar movimiento", seccion="inventario",
            ayuda=f"Existencia actual: {p.cantidad_actual:g} {p.get_unidad_display().lower()} en {p.finca.nombre}.",
        )
        return contexto

    def form_valid(self, form):
        producto = self._producto()
        d = form.cleaned_data
        try:
            servicios.registrar_movimiento(
                producto=producto, membresia=self.request.membresia, tipo=d["tipo"], cantidad=d["cantidad"],
                fecha=d["fecha"], costo_unitario=d["costo_unitario"], detalle=d["detalle"], solicitud=self.request,
            )
        except ValidationError as error:
            form.add_error(None, error.messages[0])
            return self.form_invalid(form)
        messages.success(self.request, "Registramos el movimiento.")
        return redirect("inventario:detalle", slug_empresa=self.request.empresa.slug, pk=producto.pk)
