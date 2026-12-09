from django.views.generic import TemplateView

from apps.nucleo.permisos import MixinPermisoEmpresa
from apps.nucleo.registros import VistaCrearRegistro, VistaEditarRegistro, VistaListaRegistros

from . import servicios
from .forms import FormularioEventoReproductivo, FormularioFiltroEstado
from .models import EventoReproductivo


class VistaListaEventos(VistaListaRegistros):
    permiso_requerido = "reproduccion.ver"
    permiso_administrar = "reproduccion.administrar"
    modelo = EventoReproductivo
    espacio = "reproduccion"
    titulo = "Reproducción"
    tipos = EventoReproductivo.Tipo.choices
    etiqueta_nuevo = "Registrar evento"
    texto_vacio = "Aquí quedan los celos, servicios, diagnósticos y partos de tus hembras."
    acciones_extra = (("Estado de las hembras", "reproduccion:estado", "reproduccion.ver"),)


class VistaCrearEvento(VistaCrearRegistro):
    permiso_requerido = "reproduccion.administrar"
    modelo = EventoReproductivo
    form_class = FormularioEventoReproductivo
    espacio = "reproduccion"
    titulo = "Nuevo evento reproductivo"
    etiqueta_boton = "Guardar evento"


class VistaEditarEvento(VistaEditarRegistro):
    permiso_requerido = "reproduccion.administrar"
    modelo = EventoReproductivo
    form_class = FormularioEventoReproductivo
    espacio = "reproduccion"
    titulo = "Editar evento reproductivo"
    etiqueta_boton = "Guardar cambios"


class VistaEstadoReproductivo(MixinPermisoEmpresa, TemplateView):
    permiso_requerido = "reproduccion.ver"
    template_name = "reproduccion/estado.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        filtro = FormularioFiltroEstado(self.request.GET or None, membresia=self.request.membresia)
        finca = codigo = None
        if filtro.is_valid():
            finca, codigo = filtro.cleaned_data["finca"], filtro.cleaned_data["estado"] or None
        filas = servicios.estados_de_hembras(self.request.membresia, finca=finca, codigo=codigo)
        contexto.update(filtro=filtro, filas=filas, seccion="reproduccion", hay_filtros=bool(self.request.GET))
        return contexto
