from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import (
    LoginView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetView,
)
from django.shortcuts import redirect
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.generic import FormView, TemplateView, UpdateView

from apps.auditoria.servicios import registrar_accion

from . import limite
from .forms import FormularioIngreso, FormularioPerfil, FormularioRecuperarClave, FormularioRegistro


class VistaIngreso(LoginView):
    template_name = "cuentas/ingresar.html"
    authentication_form = FormularioIngreso
    redirect_authenticated_user = True

    def post(self, request, *args, **kwargs):
        if limite.esta_bloqueado(request, request.POST.get("username")):
            formulario = self.get_form()
            formulario.full_clean()
            formulario.add_error(None, "Demasiados intentos fallidos. Espera 15 minutos o recupera tu contraseña.")
            return self.render_to_response(self.get_context_data(form=formulario), status=429)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        limite.registrar_fallo(self.request, self.request.POST.get("username"))
        return super().form_invalid(form)

    def form_valid(self, form):
        limite.limpiar(self.request, self.request.POST.get("username"))
        return super().form_valid(form)


class VistaRegistro(FormView):
    template_name = "cuentas/registro.html"
    form_class = FormularioRegistro

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("empresas:seleccionar")
        return super().dispatch(request, *args, **kwargs)

    def _destino(self):
        siguiente = self.request.GET.get("next") or self.request.POST.get("next") or ""
        if siguiente and url_has_allowed_host_and_scheme(
            siguiente, allowed_hosts={self.request.get_host()}, require_https=self.request.is_secure()
        ):
            return siguiente
        return ""

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["siguiente"] = self._destino()
        return contexto

    def form_valid(self, form):
        usuario = form.save()
        registrar_accion(
            accion="usuario.registrado", modulo="cuentas", usuario=usuario,
            instancia=usuario, solicitud=self.request,
        )
        login(self.request, usuario, backend="django.contrib.auth.backends.ModelBackend")
        return redirect(self._destino() or "empresas:comenzar")


class VistaPerfil(LoginRequiredMixin, UpdateView):
    template_name = "cuentas/perfil.html"
    form_class = FormularioPerfil
    success_url = reverse_lazy("cuentas:perfil")

    def get_object(self, queryset=None):
        return self.request.user

    def form_valid(self, form):
        messages.success(self.request, "Guardamos los cambios de tu perfil.")
        return super().form_valid(form)


class VistaCambiarClave(LoginRequiredMixin, PasswordChangeView):
    template_name = "cuentas/cambiar_clave.html"
    success_url = reverse_lazy("cuentas:perfil")

    def form_valid(self, form):
        registrar_accion(
            accion="usuario.clave_cambiada", modulo="cuentas", usuario=self.request.user,
            instancia=self.request.user, solicitud=self.request,
        )
        messages.success(self.request, "Cambiaste tu contraseña.")
        return super().form_valid(form)


class VistaRecuperarClave(PasswordResetView):
    template_name = "cuentas/recuperar_clave.html"
    form_class = FormularioRecuperarClave
    email_template_name = "cuentas/correo_recuperar_clave.txt"
    subject_template_name = "cuentas/asunto_recuperar_clave.txt"
    success_url = reverse_lazy("cuentas:recuperar_clave_enviada")


class VistaRecuperarClaveEnviada(TemplateView):
    template_name = "cuentas/recuperar_clave_enviada.html"


class VistaRestablecerClave(PasswordResetConfirmView):
    template_name = "cuentas/restablecer_clave.html"
    success_url = reverse_lazy("cuentas:restablecer_clave_completa")


class VistaRestablecerClaveCompleta(TemplateView):
    template_name = "cuentas/restablecer_clave_completa.html"
