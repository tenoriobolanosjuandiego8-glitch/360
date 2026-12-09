import csv

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DetailView, FormView, ListView, UpdateView

from apps.auditoria.servicios import registrar_accion
from apps.nucleo.archivos import respuesta_de_imagen
from apps.nucleo.exportacion import neutralizar_formula
from apps.nucleo.permisos import MixinPermisoEmpresa

from . import servicios
from .forms import (
    FormularioAnimal,
    FormularioFiltroAnimales,
    FormularioLote,
    FormularioMovimiento,
    FormularioRaza,
)
from .models import Animal, Lote, Raza


class MixinConsultaDeAnimales:
    def get_queryset(self):
        return Animal.objects.para_membresia(self.request.membresia).select_related("finca", "raza", "lote")


_neutralizar_formula = neutralizar_formula


# ------------------------------------------------------------------ animales

class VistaListaAnimales(MixinPermisoEmpresa, MixinConsultaDeAnimales, ListView):
    permiso_requerido = "animales.ver"
    template_name = "ganaderia/lista.html"
    context_object_name = "animales"
    paginate_by = 25

    def get_queryset(self):
        self.filtro = FormularioFiltroAnimales(self.request.GET or None, membresia=self.request.membresia)
        return self.filtro.aplicar(super().get_queryset()).order_by("numero_arete")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        parametros = self.request.GET.copy()
        parametros.pop("page", None)
        contexto["filtro"] = self.filtro
        contexto["parametros"] = parametros.urlencode()
        contexto["hay_filtros"] = bool(parametros)
        return contexto


class VistaExportarAnimales(MixinPermisoEmpresa, MixinConsultaDeAnimales, View):
    """Exporta a CSV lo mismo que ve la persona en pantalla (respeta empresa, fincas y filtros)."""

    permiso_requerido = "animales.ver"

    def get(self, request, *args, **kwargs):
        filtro = FormularioFiltroAnimales(request.GET or None, membresia=request.membresia)
        animales = filtro.aplicar(self.get_queryset()).order_by("numero_arete")
        respuesta = HttpResponse(content_type="text/csv; charset=utf-8")
        respuesta["Content-Disposition"] = f'attachment; filename="animales-{timezone.localdate()}.csv"'
        respuesta.write("﻿")  # para que Excel lea bien las tildes
        escritor = csv.writer(respuesta)
        escritor.writerow([
            "Arete", "Nombre", "Especie", "Raza", "Sexo", "Fecha de nacimiento", "Edad",
            "Finca", "Lote", "Estado", "Procedencia",
        ])
        for a in animales.iterator():
            escritor.writerow([_neutralizar_formula(v) for v in (
                a.numero_arete, a.nombre, a.get_especie_display(), a.raza.nombre if a.raza else "",
                a.get_sexo_display(), a.fecha_nacimiento or "", a.edad or "", a.finca.nombre,
                a.lote.nombre if a.lote else "", a.get_estado_display(), a.procedencia,
            )])
        registrar_accion(
            accion="animal.exportado", modulo="ganaderia", usuario=request.user, empresa=request.empresa,
            resumen="Exportó el listado de animales", solicitud=request,
        )
        return respuesta


