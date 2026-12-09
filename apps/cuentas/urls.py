from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

app_name = "cuentas"

urlpatterns = [
    path("ingresar/", views.VistaIngreso.as_view(), name="ingresar"),
    path("registro/", views.VistaRegistro.as_view(), name="registro"),
    path("salir/", LogoutView.as_view(), name="salir"),
    path("cuenta/perfil/", views.VistaPerfil.as_view(), name="perfil"),
    path("cuenta/clave/", views.VistaCambiarClave.as_view(), name="cambiar_clave"),
    path("clave/recuperar/", views.VistaRecuperarClave.as_view(), name="recuperar_clave"),
    path("clave/recuperar/enviado/", views.VistaRecuperarClaveEnviada.as_view(), name="recuperar_clave_enviada"),
    path("clave/restablecer/<uidb64>/<token>/", views.VistaRestablecerClave.as_view(), name="restablecer_clave"),
    path("clave/restablecer/listo/", views.VistaRestablecerClaveCompleta.as_view(), name="restablecer_clave_completa"),
]
