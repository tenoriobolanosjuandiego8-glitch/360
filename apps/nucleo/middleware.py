from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import Http404

from apps.empresas.models import Membresia


class MiddlewareDeEmpresa:
    """Resuelve la empresa activa a partir de ``slug_empresa`` en la URL.

    Reglas:
    - Debe haber sesión iniciada; si no, se redirige al ingreso.
    - El usuario necesita una membresía ACTIVA en esa empresa. Si no la tiene
      (empresa ajena, inexistente, membresía suspendida o retirada) se responde 404,
      sin revelar si la empresa existe.
    - Ser superusuario de la plataforma NO da acceso a los datos de una empresa.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.empresa = None
        request.membresia = None
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        slug = view_kwargs.get("slug_empresa")
        if slug is None:
            return None
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())

        membresia = (
            Membresia.objects.select_related("empresa")
            .filter(
                usuario=request.user,
                empresa__slug=slug,
                estado=Membresia.Estado.ACTIVA,
            )
            .first()
        )
        if membresia is None:
            raise Http404("No encontrado.")
        if not membresia.empresa.activa:
            raise PermissionDenied("Esta empresa se encuentra suspendida.")

        request.membresia = membresia
        request.empresa = membresia.empresa
        return None