class VistaDetalleAnimal(MixinPermisoEmpresa, MixinConsultaDeAnimales, DetailView):
    permiso_requerido = "animales.ver"
    template_name = "ganaderia/detalle.html"
    context_object_name = "animal"

    def get_queryset(self):
        return super().get_queryset().select_related("madre", "padre")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["movimientos"] = self.object.movimientos.select_related(
            "finca_origen", "finca_destino", "registrado_por"
        )
        contexto.update(self._datos_de_manejo())
        return contexto

    def _datos_de_manejo(self):
        """Resumen de peso, sanidad y reproducción; cada bloque solo si la persona tiene ese permiso.

        El animal ya pasó por el filtro de empresa y de fincas en ``get_queryset``.
        """
        from apps.pesajes import servicios as servicios_peso
        from apps.reproduccion.estado import calcular_estado
        from apps.reproduccion.models import EventoReproductivo
        from apps.sanidad.models import EventoSanitario

        animal, permisos = self.object, self.request.membresia.permisos
        datos = {"resumen_peso": None, "eventos_sanitarios": None, "estado_reproductivo": None}
        if "pesajes.ver" in permisos:
            filas = servicios_peso.historial_de_animal(animal)
            datos["peso_reciente"] = filas[-1]["pesaje"] if filas else None
            datos["resumen_peso"] = servicios_peso.resumen_de_ganancia(filas) or False
        if "salud.ver" in permisos:
            datos["eventos_sanitarios"] = list(EventoSanitario.objects.filter(animal=animal, empresa=animal.empresa)[:5])
        if "reproduccion.ver" in permisos and animal.sexo == Animal.Sexo.HEMBRA:
            eventos = list(EventoReproductivo.objects.filter(animal=animal, empresa=animal.empresa)[:30])
            datos["eventos_reproductivos"] = eventos[:5]
            datos["estado_reproductivo"] = calcular_estado(eventos, animal.especie)
        return datos


class VistaFotoAnimal(MixinPermisoEmpresa, MixinConsultaDeAnimales, View):
    permiso_requerido = "animales.ver"

    def get(self, request, *args, **kwargs):
        animal = get_object_or_404(self.get_queryset(), pk=kwargs["pk"])
        return respuesta_de_imagen(animal.foto)


class VistaCrearAnimal(MixinPermisoEmpresa, CreateView):
    permiso_requerido = "animales.administrar"
    form_class = FormularioAnimal
    template_name = "ganaderia/formulario.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["membresia"] = self.request.membresia
        kwargs["instance"] = Animal(empresa=self.request.empresa)
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = "Nuevo animal"
        return contexto

    def form_valid(self, form):
        self.object = servicios.crear_animal(
            formulario=form, membresia=self.request.membresia, solicitud=self.request
        )
        messages.success(self.request, f"Registramos al animal {self.object.numero_arete}.")
        return HttpResponseRedirect(self.get_success_url())

    def get_success_url(self):
        return reverse("ganaderia:detalle", kwargs={"slug_empresa": self.request.empresa.slug, "pk": self.object.pk})


class VistaEditarAnimal(MixinPermisoEmpresa, MixinConsultaDeAnimales, UpdateView):
    permiso_requerido = "animales.administrar"
    form_class = FormularioAnimal
    template_name = "ganaderia/formulario.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["membresia"] = self.request.membresia
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = f"Editar {self.object.numero_arete}"
        return contexto

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        registrar_accion(
            accion="animal.actualizado", modulo="ganaderia", usuario=self.request.user,
            empresa=self.request.empresa, instancia=self.object,
            cambios={"campos": sorted(form.changed_data)}, solicitud=self.request,
        )
        messages.success(self.request, "Guardamos los cambios del animal.")
        return respuesta

    def get_success_url(self):
        return reverse("ganaderia:detalle", kwargs={"slug_empresa": self.request.empresa.slug, "pk": self.object.pk})


class VistaMovimientoAnimal(MixinPermisoEmpresa, MixinConsultaDeAnimales, FormView):
    permiso_requerido = "animales.administrar"
    form_class = FormularioMovimiento
    template_name = "ganaderia/movimiento.html"

    def dispatch(self, request, *args, **kwargs):
        self.animal = None
        return super().dispatch(request, *args, **kwargs)

    def _animal(self):
        if self.animal is None:
            self.animal = get_object_or_404(self.get_queryset(), pk=self.kwargs["pk"])
        return self.animal

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["membresia"] = self.request.membresia
        kwargs["animal"] = self._animal()
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["animal"] = self._animal()
        return contexto

    def form_valid(self, form):
        animal = self._animal()
        try:
            movimiento = servicios.registrar_movimiento(
                animal=animal, membresia=self.request.membresia, tipo=form.cleaned_data["tipo"],
                fecha=form.cleaned_data["fecha"], detalle=form.cleaned_data["detalle"],
                finca_destino=form.cleaned_data["finca_destino"], solicitud=self.request,
            )
        except ValidationError as error:
            form.add_error(None, error.messages[0])
            return self.form_invalid(form)
        messages.success(self.request, f"Registramos: {movimiento.get_tipo_display().lower()}.")
        return redirect("ganaderia:detalle", slug_empresa=self.request.empresa.slug, pk=animal.pk)


