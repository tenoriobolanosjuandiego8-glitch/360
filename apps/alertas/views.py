from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.views import View
from django.views.generic import ListView

from apps.auditoria.servicios import registrar_accion
from apps.nucleo.permisos import MixinPermisoEmpresa

from . import servicios
from .models import Alerta


class VistaListaAlertas(MixinPermisoEmpresa, ListView):
    permiso_requerido = "empresa.ver"
    template_name = "alertas/lista.html"
    context_object_name = "alertas"
    paginate_by = 30

    def get_queryset(self):
        consulta = Alerta.objects.para_membresia(self.request.membresia).select_related("finca")
        self.ver_descartadas = self.request.GET.get("descartadas") == "1"
        consulta = consulta.filter(estado=Alerta.Estado.DESCARTADA if self.ver_descartadas else Alerta.Estado.ACTIVA)
        severidad = self.request.GET.get("severidad", "")
        if severidad in Alerta.Severidad.values:
            consulta = consulta.filter(severidad=severidad)
        orden = {"urgente": 0, "aviso": 1, "info": 2}
        return sorted(consulta, key=lambda a: (orden[a.severidad], a.fecha_referencia or a.creado_en.date()))

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        slug = self.request.empresa.slug
        for alerta in contexto["alertas"]:
            alerta.enlace = alerta.url(slug)
        contexto.update(
            seccion="alertas", ver_descartadas=self.ver_descartadas, severidades=Alerta.Severidad.choices,
            severidad=self.request.GET.get("severidad", ""),
            puede_actualizar="empresa.administrar" in self.request.membresia.permisos,
        )
        return contexto


class VistaDescartarAlerta(MixinPermisoEmpresa, View):
    permiso_requerido = "empresa.ver"
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        # Solo se puede descartar una alerta que la persona puede ver.
        alerta = get_object_or_404(Alerta.objects.para_membresia(request.membresia), pk=kwargs["pk"])
        if alerta.estado == Alerta.Estado.ACTIVA:
            alerta.estado = Alerta.Estado.DESCARTADA
            alerta.descartada_por = request.user
            alerta.save(update_fields=["estado", "descartada_por", "actualizado_en"])
            registrar_accion(
                accion="alertas.descartada", modulo="alertas", usuario=request.user, empresa=request.empresa,
                instancia=alerta, resumen=alerta.titulo, solicitud=request,
            )
        return redirect("alertas:lista", slug_empresa=request.empresa.slug)


class VistaActualizarAlertas(MixinPermisoEmpresa, View):
    permiso_requerido = "empresa.administrar"
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        cuenta = servicios.generar_alertas(request.empresa)  # siempre la empresa de la URL
        messages.success(
            request,
            f"Actualizamos las alertas: {cuenta['creadas']} nuevas, {cuenta['resueltas']} resueltas.",
        )
        return redirect("alertas:lista", slug_empresa=request.empresa.slug)
