from django.contrib import admin
from django.urls import include, path

from apps.nucleo.views import VistaRaiz

urlpatterns = [
    path("", VistaRaiz.as_view(), name="raiz"),
    path("admin/", admin.site.urls),
    path("", include("apps.cuentas.urls")),
    path("", include("apps.empresas.urls")),
    # Todo lo que cuelga de "o/<slug_empresa>/" pasa por MiddlewareDeEmpresa, que exige
    # sesión iniciada y una membresía activa en esa empresa.
    path("o/<slug:slug_empresa>/fincas/", include("apps.fincas.urls")),
    path("o/<slug:slug_empresa>/animales/", include("apps.ganaderia.urls")),
    path("o/<slug:slug_empresa>/sanidad/", include("apps.sanidad.urls")),
    path("o/<slug:slug_empresa>/reproduccion/", include("apps.reproduccion.urls")),
    path("o/<slug:slug_empresa>/pesajes/", include("apps.pesajes.urls")),
    path("o/<slug:slug_empresa>/produccion/", include("apps.produccion.urls")),
    path("o/<slug:slug_empresa>/alimentacion/", include("apps.alimentacion.urls")),
    path("o/<slug:slug_empresa>/inventario/", include("apps.inventario.urls")),
    path("o/<slug:slug_empresa>/finanzas/", include("apps.finanzas.urls")),
    path("o/<slug:slug_empresa>/empleados/", include("apps.empleados.urls")),
    path("o/<slug:slug_empresa>/tareas/", include("apps.tareas.urls")),
    path("o/<slug:slug_empresa>/alertas/", include("apps.alertas.urls")),
    path("o/<slug:slug_empresa>/reportes/", include("apps.panel.urls")),
    path("o/<slug:slug_empresa>/juego/", include("apps.juego.urls")),
    path("o/<slug:slug_empresa>/actividad/", include("apps.auditoria.urls")),
]
