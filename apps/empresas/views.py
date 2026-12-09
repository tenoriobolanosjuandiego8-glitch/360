from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import FormView, ListView, TemplateView, UpdateView

from apps.auditoria.servicios import registrar_accion
from apps.fincas.models import Finca
from apps.ganaderia.models import Animal
from apps.nucleo.archivos import respuesta_de_imagen
from apps.nucleo.permisos import MixinPermisoEmpresa

from django.utils import timezone

from . import servicios
from .forms import (
    FormularioConfiguracionEmpresa,
    FormularioCrearEmpresa,
    FormularioInvitacion,
    FormularioMiembro,
    FormularioTransferirPropiedad,
    FormularioUnirse,
)
from .models import Empresa, Invitacion, Membresia
from .roles import ROLES_CON_TODAS_LAS_FINCAS, Rol
from apps.panel.servicios import datos_del_panel


# ------------------------------------------------------- antes de entrar a una empresa

class VistaComenzar(LoginRequiredMixin, TemplateView):
    template_name = "empresas/comenzar.html"


class VistaCrearEmpresa(LoginRequiredMixin, FormView):
    template_name = "empresas/crear.html"
    form_class = FormularioCrearEmpresa

    def form_valid(self, form):
        empresa = servicios.crear_empresa(
            usuario=self.request.user, solicitud=self.request, **form.cleaned_data
        )
        messages.success(self.request, "Creamos tu empresa. Ahora eres su propietario.")
        return redirect("empresas:inicio", slug_empresa=empresa.slug)


class VistaUnirse(LoginRequiredMixin, FormView):
    template_name = "empresas/unirse.html"
    form_class = FormularioUnirse

    def form_valid(self, form):
        try:
            membresia = servicios.aceptar_invitacion(
                usuario=self.request.user, codigo=form.cleaned_data["codigo"], solicitud=self.request
            )
        except ValidationError as error:
            form.add_error("codigo", error.messages[0])
            return self.form_invalid(form)
        messages.success(self.request, f"Ya eres parte de {membresia.empresa.nombre}.")
        return redirect("empresas:inicio", slug_empresa=membresia.empresa.slug)


class VistaSeleccionar(LoginRequiredMixin, View):
    """Lista las empresas del usuario; si tiene una sola, entra directamente."""

    def get(self, request):
        membresias = list(
            Membresia.objects.filter(
                usuario=request.user, estado=Membresia.Estado.ACTIVA, empresa__activa=True
            ).select_related("empresa").order_by("empresa__nombre")
        )
        if not membresias:
            return redirect("empresas:comenzar")
        if len(membresias) == 1:
            return redirect("empresas:inicio", slug_empresa=membresias[0].empresa.slug)
        return render(request, "empresas/seleccionar.html", {"membresias": membresias})


class VistaInvitacionPorEnlace(LoginRequiredMixin, View):
    """Página a la que llega la persona desde el enlace del correo de invitación."""

    def _invitacion(self, request, token):
        invitacion = (
            Invitacion.objects.select_related("empresa", "invitada_por").filter(token=token).first()
        )
        valida = (
            invitacion is not None
            and invitacion.es_utilizable
            and invitacion.correo.lower() == request.user.correo.lower()
            and invitacion.empresa.activa
        )
        return invitacion if valida else None

    def get(self, request, token):
        invitacion = self._invitacion(request, token)
        return render(request, "empresas/invitacion_enlace.html", {"invitacion": invitacion})

    def post(self, request, token):
        accion = request.POST.get("accion")
        try:
            if accion == "rechazar":
                servicios.rechazar_invitacion(usuario=request.user, token=token, solicitud=request)
                messages.success(request, "Rechazaste la invitación.")
                return redirect("empresas:seleccionar")
            membresia = servicios.aceptar_invitacion(usuario=request.user, token=token, solicitud=request)
        except ValidationError as error:
            messages.error(request, error.messages[0])
            return redirect("empresas:invitacion_enlace", token=token)
        messages.success(request, f"Ya eres parte de {membresia.empresa.nombre}.")
        return redirect("empresas:inicio", slug_empresa=membresia.empresa.slug)


# ---------------------------------------------------------------- dentro de la empresa

