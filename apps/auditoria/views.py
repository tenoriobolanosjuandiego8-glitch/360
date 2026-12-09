from django.views.generic import ListView

from apps.nucleo.permisos import MixinPermisoEmpresa

from .models import RegistroAuditoria


class VistaActividad(MixinPermisoEmpresa, ListView):
    """Historial de operaciones de la empresa activa (solo propietario y administrador)."""

    permiso_requerido = "auditoria.ver"
    template_name = "auditoria/actividad.html"
    context_object_name = "registros"
    paginate_by = 30

    def get_queryset(self):
        return (
            RegistroAuditoria.objects.filter(empresa=self.request.empresa)
            .select_related("usuario")
            .order_by("-creado_en", "-id")
        )
