from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.views.generic import FormView

from apps.nucleo.permisos import MixinPermisoEmpresa
from apps.nucleo.registros import VistaCrearRegistro, VistaEditarRegistro, VistaListaRegistros

from . import servicios
from .forms import FormularioAplicacionEnLote, FormularioEventoSanitario
from .models import EventoSanitario


class VistaListaEventos(VistaListaRegistros):
    permiso_requerido = "salud.ver"
    permiso_administrar = "salud.administrar"
    modelo = EventoSanitario
    espacio = "sanidad"
    titulo = "Sanidad"
    tipos = EventoSanitario.Tipo.choices
    etiqueta_nuevo = "Registrar evento"
    texto_vacio = "Aquí quedan las vacunas, desparasitaciones y tratamientos de tus animales."
    acciones_extra = (("Aplicar a un lote", "sanidad:aplicar_lote", "salud.administrar"),)


class VistaCrearEvento(VistaCrearRegistro):
    permiso_requerido = "salud.administrar"
    modelo = EventoSanitario
    form_class = FormularioEventoSanitario
    espacio = "sanidad"
    titulo = "Nuevo evento sanitario"
    etiqueta_boton = "Guardar evento"


class VistaEditarEvento(VistaEditarRegistro):
    permiso_requerido = "salud.administrar"
    modelo = EventoSanitario
    form_class = FormularioEventoSanitario
    espacio = "sanidad"
    titulo = "Editar evento sanitario"
    etiqueta_boton = "Guardar cambios"


class VistaAplicarEnLote(MixinPermisoEmpresa, FormView):
    permiso_requerido = "salud.administrar"
    form_class = FormularioAplicacionEnLote
    template_name = "registros/formulario.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["membresia"] = self.request.membresia
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(
            titulo="Aplicar a todo un lote", espacio="sanidad", seccion="sanidad", volver="sanidad:lista",
            etiqueta_boton="Aplicar al lote",
            ayuda="Se crea un registro por cada animal activo del lote, con los mismos datos.",
        )
        return contexto

    def form_valid(self, form):
        datos = dict(form.cleaned_data)
        lote = datos.pop("lote")
        try:
            aplicados, omitidos = servicios.aplicar_en_lote(
                lote=lote, datos=datos, membresia=self.request.membresia, solicitud=self.request
            )
        except ValidationError as error:
            form.add_error(None, error.messages[0])
            return self.form_invalid(form)
        texto = f"Registramos el evento en {aplicados} animales."
        if omitidos:
            texto += f" Omitimos {omitidos} nacidos después de esa fecha."
        messages.success(self.request, texto)
        return redirect("sanidad:lista", slug_empresa=self.request.empresa.slug)
