from django.contrib import messages
from django.views.generic import TemplateView

from apps.nucleo.permisos import MixinPermisoEmpresa
from apps.nucleo.registros import VistaCrearRegistro, VistaEditarRegistro, VistaListaRegistros
from apps.sanidad.servicios import retiro_vigente

from . import servicios
from .forms import FormularioProduccionLeche
from .models import ProduccionLeche


class VistaListaProduccion(VistaListaRegistros):
    permiso_requerido = "produccion.ver"
    permiso_administrar = "produccion.registrar"
    permiso_editar = "produccion.administrar"
    modelo = ProduccionLeche
    espacio = "produccion"
    titulo = "Producción de leche"
    etiqueta_nuevo = "Registrar ordeño"
    texto_vacio = "Registra los litros de cada vaca para ver cuánto produce tu finca."
    acciones_extra = (("Resumen", "produccion:resumen", "produccion.ver"),)


class MixinAvisoDeRetiro:
    def despues_de_guardar(self, registro):
        fin = retiro_vigente(registro.animal, registro.fecha)
        if fin:
            messages.warning(
                self.request,
                f"Ojo: la vaca {registro.animal.numero_arete} está en periodo de retiro hasta el "
                f"{fin:%d/%m/%Y}. Esa leche no debe venderse ni consumirse.",
            )


class VistaCrearProduccion(MixinAvisoDeRetiro, VistaCrearRegistro):
    permiso_requerido = "produccion.registrar"
    modelo = ProduccionLeche
    form_class = FormularioProduccionLeche
    espacio = "produccion"
    titulo = "Nuevo ordeño"
    etiqueta_boton = "Guardar ordeño"


class VistaEditarProduccion(MixinAvisoDeRetiro, VistaEditarRegistro):
    permiso_requerido = "produccion.administrar"
    modelo = ProduccionLeche
    form_class = FormularioProduccionLeche
    espacio = "produccion"
    titulo = "Editar ordeño"
    etiqueta_boton = "Guardar cambios"


class VistaResumenProduccion(MixinPermisoEmpresa, TemplateView):
    permiso_requerido = "produccion.ver"
    template_name = "produccion/resumen.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        try:
            dias = int(self.request.GET.get("dias", 30))
        except ValueError:
            dias = 30
        dias = dias if dias in (7, 30, 90) else 30
        resumen = servicios.resumen_de_produccion(self.request.membresia, dias)
        contexto.update(
            resumen=resumen, dias=dias, opciones_dias=(7, 30, 90), seccion="produccion",
            grafica=servicios.barras_de_grafica(resumen["serie"]),
        )
        return contexto