class VistaInicio(MixinPermisoEmpresa, TemplateView):
    permiso_requerido = "empresa.ver"
    template_name = "empresas/inicio.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        membresia = self.request.membresia
        contexto["total_fincas"] = Finca.objects.para_membresia(membresia).count()
        contexto["total_animales"] = (
            Animal.objects.para_membresia(membresia).count()
            if membresia.tiene_permiso("animales.ver") else None
        )
        if membresia.tiene_permiso("miembros.ver"):
            contexto["total_miembros"] = Membresia.objects.filter(
                empresa=self.request.empresa, estado=Membresia.Estado.ACTIVA
            ).count()
        hora = timezone.localtime().hour
        contexto["saludo"] = "Buenos días" if hora < 12 else "Buenas tardes" if hora < 19 else "Buenas noches"
        contexto["panel"] = datos_del_panel(membresia)
        # Primeros pasos: solo para quien administra, y calculados con datos reales.
        if membresia.tiene_permiso("fincas.administrar"):
            contexto["pasos"] = [
                ("Crear la primera finca", contexto["total_fincas"] > 0,
                 reverse("fincas:crear", kwargs={"slug_empresa": self.request.empresa.slug})),
                ("Invitar a tu equipo",
                 Membresia.objects.filter(empresa=self.request.empresa, estado="activa").count() > 1
                 or Invitacion.objects.filter(empresa=self.request.empresa).exists(),
                 reverse("empresas:invitar", kwargs={"slug_empresa": self.request.empresa.slug})),
            ]
        if membresia.tiene_permiso("animales.administrar") and contexto["total_fincas"] > 0:
            contexto.setdefault("pasos", []).append((
                "Registrar el primer animal", bool(contexto["total_animales"]),
                reverse("ganaderia:crear", kwargs={"slug_empresa": self.request.empresa.slug}),
            ))
        return contexto


class VistaConfiguracionEmpresa(MixinPermisoEmpresa, UpdateView):
    permiso_requerido = "empresa.administrar"
    form_class = FormularioConfiguracionEmpresa
    template_name = "empresas/configuracion.html"

    def get_object(self, queryset=None):
        return self.request.empresa  # siempre la empresa activa, nunca un id de la URL

    def get_success_url(self):
        return reverse("empresas:configuracion", kwargs={"slug_empresa": self.request.empresa.slug})

    def form_valid(self, form):
        respuesta = super().form_valid(form)
        registrar_accion(
            accion="empresa.actualizada", modulo="empresas", usuario=self.request.user,
            empresa=self.request.empresa, instancia=self.object,
            cambios={"campos": sorted(form.changed_data)}, solicitud=self.request,
        )
        messages.success(self.request, "Guardamos los datos de la empresa.")
        return respuesta


class VistaLogoEmpresa(MixinPermisoEmpresa, View):
    permiso_requerido = "empresa.ver"

    def get(self, request, *args, **kwargs):
        return respuesta_de_imagen(request.empresa.logo)


class VistaMiembros(MixinPermisoEmpresa, ListView):
    permiso_requerido = "miembros.ver"
    template_name = "empresas/miembros.html"
    context_object_name = "miembros"

    def get_queryset(self):
        return (
            Membresia.objects.filter(empresa=self.request.empresa, estado=Membresia.Estado.ACTIVA)
            .select_related("usuario")
            .prefetch_related("acceso_fincas__finca")
            .order_by("rol", "usuario__nombres")
        )


class MixinMiembro:
    def obtener_miembro(self):
        # Siempre dentro de la empresa activa: un id de otra empresa da 404.
        return get_object_or_404(
            Membresia.objects.select_related("usuario"),
            pk=self.kwargs["pk"],
            empresa=self.request.empresa,
            estado=Membresia.Estado.ACTIVA,
        )


class VistaEditarMiembro(MixinPermisoEmpresa, MixinMiembro, FormView):
    permiso_requerido = "miembros.administrar"
    template_name = "empresas/miembro_editar.html"
    form_class = FormularioMiembro

    def dispatch(self, request, *args, **kwargs):
        self.miembro = None
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        self.miembro = self.obtener_miembro()
        kwargs["empresa"] = self.request.empresa
        kwargs["roles_permitidos"] = servicios.roles_asignables(self.request.membresia)
        kwargs["initial"] = {
            "rol": self.miembro.rol,
            "fincas": list(self.miembro.acceso_fincas.values_list("finca_id", flat=True)),
        }
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["miembro"] = self.miembro
        contexto["editable"] = (
            self.miembro.rol != Rol.PROPIETARIO
            and self.miembro.pk != self.request.membresia.pk
            and (self.miembro.rol != Rol.ADMINISTRADOR or self.request.membresia.rol == Rol.PROPIETARIO)
        )
        contexto["roles_sin_fincas"] = sorted(ROLES_CON_TODAS_LAS_FINCAS)
        return contexto

    def form_valid(self, form):
        try:
            servicios.actualizar_miembro(
                membresia=self.miembro, nuevo_rol=form.cleaned_data["rol"],
                fincas=form.cleaned_data["fincas"], por_membresia=self.request.membresia,
                solicitud=self.request,
            )
        except ValidationError as error:
            form.add_error(None, error.messages[0])
            return self.form_invalid(form)
        except PermissionDenied:
            messages.error(self.request, "Solo el propietario puede cambiar a un administrador.")
            return redirect("empresas:miembros", slug_empresa=self.request.empresa.slug)
        messages.success(self.request, "Guardamos los cambios del miembro.")
        return redirect("empresas:miembros", slug_empresa=self.request.empresa.slug)


