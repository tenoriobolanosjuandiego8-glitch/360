import csv
from decimal import Decimal

from django.core.exceptions import PermissionDenied
from django.http import Http404, HttpResponse
from django.utils import timezone
from django.views.generic import TemplateView

from apps.auditoria.servicios import registrar_accion
from apps.nucleo.exportacion import neutralizar_formula
from apps.nucleo.permisos import MixinPermisoEmpresa

from .forms import FormularioReporte
from .reportes import REPORTES, reportes_disponibles


class VistaListaReportes(MixinPermisoEmpresa, TemplateView):
    permiso_requerido = "reportes.ver"
    template_name = "panel/reportes.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(reportes=reportes_disponibles(self.request.membresia), seccion="reportes")
        return contexto


def _celda(valor):
    return {"v": valor, "num": isinstance(valor, (int, float, Decimal)) and not isinstance(valor, bool)}


class VistaReporte(MixinPermisoEmpresa, TemplateView):
    permiso_requerido = "reportes.ver"
    template_name = "panel/reporte.html"

    def _reporte(self):
        reporte = REPORTES.get(self.kwargs["reporte"])
        if reporte is None:
            raise Http404("No encontrado.")
        if reporte.permiso not in self.request.membresia.permisos:
            raise PermissionDenied
        return reporte

    def _resultado(self, reporte):
        datos = self.request.GET if self.request.GET else None
        formulario = FormularioReporte(datos, membresia=self.request.membresia)
        if datos is None:  # sin filtros todavía: se muestra el mes en curso
            hoy = timezone.localdate()
            return formulario, reporte.funcion(self.request.membresia, hoy.replace(day=1), hoy, None)
        if not formulario.is_valid():
            return formulario, None
        d = formulario.cleaned_data
        return formulario, reporte.funcion(self.request.membresia, d["desde"], d["hasta"], d["finca"])

    def get(self, request, *args, **kwargs):
        reporte = self._reporte()
        formulario, resultado = self._resultado(reporte)
        if request.GET.get("formato") == "csv" and resultado is not None:
            return self._csv(reporte, resultado)
        return self.render_to_response(self.get_context_data(reporte=reporte, formulario=formulario, resultado=resultado))

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        resultado = contexto.get("resultado")
        if resultado is not None:
            columnas, filas, totales = resultado
            contexto.update(
                columnas=columnas, filas=[[_celda(v) for v in fila] for fila in filas],
                totales=[_celda(v) for v in totales] if totales else None,
            )
        parametros = self.request.GET.copy()
        parametros.pop("formato", None)
        contexto.update(seccion="reportes", parametros=parametros.urlencode())
        return contexto

    def _csv(self, reporte, resultado):
        columnas, filas, totales = resultado
        respuesta = HttpResponse(content_type="text/csv; charset=utf-8")
        respuesta["Content-Disposition"] = f'attachment; filename="{reporte.slug}-{timezone.localdate()}.csv"'
        respuesta.write("﻿")
        escritor = csv.writer(respuesta)
        escritor.writerow(columnas)
        for fila in filas + ([totales] if totales else []):
            escritor.writerow([neutralizar_formula(v) for v in fila])
        registrar_accion(
            accion="reportes.exportado", modulo="reportes", usuario=self.request.user, empresa=self.request.empresa,
            resumen=f"Exportó el reporte «{reporte.titulo}»", solicitud=self.request,
        )
        return respuesta