# --------------------------------------------------------------------- razas

class VistaListaRazas(MixinPermisoEmpresa, ListView):
    permiso_requerido = "animales.ver"
    template_name = "ganaderia/razas.html"
    context_object_name = "razas"

    def get_queryset(self):
        return Raza.objects.filter(empresa=self.request.empresa)


class MixinFormularioRaza:
    form_class = FormularioRaza
    template_name = "ganaderia/formulario_simple.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["empresa"] = self.request.empresa
        return kwargs

    def get_success_url(self):
        return reverse("ganaderia:razas", kwargs={"slug_empresa": self.request.empresa.slug})


class VistaCrearRaza(MixinPermisoEmpresa, MixinFormularioRaza, CreateView):
    permiso_requerido = "animales.administrar"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(titulo="Nueva raza", volver="ganaderia:razas", etiqueta_boton="Guardar raza")
        return contexto

    def form_valid(self, form):
        form.instance.empresa = self.request.empresa
        respuesta = super().form_valid(form)
        registrar_accion(
            accion="raza.creada", modulo="ganaderia", usuario=self.request.user,
            empresa=self.request.empresa, instancia=self.object, solicitud=self.request,
        )
        messages.success(self.request, "Guardamos la raza.")
        return respuesta


class VistaEditarRaza(MixinPermisoEmpresa, MixinFormularioRaza, UpdateView):
    permiso_requerido = "animales.administrar"

    def get_queryset(self):
        return Raza.objects.filter(empresa=self.request.empresa)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(titulo=f"Editar {self.object.nombre}", volver="ganaderia:razas", etiqueta_boton="Guardar raza")
        return contexto

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        registrar_accion(
            accion="raza.actualizada", modulo="ganaderia", usuario=self.request.user,
            empresa=self.request.empresa, instancia=self.object, solicitud=self.request,
        )
        messages.success(self.request, "Guardamos los cambios de la raza.")
        return respuesta


# --------------------------------------------------------------------- lotes

class MixinConsultaDeLotes:
    def get_queryset(self):
        return Lote.objects.para_membresia(self.request.membresia).select_related("finca")


class VistaListaLotes(MixinPermisoEmpresa, MixinConsultaDeLotes, ListView):
    permiso_requerido = "animales.ver"
    template_name = "ganaderia/lotes.html"
    context_object_name = "lotes"


class MixinFormularioLote:
    form_class = FormularioLote
    template_name = "ganaderia/formulario_simple.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["membresia"] = self.request.membresia
        return kwargs

    def get_success_url(self):
        return reverse("ganaderia:lotes", kwargs={"slug_empresa": self.request.empresa.slug})


class VistaCrearLote(MixinPermisoEmpresa, MixinFormularioLote, CreateView):
    permiso_requerido = "animales.administrar"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(titulo="Nuevo lote", volver="ganaderia:lotes", etiqueta_boton="Guardar lote")
        return contexto

    def form_valid(self, form):
        form.instance.empresa = self.request.empresa
        respuesta = super().form_valid(form)
        registrar_accion(
            accion="lote.creado", modulo="ganaderia", usuario=self.request.user,
            empresa=self.request.empresa, instancia=self.object, solicitud=self.request,
        )
        messages.success(self.request, "Guardamos el lote.")
        return respuesta


class VistaEditarLote(MixinPermisoEmpresa, MixinConsultaDeLotes, MixinFormularioLote, UpdateView):
    permiso_requerido = "animales.administrar"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(titulo=f"Editar {self.object.nombre}", volver="ganaderia:lotes", etiqueta_boton="Guardar lote")
        return contexto

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        registrar_accion(
            accion="lote.actualizado", modulo="ganaderia", usuario=self.request.user,
            empresa=self.request.empresa, instancia=self.object, solicitud=self.request,
        )
        messages.success(self.request, "Guardamos los cambios del lote.")
        return respuesta
