import csv

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, ListView, TemplateView, UpdateView

from apps.auditoria.servicios import registrar_accion
from apps.nucleo.exportacion import neutralizar_formula
from apps.nucleo.permisos import MixinPermisoEmpresa

from . import servicios
from .forms import FormularioFiltroTransacciones, FormularioTransaccion
from .models import Transaccion


class MixinConsultaDeTransacciones:
    def get_queryset(self):
        return Transaccion.objects.para_membresia(self.request.membresia).select_related("finca", "animal", "registrado_por")


class VistaListaTransacciones(MixinPermisoEmpresa, MixinConsultaDeTransacciones, ListView):
    permiso_requerido = "finanzas.ver"
    template_name = "finanzas/lista.html"
    context_object_name = "transacciones"
    paginate_by = 30

    def get_queryset(self):
        self.filtro = FormularioFiltroTransacciones(self.request.GET or None, membresia=self.request.membresia)
        return self.filtro.aplicar(super().get_queryset()).order_by("-fecha", "-id")

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        parametros = self.request.GET.copy()
        parametros.pop("page", None)
        ingresos, gastos = servicios._sumas(self.object_list.order_by())
        contexto.update(
            filtro=self.filtro, parametros=parametros.urlencode(), hay_filtros=bool(parametros), seccion="finanzas",
            ingresos=ingresos, gastos=gastos, balance=ingresos - gastos,
            puede_administrar="finanzas.administrar" in self.request.membresia.permisos,
        )
        return contexto


class MixinFormularioTransaccion:
    form_class = FormularioTransaccion
    template_name = "registros/formulario.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["membresia"] = self.request.membresia
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(volver="finanzas:lista", seccion="finanzas", etiqueta_boton="Guardar")
        return contexto

    def form_valid(self, form):
        try:
            servicios.guardar_transaccion(formulario=form, membresia=self.request.membresia, solicitud=self.request)
        except ValidationError as error:
            form.add_error(None, error.messages[0])
            return self.form_invalid(form)
        messages.success(self.request, "Guardamos el movimiento de dinero.")
        return redirect("finanzas:lista", slug_empresa=self.request.empresa.slug)


class VistaCrearTransaccion(MixinPermisoEmpresa, MixinFormularioTransaccion, CreateView):
    permiso_requerido = "finanzas.administrar"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["instance"] = Transaccion(empresa=self.request.empresa)
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = "Nuevo ingreso o gasto"
        return contexto


class VistaEditarTransaccion(MixinPermisoEmpresa, MixinConsultaDeTransacciones, MixinFormularioTransaccion, UpdateView):
    permiso_requerido = "finanzas.administrar"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["titulo"] = "Editar movimiento de dinero"
        return contexto


class VistaExportarTransacciones(MixinPermisoEmpresa, MixinConsultaDeTransacciones, View):
    permiso_requerido = "finanzas.ver"

    def get(self, request, *args, **kwargs):
        filtro = FormularioFiltroTransacciones(request.GET or None, membresia=request.membresia)
        consulta = filtro.aplicar(self.get_queryset()).order_by("-fecha", "-id")
        respuesta = HttpResponse(content_type="text/csv; charset=utf-8")
        respuesta["Content-Disposition"] = f'attachment; filename="finanzas-{timezone.localdate()}.csv"'
        respuesta.write("﻿")
        escritor = csv.writer(respuesta)
        escritor.writerow(["Fecha", "Tipo", "Categoría", "Monto", "Descripción", "Cliente o proveedor", "Comprobante", "Finca", "Animal"])
        for t in consulta.iterator():
            escritor.writerow([neutralizar_formula(v) for v in (
                t.fecha, t.get_tipo_display(), t.get_categoria_display(), t.monto, t.descripcion, t.tercero,
                t.comprobante, t.finca.nombre if t.finca else "", t.animal.numero_arete if t.animal else "",
            )])
        registrar_accion(
            accion="finanzas.exportada", modulo="finanzas", usuario=request.user, empresa=request.empresa,
            resumen="Exportó movimientos de dinero", solicitud=request,
        )
        return respuesta


class VistaResumenFinanciero(MixinPermisoEmpresa, TemplateView):
    permiso_requerido = "finanzas.ver"
    template_name = "finanzas/resumen.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        hoy = timezone.localdate()
        anio, mes = hoy.year, hoy.month
        texto = self.request.GET.get("mes", "")
        try:
            a, m = texto.split("-")
            if 2000 <= int(a) <= hoy.year and 1 <= int(m) <= 12 and (int(a), int(m)) <= (hoy.year, hoy.month):
                anio, mes = int(a), int(m)
        except ValueError:
            pass
        resumen = servicios.resumen_financiero(self.request.membresia, anio, mes)
        anterior = (anio - 1, 12) if mes == 1 else (anio, mes - 1)
        siguiente = (anio + 1, 1) if mes == 12 else (anio, mes + 1)
        contexto.update(
            resumen=resumen, anio=anio, mes=mes, seccion="finanzas", grafica=servicios.barras_del_balance(resumen["serie"]),
            mes_anterior=f"{anterior[0]}-{anterior[1]:02d}",
            mes_siguiente=f"{siguiente[0]}-{siguiente[1]:02d}" if siguiente <= (hoy.year, hoy.month) else None,
        )
        return contexto