class VistaRetirarMiembro(MixinPermisoEmpresa, MixinMiembro, View):
    permiso_requerido = "miembros.administrar"
    http_method_names = ["post"]

    def post(self, request, *args, **kwargs):
        miembro = self.obtener_miembro()
        try:
            servicios.retirar_miembro(membresia=miembro, por_membresia=request.membresia, solicitud=request)
        except ValidationError as error:
            messages.error(request, error.messages[0])
        except PermissionDenied:
            messages.error(request, "Solo el propietario puede retirar a un administrador.")
        else:
            messages.success(request, f"{miembro.usuario.nombre_completo} ya no pertenece a la empresa.")
        return redirect("empresas:miembros", slug_empresa=request.empresa.slug)


class VistaInvitaciones(MixinPermisoEmpresa, ListView):
    permiso_requerido = "miembros.administrar"
    template_name = "empresas/invitaciones.html"
    context_object_name = "invitaciones"

    def get_queryset(self):
        return Invitacion.objects.filter(empresa=self.request.empresa).select_related("invitada_por")


class VistaInvitar(MixinPermisoEmpresa, FormView):
    permiso_requerido = "miembros.administrar"
    template_name = "empresas/invitar.html"
    form_class = FormularioInvitacion

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["empresa"] = self.request.empresa
        kwargs["roles_permitidos"] = servicios.roles_asignables(self.request.membresia)
        return kwargs

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["roles_sin_fincas"] = sorted(ROLES_CON_TODAS_LAS_FINCAS)
        return contexto

    def form_valid(self, form):
        try:
            invitacion = servicios.crear_invitacion(
                empresa=self.request.empresa, por_membresia=self.request.membresia,
                correo=form.cleaned_data["correo"], rol=form.cleaned_data["rol"],
                fincas=form.cleaned_data["fincas"], solicitud=self.request,
            )
        except ValidationError as error:
            form.add_error(None, error.messages[0])
            return self.form_invalid(form)
        enlace = self.request.build_absolute_uri(
            reverse("empresas:invitacion_enlace", kwargs={"token": invitacion.token})
        )
        servicios.enviar_correo_de_invitacion(invitacion, enlace)
        return render(self.request, "empresas/invitacion_creada.html", {
            "invitacion": invitacion, "enlace": enlace,
        })


class VistaRevocarInvitacion(MixinPermisoEmpresa, View):
    permiso_requerido = "miembros.administrar"
    http_method_names = ["post"]

    def post(self, request, slug_empresa, pk):
        invitacion = get_object_or_404(Invitacion, pk=pk, empresa=request.empresa)
        try:
            servicios.revocar_invitacion(invitacion=invitacion, por_membresia=request.membresia, solicitud=request)
        except ValidationError as error:
            messages.error(request, error.messages[0])
        else:
            messages.success(request, "Revocamos la invitación. Ya no se puede usar.")
        return redirect("empresas:invitaciones", slug_empresa=request.empresa.slug)


class VistaTransferirPropiedad(MixinPermisoEmpresa, FormView):
    permiso_requerido = "empresa.transferir"
    template_name = "empresas/transferir_propiedad.html"
    form_class = FormularioTransferirPropiedad

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["membresia"] = self.request.membresia
        return kwargs

    def form_valid(self, form):
        try:
            servicios.transferir_propiedad(
                propietario_actual=self.request.membresia,
                nuevo_propietario=form.cleaned_data["nuevo_propietario"],
                solicitud=self.request,
            )
        except ValidationError as error:
            form.add_error(None, error.messages[0])
            return self.form_invalid(form)
        messages.success(self.request, "Transferiste la propiedad. Ahora eres administrador de la empresa.")
        return redirect("empresas:inicio", slug_empresa=self.request.empresa.slug)
