import json

from django.http import JsonResponse
from django.views import View
from django.views.generic import TemplateView

from apps.nucleo.permisos import MixinPermisoEmpresa

from . import servicios


class VistaJuego(MixinPermisoEmpresa, TemplateView):
    """Disponible para todos los roles (todos tienen ``empresa.ver``)."""

    permiso_requerido = "empresa.ver"
    template_name = "juego/jugar.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(
            seccion="juego", ranking=servicios.ranking(self.request.empresa),
            mejor=servicios.mejor_de(self.request.empresa, self.request.user),
        )
        return contexto


class VistaGuardarPuntaje(MixinPermisoEmpresa, View):
    permiso_requerido = "empresa.ver"
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        try:
            puntos = int(request.POST.get("puntos", ""))
            nivel = int(request.POST.get("nivel", "1"))
        except ValueError:
            return JsonResponse({"error": "Puntaje no válido."}, status=400)
        resultado = servicios.guardar_partida(request.empresa, request.user, puntos, nivel)
        resultado["ranking"] = servicios.ranking(request.empresa)
        resultado["yo"] = request.user.pk
        return JsonResponse(resultado)


class VistaHacienda(MixinPermisoEmpresa, TemplateView):
    permiso_requerido = "empresa.ver"
    template_name = "juego/hacienda.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(
            seccion="hacienda", ranking=servicios.ranking_hacienda(self.request.empresa),
            estado_guardado=servicios.cargar_partida(self.request.empresa, self.request.user),
        )
        return contexto


class VistaGuardarHacienda(MixinPermisoEmpresa, View):
    permiso_requerido = "empresa.ver"
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        texto = request.POST.get("estado", "")
        if len(texto) > 8000:
            return JsonResponse({"error": "Estado demasiado grande."}, status=400)
        try:
            estado = servicios.limpiar_estado(json.loads(texto))
        except ValueError:
            estado = None
        if estado is None:
            return JsonResponse({"error": "Estado no válido."}, status=400)
        patrimonio = servicios.guardar_hacienda(request.empresa, request.user, estado)
        return JsonResponse({"patrimonio": patrimonio, "ranking": servicios.ranking_hacienda(request.empresa), "yo": request.user.pk})
