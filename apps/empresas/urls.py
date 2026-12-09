from django.urls import path

from . import views

app_name = "empresas"

urlpatterns = [
    # Antes de entrar a una empresa
    path("empresas/", views.VistaSeleccionar.as_view(), name="seleccionar"),
    path("empresas/comenzar/", views.VistaComenzar.as_view(), name="comenzar"),
    path("empresas/crear/", views.VistaCrearEmpresa.as_view(), name="crear"),
    path("empresas/unirse/", views.VistaUnirse.as_view(), name="unirse"),
    path("invitacion/<str:token>/", views.VistaInvitacionPorEnlace.as_view(), name="invitacion_enlace"),
    # Dentro de una empresa (pasan por MiddlewareDeEmpresa)
    path("o/<slug:slug_empresa>/", views.VistaInicio.as_view(), name="inicio"),
    path("o/<slug:slug_empresa>/configuracion/", views.VistaConfiguracionEmpresa.as_view(), name="configuracion"),
    path("o/<slug:slug_empresa>/logo/", views.VistaLogoEmpresa.as_view(), name="logo"),
    path("o/<slug:slug_empresa>/equipo/", views.VistaMiembros.as_view(), name="miembros"),
    path("o/<slug:slug_empresa>/equipo/<int:pk>/", views.VistaEditarMiembro.as_view(), name="miembro_editar"),
    path("o/<slug:slug_empresa>/equipo/<int:pk>/retirar/", views.VistaRetirarMiembro.as_view(), name="miembro_retirar"),
    path("o/<slug:slug_empresa>/invitaciones/", views.VistaInvitaciones.as_view(), name="invitaciones"),
    path("o/<slug:slug_empresa>/invitaciones/nueva/", views.VistaInvitar.as_view(), name="invitar"),
    path("o/<slug:slug_empresa>/invitaciones/<int:pk>/revocar/", views.VistaRevocarInvitacion.as_view(), name="invitacion_revocar"),
    path("o/<slug:slug_empresa>/propiedad/", views.VistaTransferirPropiedad.as_view(), name="transferir_propiedad"),
]
