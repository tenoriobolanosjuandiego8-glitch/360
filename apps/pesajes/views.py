from django.shortcuts import get_object_or_404
from django.views.generic import TemplateView

from apps.ganaderia.models import Animal
from apps.nucleo.permisos import MixinPermisoEmpresa
from apps.nucleo.registros import VistaCrearRegistro, VistaEditarRegistro, VistaListaRegistros

from . import servicios
from .forms import FormularioPesaje
from .models import Pesaje


class VistaListaPesajes(VistaListaRegistros):
    permiso_requerido = "pesajes.ver"
    permiso_administrar = "pesajes.administrar"
    modelo = Pesaje
    espacio = "pesajes"
    titulo = "Pesajes"
    etiqueta_nuevo = "Registrar peso"
    texto_vacio = "Registra el peso de un animal para seguir su crecimiento."


class VistaCrearPesaje(VistaCrearRegistro):
    permiso_requerido = "pesajes.administrar"
    modelo = Pesaje
    form_class = FormularioPesaje
    espacio = "pesajes"
    titulo = "Nuevo pesaje"
    etiqueta_boton = "Guardar peso"


class VistaEditarPesaje(VistaEditarRegistro):
    permiso_requerido = "pesajes.administrar"
    modelo = Pesaje
    form_class = FormularioPesaje
    espacio = "pesajes"
    titulo = "Editar pesaje"
    etiqueta_boton = "Guardar cambios"


class VistaHistorialDePeso(MixinPermisoEmpresa, TemplateView):
    permiso_requerido = "pesajes.ver"
    template_name = "pesajes/historial.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        animal = get_object_or_404(Animal.objects.para_membresia(self.request.membresia), pk=self.kwargs["pk"])
        filas = servicios.historial_de_animal(animal)
        contexto.update(
            animal=animal, filas=list(reversed(filas)), resumen=servicios.resumen_de_ganancia(filas),
            grafica=servicios.puntos_de_grafica(filas), seccion="pesajes",
        )
        return contexto
