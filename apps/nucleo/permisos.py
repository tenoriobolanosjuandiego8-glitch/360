from django.core.exceptions import PermissionDenied
from django.http import Http404


class MixinPermisoEmpresa:
    """Exige membresía activa en la empresa de la URL y, opcionalmente, un permiso.

    Los permisos se comprueban en el servidor; ocultar un botón en la plantilla no basta.
    """

    permiso_requerido = None

    def dispatch(self, request, *args, **kwargs):
        membresia = getattr(request, "membresia", None)
        if membresia is None:
            raise Http404("No encontrado.")
        if self.permiso_requerido and not membresia.tiene_permiso(self.permiso_requerido):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)
